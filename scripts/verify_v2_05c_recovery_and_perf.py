"""ADORA V2-05C Workstreams C, D (Multi-worker) & E (Performance Re-benchmark).

Runs AFTER Workstream A (Live Gemini Scenarios A & B) populates `v2-05c-showcase-20261201`.
Consumes ZERO external Gemini calls.
1. Workstream C: Populated business DB pg_dump -Fc -> pg_restore into separate disposable DB
   `adora_pe01_v205c_restore_verify`, exact count/ownership/amount/PDF SHA-256 reconciliation,
   AND isolated FastAPI verification server (port 8140) where Scenario A's customer logs in
   and downloads their restored saved journey + byte-identical Travel Dossier PDF!
2. Workstream D: True two-process multi-worker consistency check (ports 8134 & 8141) verifying
   CMS publish/rollback & kill-switch propagation across separate Python processes without
   manual cache clearing, restoring clean showcase state afterward.
3. Workstream E: Backend latency & burst throughput re-benchmark verifying multi-file dataset
   cache integrity hardening preserves V2-05 performance gains.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import secrets
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

REPO = Path(r"F:\Coding\Adora System Mega Project\adora-system")
RUN_DIR = Path(r"F:\Coding\Adora System Mega Project\v2-05c-showcase-20261201")
EVID = REPO / "docs/reports/evidence/V2-05C"
PYTHON = REPO / "services/api/.venv/Scripts/python.exe"
RUN_SERVER = REPO / "services/api/scripts/run_server.py"

LIVE_API = "http://127.0.0.1:8134"
RESTORE_API_PORT = 8140
WORKER2_PORT = 8141
RESTORE_DB = "adora_pe01_v205c_restore_verify"


def _psql_scalar(pg_container: str, db: str, sql: str) -> str:
    return subprocess.check_output(
        ["docker", "exec", pg_container, "psql", "-U", "adora", "-d", db, "-tAc", sql],
        text=True,
    ).strip()


def _collect_business_snapshot(pg_container: str, db: str) -> dict[str, Any]:
    tables = [
        ("users", "SELECT count(*) FROM adora.users"),
        ("staff_role_assignments", "SELECT count(*) FROM adora.staff_role_assignments WHERE revoked_at IS NULL"),
        ("atelier_sessions_total", "SELECT count(*) FROM adora.atelier_sessions"),
        ("atelier_sessions_concierge", "SELECT count(*) FROM adora.atelier_sessions WHERE preferences->>'contract' = 'adora-concierge-v1'"),
        ("atelier_sessions_saved_journeys", "SELECT count(*) FROM adora.atelier_sessions WHERE phase = 'reveal'"),
        ("atelier_messages", "SELECT count(*) FROM adora.atelier_messages"),
        ("cms_editorial_entries", "SELECT count(*) FROM adora.cms_editorial_entries"),
        ("cms_catalog_publications", "SELECT count(*) FROM adora.cms_catalog_publications"),
        ("service_orders_total", "SELECT count(*) FROM adora.service_orders"),
        ("service_orders_paid_demo", "SELECT count(*) FROM adora.service_orders WHERE status = 'paid_demo'"),
        ("service_payment_events", "SELECT count(*) FROM adora.service_payment_events"),
        ("service_order_journeys", "SELECT count(*) FROM adora.service_order_journeys"),
        ("audit_logs", "SELECT count(*) FROM adora.audit_logs"),
        ("admin_ai_telemetry", "SELECT count(*) FROM adora.admin_ai_telemetry"),
        ("admin_ai_telemetry_live", "SELECT count(*) FROM adora.admin_ai_telemetry WHERE mode = 'live-ai'"),
    ]
    counts = {name: int(_psql_scalar(pg_container, db, sql)) for name, sql in tables}

    # Exact orders + PDF digest verification
    order_rows_raw = _psql_scalar(
        pg_container,
        db,
        (
            "SELECT coalesce(json_agg(row_to_json(t)), '[]'::json) FROM ("
            "SELECT o.id::text AS order_id, o.user_id::text AS user_id, o.status, o.amount_vnd, "
            "o.currency, j.pdf_sha256, octet_length(j.pdf_bytes) AS pdf_bytes_len "
            "FROM adora.service_orders o "
            "LEFT JOIN adora.service_order_journeys j ON j.order_id = o.id "
            "ORDER BY o.created_at ASC"
            ") t"
        ),
    )
    orders = json.loads(order_rows_raw or "[]")
    return {"counts": counts, "orders": orders}


def _wait_health(port: int, timeout_s: float = 30.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/api/v1/health", timeout=2.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"FastAPI worker on port {port} failed health check")


def _spawn_api(port: int, env: dict[str, str], log_path: Path) -> subprocess.Popen[bytes]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_f = open(log_path, "wb")
    proc = subprocess.Popen(
        [
            str(PYTHON),
            str(RUN_SERVER),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(REPO / "services/api"),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    _wait_health(port)
    return proc


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def main() -> None:
    state = json.loads((RUN_DIR / "v2-runtime.json").read_text(encoding="utf-8"))
    live_report = json.loads(
        (EVID / "verification/live-gemini-v2-05c-report.json").read_text(encoding="utf-8")
    )
    pg_container = state["containers"]["postgres"]
    orig_db = state["database"]
    orig_db_url = state["environment"]["DATABASE_URL"]
    restore_db_url = orig_db_url.rsplit("/", 1)[0] + "/" + RESTORE_DB

    # =========================================================================
    # WORKSTREAM C: POPULATED BUSINESS DATABASE BACKUP & RESTORE RECOVERY
    # =========================================================================
    print("=== Workstream C: Populated Business Database Backup & Restore ===")
    before = _collect_business_snapshot(pg_container, orig_db)
    for k, v in before["counts"].items():
        assert v > 0, f"Populated showcase DB must have nonzero rows for {k} (got {v})"
    print("  Populated source DB counts verified nonzero:", before["counts"])

    backups_dir = RUN_DIR / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    dump_host_path = backups_dir / "adora-v205c-populated.dump"
    dump_container_path = "/tmp/adora-v205c-populated.dump"

    t_dump0 = time.perf_counter()
    subprocess.run(
        [
            "docker",
            "exec",
            pg_container,
            "pg_dump",
            "-U",
            "adora",
            "-d",
            orig_db,
            "-Fc",
            "-f",
            dump_container_path,
        ],
        check=True,
    )
    dump_ms = round((time.perf_counter() - t_dump0) * 1000, 1)
    subprocess.run(
        ["docker", "cp", f"{pg_container}:{dump_container_path}", str(dump_host_path)],
        check=True,
    )
    dump_bytes = dump_host_path.stat().st_size
    dump_sha256 = hashlib.sha256(dump_host_path.read_bytes()).hexdigest()
    assert dump_bytes > 10_000, "Dump archive unexpectedly small"

    # Create separate attested disposable restore DB (never overwriting original!)
    attest_token = secrets.token_hex(16)
    subprocess.run(
        ["docker", "exec", pg_container, "psql", "-U", "adora", "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {RESTORE_DB} WITH (FORCE);"],
        check=True,
    )
    subprocess.run(
        ["docker", "exec", pg_container, "psql", "-U", "adora", "-d", "postgres", "-c", f"CREATE DATABASE {RESTORE_DB};"],
        check=True,
    )
    subprocess.run(
        ["docker", "exec", pg_container, "psql", "-U", "adora", "-d", "postgres", "-c", f"COMMENT ON DATABASE {RESTORE_DB} IS 'adora-pe01-disposable:{attest_token}';"],
        check=True,
    )

    t_res0 = time.perf_counter()
    res_restore = subprocess.run(
        [
            "docker",
            "exec",
            pg_container,
            "pg_restore",
            "-U",
            "adora",
            "-d",
            RESTORE_DB,
            "--no-owner",
            "--no-privileges",
            dump_container_path,
        ],
        capture_output=True,
        text=True,
    )
    restore_ms = round((time.perf_counter() - t_res0) * 1000, 1)
    # Note: pg_restore may emit harmless exit code 1 on extension comments if already present; verify exact counts & data!
    after = _collect_business_snapshot(pg_container, RESTORE_DB)
    assert after["counts"] == before["counts"], f"Count mismatch! before={before['counts']} after={after['counts']}"
    assert after["orders"] == before["orders"], f"Orders/PDF SHA mismatch! before={before['orders']} after={after['orders']}"
    print(f"  Restored DB reconciled 1:1 (dump={dump_ms}ms, restore={restore_ms}ms, bytes={dump_bytes})")

    # Spawn isolated FastAPI instance against RESTORED DB (port 8140) and verify returning customer login + journey + PDF!
    restore_env = os.environ.copy()
    restore_env.update(state["environment"])
    restore_env["DATABASE_URL"] = restore_db_url
    restore_env["ADORA_DISPOSABLE_TOKEN"] = attest_token
    restore_env["ADORA_GEMINI_ENABLED"] = "false"
    restore_env["ADORA_CONCIERGE_AI_ENABLED"] = "false"

    restore_proc = _spawn_api(
        RESTORE_API_PORT, restore_env, RUN_DIR / "logs/restore-verify-api.log"
    )
    try:
        scenario_a = live_report["scenario_a"]
        cust_email = scenario_a["customer_email"]
        paid_order_id = scenario_a["order_id"]
        orig_pdf_sha = scenario_a["pdf_sha256"]

        with httpx.Client(base_url=f"http://127.0.0.1:{RESTORE_API_PORT}", timeout=15.0) as c:
            r_login = c.post(
                "/api/v1/auth/login",
                json={"email": cust_email, "password": "AdoraV205c!CustA#2026"},
            )
            assert r_login.status_code == 200, f"Restored DB login failed: {r_login.text}"
            tok = r_login.json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}

            r_acc = c.get("/api/v1/account/overview", headers=hdr)
            assert r_acc.status_code == 200, r_acc.text
            acc_json = r_acc.json()
            counts_obj = acc_json.get("counts") or {}
            assert any(v >= 1 for k, v in counts_obj.items() if "journey" in k), f"Unexpected counts: {counts_obj}"
            assert any(v >= 1 for k, v in counts_obj.items() if "order" in k), f"Unexpected counts: {counts_obj}"
            assert any(v >= 1 for k, v in counts_obj.items() if "document" in k or "dossier" in k), f"Unexpected counts: {counts_obj}"

            r_pdf = c.get(f"/api/v1/service-commerce/orders/{paid_order_id}/travel-pack", headers=hdr)
            assert r_pdf.status_code == 200, r_pdf.text
            restored_pdf_sha = hashlib.sha256(r_pdf.content).hexdigest()
            assert restored_pdf_sha == orig_pdf_sha, (
                f"Restored PDF SHA-256 mismatch! orig={orig_pdf_sha} restored={restored_pdf_sha}"
            )
            restored_pdf_file = EVID / f"pdfs/restored-db-dossier-{paid_order_id[:8]}.pdf"
            restored_pdf_file.write_bytes(r_pdf.content)
            print(f"  Isolated FastAPI on restored DB verified login, journeys & byte-identical PDF SHA-256={restored_pdf_sha[:16]}...")
    finally:
        restore_proc.terminate()
        try:
            restore_proc.wait(timeout=8)
        except Exception:
            restore_proc.kill()
        subprocess.run(
            ["docker", "exec", pg_container, "psql", "-U", "adora", "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {RESTORE_DB} WITH (FORCE);"],
            check=True,
        )
        subprocess.run(["docker", "exec", pg_container, "rm", "-f", dump_container_path], check=False)

    backup_report = {
        "phase": "ADORA-V2-05C",
        "verified_at": datetime.now(UTC).isoformat(),
        "source_database": orig_db,
        "restored_database": RESTORE_DB,
        "restored_database_cleaned_up": True,
        "dump_format": "pg_dump -Fc",
        "dump_bytes": dump_bytes,
        "dump_sha256": dump_sha256,
        "dump_duration_ms": dump_ms,
        "restore_duration_ms": restore_ms,
        "pg_restore_exit_code": res_restore.returncode,
        "source_counts": before["counts"],
        "restored_counts": after["counts"],
        "exact_counts_reconciled": before["counts"] == after["counts"],
        "orders_reconciled": after["orders"],
        "isolated_fastapi_recovery_verification": {
            "customer_email": cust_email,
            "order_id": paid_order_id,
            "account_counts_restored": acc_json["counts"],
            "original_pdf_sha256": orig_pdf_sha,
            "restored_pdf_sha256": restored_pdf_sha,
            "pdf_byte_identical": restored_pdf_sha == orig_pdf_sha,
        },
        "external_media_store_dependency_note": (
            "Governed admin-uploaded media binaries live on the external filesystem directory "
            "(ADORA_ADMIN_MEDIA_DIR / admin-media/) outside PostgreSQL. Full production disaster "
            "recovery requires coordinated snapshot/object-storage backup of ADORA_ADMIN_MEDIA_DIR "
            "alongside PostgreSQL pg_dump archives."
        ),
    }
    (EVID / "verification/populated-backup-restore-verification.json").write_text(
        json.dumps(backup_report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # =========================================================================
    # WORKSTREAM D: TWO-PROCESS MULTI-WORKER CONSISTENCY (8134 vs 8141)
    # =========================================================================
    print("=== Workstream D: Two-Process Multi-Worker Consistency Check ===")
    w2_env = os.environ.copy()
    w2_env.update(state["environment"])
    w2_env["ADORA_GEMINI_ENABLED"] = "false"
    w2_env["ADORA_CONCIERGE_AI_ENABLED"] = "false"
    w2_proc = _spawn_api(WORKER2_PORT, w2_env, RUN_DIR / "logs/worker2-consistency.log")
    try:
        with (
            httpx.Client(base_url=LIVE_API, timeout=15.0) as w1,
            httpx.Client(base_url=f"http://127.0.0.1:{WORKER2_PORT}", timeout=15.0) as w2,
        ):
            # Prime worker 2 cache
            d_before = w2.get("/api/v1/concierge/destinations/ha-noi").json()
            pub_before = d_before.get("publication_version")

            # Editor creates draft + Ops publishes on Worker 1 (8134)
            ed_tok = w1.post(
                "/api/v1/admin/auth/login",
                json={"email": "content-editor.v205c@adora.example.com", "password": "AdoraV205c!Editor#2026"},
            ).json()["access_token"]
            ops_tok = w1.post(
                "/api/v1/admin/auth/login",
                json={"email": "ops-manager.v205c@adora.example.com", "password": "AdoraV205c!OpsMgr#2026"},
            ).json()["access_token"]
            sa_tok = w1.post(
                "/api/v1/admin/auth/login",
                json={"email": "owner-admin@adora.example.com", "password": "AdoraV205c!Owner#2026"},
            ).json()["access_token"]

            mw_tagline = "Phố cổ Hà Nội, hồ Hoàn Kiếm và chiều sâu di sản văn hoá ngàn năm."
            draft = w1.post(
                "/api/v1/admin/knowledge/entries",
                headers={"Authorization": f"Bearer {ed_tok}"},
                json={
                    "source_entry_id": "cluster:hanoi",
                    "entity_scope": "pilot_cluster",
                    "display_name": "Hà Nội",
                    "editorial_summary": mw_tagline,
                    "tagline": mw_tagline,
                    "reference_kind": "cluster",
                },
            ).json()
            w1.post(
                f"/api/v1/admin/knowledge/entries/{draft['id']}/submit",
                headers={"Authorization": f"Bearer {ed_tok}"},
            )
            w1.post(
                f"/api/v1/admin/knowledge/entries/{draft['id']}/review",
                headers={"Authorization": f"Bearer {ops_tok}"},
                json={"decision": "approve", "review_notes": "Multi-worker consistency verification"},
            )
            pub2 = w1.post(
                "/api/v1/admin/knowledge/publications",
                headers={"Authorization": f"Bearer {ops_tok}"},
                json={"change_summary": "V2-05C two-process watermark publication check"},
            ).json()
            pub2_ver = pub2["version_no"]

            # Immediately read from Worker 2 (NO cache clear!)
            d_w2_pub = w2.get("/api/v1/concierge/destinations/ha-noi").json()
            assert d_w2_pub["publication_version"] == pub2_ver
            assert d_w2_pub["tagline"] == mw_tagline

            # Roll back to pub_before on Worker 1 -> immediately reflected on Worker 2!
            rb = w1.post(
                f"/api/v1/admin/knowledge/publications/{pub_before}/rollback",
                headers={"Authorization": f"Bearer {ops_tok}"},
                json={"reason": "Restore clean showcase publication v1 after multi-worker test"},
            )
            assert rb.status_code == 201, rb.text
            rb_ver = rb.json()["version_no"]
            d_w2_rb = w2.get("/api/v1/concierge/destinations/ha-noi").json()
            assert d_w2_rb["publication_version"] == rb_ver
            assert d_w2_rb["tagline"] != mw_tagline

            # Kill switch toggle on Worker 1 -> immediately seen on Worker 2!
            w1.patch(
                "/api/v1/admin/settings/ai.runtime_kill_switch",
                headers={"Authorization": f"Bearer {sa_tok}"},
                json={"value_json": {"force_fallback_only": True}, "reason": "Multi-worker kill switch check"},
            )
            st_w2_ks = w2.get("/api/v1/concierge/status").json()
            assert st_w2_ks["authorization_reason"] == "admin_runtime_kill_switch_active"

            # Restore kill switch to False cleanly!
            w1.patch(
                "/api/v1/admin/settings/ai.runtime_kill_switch",
                headers={"Authorization": f"Bearer {sa_tok}"},
                json={"value_json": {"force_fallback_only": False}, "reason": "Restore live Gemini after multi-worker check"},
            )
            st_w1_restored = w1.get("/api/v1/concierge/status").json()
            assert st_w1_restored["live_ai_authorized"] is True

            mw_report = {
                "phase": "ADORA-V2-05C",
                "verified_at": datetime.now(UTC).isoformat(),
                "worker_1_port": 8134,
                "worker_2_port": WORKER2_PORT,
                "publication_version_before": pub_before,
                "publication_version_published": pub2_ver,
                "publication_version_after_rollback": rb_ver,
                "publish_propagated_across_processes": True,
                "rollback_propagated_across_processes": True,
                "kill_switch_propagated_across_processes": True,
                "live_gemini_restored_for_owner": st_w1_restored["live_ai_authorized"],
            }
            (EVID / "verification/multi-worker-consistency-v2-05c.json").write_text(
                json.dumps(mw_report, indent=2), encoding="utf-8"
            )
            print("  Two-process multi-worker consistency PASSED!")
    finally:
        w2_proc.terminate()
        try:
            w2_proc.wait(timeout=8)
        except Exception:
            w2_proc.kill()

    # =========================================================================
    # WORKSTREAM E: BACKEND LATENCY & BURST THROUGHPUT RE-BENCHMARK
    # =========================================================================
    print("=== Workstream E: Backend Performance Re-benchmark (after cache hardening) ===")
    endpoints = [
        ("health", "/api/v1/health"),
        ("destinations_catalog", "/api/v1/concierge/destinations"),
        ("destination_detail_dalat", "/api/v1/concierge/destinations/da-lat"),
        ("concierge_status", "/api/v1/concierge/status"),
    ]
    latency_results: dict[str, Any] = {}
    with httpx.Client(base_url=LIVE_API, timeout=15.0) as client:
        for name, path in endpoints:
            # 2 warmup requests
            for _ in range(2):
                r = client.get(path)
                assert r.status_code == 200
            samples: list[float] = []
            for _ in range(25):
                t0 = time.perf_counter()
                r = client.get(path)
                assert r.status_code == 200
                samples.append((time.perf_counter() - t0) * 1000.0)
            latency_results[name] = {
                "path": path,
                "samples": len(samples),
                "mean_ms": round(statistics.mean(samples), 2),
                "p50_ms": _percentile(samples, 50),
                "p95_ms": _percentile(samples, 95),
                "p99_ms": _percentile(samples, 99),
            }
            print(f"  {name}: p50={latency_results[name]['p50_ms']}ms p95={latency_results[name]['p95_ms']}ms")

    # Concurrent burst throughput (60 requests across 10 workers on /destinations/da-lat)
    def _hit(_: int) -> tuple[int, float]:
        t0 = time.perf_counter()
        r = httpx.get(f"{LIVE_API}/api/v1/concierge/destinations/da-lat", timeout=15.0)
        return r.status_code, (time.perf_counter() - t0) * 1000.0

    burst_t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        burst_res = list(pool.map(_hit, range(60)))
    burst_elapsed_s = time.perf_counter() - burst_t0
    burst_codes = [c for c, _ in burst_res]
    burst_ms = [ms for _, ms in burst_res]
    assert all(c == 200 for c in burst_codes), f"Burst errors: {burst_codes}"

    perf_report = {
        "phase": "ADORA-V2-05C",
        "measured_at": datetime.now(UTC).isoformat(),
        "endpoints": latency_results,
        "concurrent_burst": {
            "endpoint": "/api/v1/concierge/destinations/da-lat",
            "total_requests": 60,
            "concurrency": 10,
            "success_count": sum(1 for c in burst_codes if c == 200),
            "elapsed_seconds": round(burst_elapsed_s, 3),
            "throughput_req_per_sec": round(60 / burst_elapsed_s, 2),
            "p50_ms": _percentile(burst_ms, 50),
            "p95_ms": _percentile(burst_ms, 95),
        },
    }
    (EVID / "benchmarks/performance-v2-05c.json").write_text(
        json.dumps(perf_report, indent=2), encoding="utf-8"
    )
    print(f"  Burst throughput: {perf_report['concurrent_burst']['throughput_req_per_sec']} req/s (p50={perf_report['concurrent_burst']['p50_ms']}ms)")
    print("=== WORKSTREAMS C, D (MULTI-WORKER) & E PASSED ===")


if __name__ == "__main__":
    main()
