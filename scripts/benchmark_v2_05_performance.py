"""ADORA V2-05 Reproducible Performance Benchmark, Two-Process Multi-Worker & Backup/Restore Verification.

Measures:
1. Backend API p50 / p95 / max latency, throughput, and error rate across customer & admin routes.
2. True two-process uvicorn multi-worker CMS publish/rollback propagation latency (Worker A -> Worker B).
3. Authoritative CMS coverage audit (34 units, 170 discovery = 44 settlement + 126 attraction, 407 pilot).
4. Bounded PostgreSQL pg_dump -> pg_restore verification into a separate disposable database target.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / "services" / "api" / ".venv" / "Scripts" / "python.exe"
EVIDENCE_DIR = ROOT / "docs" / "reports" / "evidence" / "V2-05"


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: float = 20.0,
) -> tuple[int, Any, float]:
    req_headers = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            ms = (time.perf_counter() - t0) * 1000.0
            ct = resp.headers.get("Content-Type", "")
            parsed = json.loads(raw.decode("utf-8")) if (raw and "json" in ct) else raw
            return resp.status, parsed, ms
    except urllib.error.HTTPError as err:
        raw = err.read()
        ms = (time.perf_counter() - t0) * 1000.0
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = raw.decode("utf-8", errors="replace")
        return err.code, parsed, ms


def _summarize(samples: list[float], errors: int = 0) -> dict[str, Any]:
    if not samples:
        return {"count": 0, "errors": errors}
    ordered = sorted(samples)
    p95_idx = min(len(ordered) - 1, max(0, int(round(0.95 * (len(ordered) - 1)))))
    return {
        "count": len(ordered),
        "errors": errors,
        "error_rate": round(errors / max(1, len(ordered) + errors), 4),
        "min_ms": round(ordered[0], 2),
        "p50_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(ordered[p95_idx], 2),
        "mean_ms": round(statistics.mean(ordered), 2),
        "max_ms": round(ordered[-1], 2),
    }


def _bench_endpoint(
    url: str,
    n: int,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    samples: list[float] = []
    errors = 0
    for _ in range(n):
        status, _, ms = _http_json(url, method=method, headers=headers, body=body)
        if 200 <= status < 300:
            samples.append(ms)
        else:
            errors += 1
    return _summarize(samples, errors)


def _wait_health(base_url: str, timeout_s: float = 25.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            code, _, _ = _http_json(f"{base_url}/api/v1/health", timeout=2.0)
            if code == 200:
                return
        except Exception:
            pass
        time.sleep(0.35)
    raise RuntimeError(f"Server did not become healthy at {base_url}")


def run_two_process_multiworker_test(runtime_meta: dict[str, Any]) -> dict[str, Any]:
    """Start two independent uvicorn workers on ports 8138 & 8139 against disposable pytest DB."""
    env = os.environ.copy()
    for k, v in runtime_meta["environment"].items():
        env[k] = str(v)
    base_db_url = str(runtime_meta["environment"]["DATABASE_URL"])
    test_db_url = base_db_url.rsplit("/", 1)[0] + "/adora_pe01_v205_pytest"
    env["DATABASE_URL"] = test_db_url
    env["REDIS_URL"] = f"redis://127.0.0.1:{runtime_meta['ports']['redis']}/3"

    run_server = ROOT / "services" / "api" / "scripts" / "run_server.py"
    p_a = subprocess.Popen(
        [str(PYTHON), str(run_server), "--host", "127.0.0.1", "--port", "8138"],
        cwd=str(ROOT / "services" / "api"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    p_b = subprocess.Popen(
        [str(PYTHON), str(run_server), "--host", "127.0.0.1", "--port", "8139"],
        cwd=str(ROOT / "services" / "api"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        worker_a = "http://127.0.0.1:8138"
        worker_b = "http://127.0.0.1:8139"
        _wait_health(worker_a)
        _wait_health(worker_b)

        # Bootstrap two distinct staff users directly on disposable pytest DB for publish/rollback
        tag = f"mw{int(time.time()) % 100000}"
        pw = "AdoraV205!MultiWorker#2026"
        ed_email = f"ed-{tag}@adora.example.com"
        sa_email = f"sa-{tag}@adora.example.com"
        bootstrap_py = f"""
from datetime import UTC, datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.domain.models import User, UserRole, StaffRoleAssignment
from app.modules.identity.security import hash_password

eng = create_engine({test_db_url!r})
with Session(eng) as s:
    with s.begin():
        for em, role in [({ed_email!r}, "content_editor"), ({sa_email!r}, "super_admin")]:
            u = User(email=em, password_hash=hash_password({pw!r}), display_name=role, status="active", email_verified_at=datetime.now(UTC))
            s.add(u)
            s.flush()
            s.add(UserRole(user_id=u.id, role="admin"))
            s.add(StaffRoleAssignment(user_id=u.id, role_code=role, reason="v205_mw_bench"))
eng.dispose()
"""
        subprocess.run(
            [str(PYTHON), "-c", bootstrap_py],
            cwd=str(ROOT / "services" / "api"),
            env=env,
            check=True,
        )

        # Login editor & super_admin on Worker A
        _, ed_login, _ = _http_json(
            f"{worker_a}/api/v1/admin/auth/login",
            method="POST",
            body={"email": ed_email, "password": pw},
        )
        _, sa_login, _ = _http_json(
            f"{worker_a}/api/v1/admin/auth/login",
            method="POST",
            body={"email": sa_email, "password": pw},
        )
        ed_h = {"Authorization": f"Bearer {ed_login['access_token']}"}
        sa_h = {"Authorization": f"Bearer {sa_login['access_token']}"}

        # Warm Worker B cache before publish
        c_warm, warm_det, warm_ms = _http_json(f"{worker_b}/api/v1/concierge/destinations/da-lat")
        assert c_warm == 200
        baseline_tagline = warm_det["tagline"]

        # Create draft -> submit -> approve -> publish v1 on Worker A
        marker_v1 = f"Đà Lạt đồng bộ hai tiến trình {tag} bản 1."
        c1, d1, _ = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/entries",
            method="POST",
            headers=ed_h,
            body={
                "source_entry_id": "cluster:dalat",
                "entity_scope": "pilot_cluster",
                "display_name": "Đà Lạt",
                "editorial_summary": marker_v1,
                "tagline": marker_v1,
                "story": marker_v1,
                "intent_tags": ["nature", "quiet"],
                "editorial_weight": 15,
                "reference_kind": "cluster",
            },
        )
        assert c1 == 201, d1
        c2, _, _ = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/entries/{d1['id']}/submit",
            method="POST",
            headers=ed_h,
        )
        assert c2 == 200
        c3, _, _ = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/entries/{d1['id']}/review",
            method="POST",
            headers=sa_h,
            body={"decision": "approve", "review_notes": "Multi-worker v1 verify"},
        )
        assert c3 == 200
        t_pub = time.perf_counter()
        c4, pub1, pub_ms = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/publications",
            method="POST",
            headers=sa_h,
            body={"change_summary": f"Multi-worker v1 {tag}"},
        )
        assert c4 == 201, pub1

        # Immediately read from SEPARATE OS PROCESS Worker B!
        cb1, det_b1, b1_ms = _http_json(f"{worker_b}/api/v1/concierge/destinations/da-lat")
        pub_prop_ms = (time.perf_counter() - t_pub) * 1000.0
        assert cb1 == 200
        pub_reflected_first_req = det_b1["tagline"] == marker_v1

        # Publish v2 on Worker A, verify Worker B sees v2, then rollback to v1 on Worker A, verify Worker B sees v1!
        marker_v2 = f"Đà Lạt đồng bộ hai tiến trình {tag} bản 2."
        _, d2, _ = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/entries",
            method="POST",
            headers=ed_h,
            body={
                "source_entry_id": "cluster:dalat",
                "entity_scope": "pilot_cluster",
                "display_name": "Đà Lạt",
                "editorial_summary": marker_v2,
                "tagline": marker_v2,
                "story": marker_v2,
                "intent_tags": ["nature", "quiet"],
                "editorial_weight": 20,
                "reference_kind": "cluster",
            },
        )
        _http_json(
            f"{worker_a}/api/v1/admin/knowledge/entries/{d2['id']}/submit",
            method="POST",
            headers=ed_h,
        )
        _http_json(
            f"{worker_a}/api/v1/admin/knowledge/entries/{d2['id']}/review",
            method="POST",
            headers=sa_h,
            body={"decision": "approve", "review_notes": "Multi-worker v2 verify"},
        )
        _, pub2, _ = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/publications",
            method="POST",
            headers=sa_h,
            body={"change_summary": f"Multi-worker v2 {tag}"},
        )
        cb2, det_b2, _ = _http_json(f"{worker_b}/api/v1/concierge/destinations/da-lat")
        v2_reflected_first_req = cb2 == 200 and det_b2["tagline"] == marker_v2

        t_rb = time.perf_counter()
        c_rb, rb_res, rb_ms = _http_json(
            f"{worker_a}/api/v1/admin/knowledge/publications/{pub1['version_no']}/rollback",
            method="POST",
            headers=sa_h,
            body={"reason": f"Rollback test {tag}"},
        )
        assert c_rb == 201, rb_res
        cb3, det_b3, b3_ms = _http_json(f"{worker_b}/api/v1/concierge/destinations/da-lat")
        rb_prop_ms = (time.perf_counter() - t_rb) * 1000.0
        rb_reflected_first_req = cb3 == 200 and det_b3["tagline"] == marker_v1

        return {
            "passed": pub_reflected_first_req and v2_reflected_first_req and rb_reflected_first_req,
            "worker_a_port": 8138,
            "worker_b_port": 8139,
            "worker_a_pid": p_a.pid,
            "worker_b_pid": p_b.pid,
            "warm_read_ms": round(warm_ms, 2),
            "publish_v1_ms": round(pub_ms, 2),
            "worker_b_read_after_publish_ms": round(b1_ms, 2),
            "publish_end_to_end_propagation_ms": round(pub_prop_ms, 2),
            "publish_reflected_on_first_request": pub_reflected_first_req,
            "publish_v2_reflected_on_first_request": v2_reflected_first_req,
            "rollback_ms": round(rb_ms, 2),
            "worker_b_read_after_rollback_ms": round(b3_ms, 2),
            "rollback_end_to_end_propagation_ms": round(rb_prop_ms, 2),
            "rollback_reflected_on_first_request": rb_reflected_first_req,
            "baseline_tagline_length": len(baseline_tagline),
        }
    finally:
        for proc in (p_a, p_b):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def run_backup_restore_verification(runtime_meta: dict[str, Any]) -> dict[str, Any]:
    """Verify bounded pg_dump -> pg_restore into a separate disposable database target."""
    pg_container = runtime_meta["containers"]["postgres"]
    source_db = runtime_meta["database"]
    restore_db = "adora_pe01_v205_restore_verify"
    dump_path_in_container = "/tmp/adora_v205_verify.dump"

    def _docker_psql(db: str, sql: str) -> str:
        res = subprocess.run(
            ["docker", "exec", pg_container, "psql", "-U", "adora", "-d", db, "-tA", "-c", sql],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()

    t0 = time.perf_counter()
    subprocess.run(
        [
            "docker",
            "exec",
            pg_container,
            "pg_dump",
            "-U",
            "adora",
            "-d",
            source_db,
            "-Fc",
            "-f",
            dump_path_in_container,
        ],
        check=True,
        capture_output=True,
    )
    dump_ms = (time.perf_counter() - t0) * 1000.0

    dump_size = int(
        subprocess.run(
            ["docker", "exec", pg_container, "stat", "-c", "%s", dump_path_in_container],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    )

    _docker_psql("postgres", f"DROP DATABASE IF EXISTS {restore_db} WITH (FORCE);")
    _docker_psql("postgres", f"CREATE DATABASE {restore_db};")
    _docker_psql(restore_db, "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    t1 = time.perf_counter()
    subprocess.run(
        [
            "docker",
            "exec",
            pg_container,
            "pg_restore",
            "-U",
            "adora",
            "-d",
            restore_db,
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            dump_path_in_container,
        ],
        check=True,
        capture_output=True,
    )
    restore_ms = (time.perf_counter() - t1) * 1000.0

    def _snapshot_counts(db: str) -> dict[str, Any]:
        tables = int(
            _docker_psql(
                db,
                "SELECT count(*) FROM information_schema.tables WHERE table_schema='adora' AND table_type='BASE TABLE';",
            )
        )
        cols = int(
            _docker_psql(
                db,
                "SELECT count(*) FROM information_schema.columns WHERE table_schema='adora';",
            )
        )
        rev = _docker_psql(db, "SELECT version_num FROM public.alembic_version LIMIT 1;")
        users = int(_docker_psql(db, "SELECT count(*) FROM adora.users;"))
        roles = int(_docker_psql(db, "SELECT count(*) FROM adora.admin_roles;"))
        settings = int(_docker_psql(db, "SELECT count(*) FROM adora.admin_system_settings;"))
        orders = int(_docker_psql(db, "SELECT count(*) FROM adora.service_orders;"))
        dossiers = int(_docker_psql(db, "SELECT count(*) FROM adora.service_order_journeys;"))
        pdf_hashes = _docker_psql(
            db,
            "SELECT COALESCE(string_agg(order_id::text || ':' || COALESCE(pdf_sha256, 'none'), ',' ORDER BY order_id), 'empty') FROM adora.service_order_journeys;",
        )
        return {
            "table_count": tables,
            "column_count": cols,
            "alembic_version": rev,
            "users": users,
            "admin_roles": roles,
            "admin_system_settings": settings,
            "service_orders": orders,
            "service_order_journeys": dossiers,
            "pdf_sha256_manifest": hashlib.sha256(pdf_hashes.encode()).hexdigest(),
        }

    src_stats = _snapshot_counts(source_db)
    dst_stats = _snapshot_counts(restore_db)
    exact_match = src_stats == dst_stats

    # Clean up temporary restore DB & container dump file without touching source DB
    _docker_psql("postgres", f"DROP DATABASE IF EXISTS {restore_db} WITH (FORCE);")
    subprocess.run(
        ["docker", "exec", pg_container, "rm", "-f", dump_path_in_container],
        check=True,
    )

    return {
        "verified_at": datetime.now(UTC).isoformat(),
        "source_database": source_db,
        "restore_target_database": restore_db,
        "restore_target_dropped_after_verify": True,
        "dump_format": "pg_dump custom (-Fc)",
        "dump_bytes": dump_size,
        "dump_ms": round(dump_ms, 2),
        "restore_ms": round(restore_ms, 2),
        "source_metrics": src_stats,
        "restored_metrics": dst_stats,
        "exact_match": exact_match,
    }


def main() -> None:
    run_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        r"F:\Coding\Adora System Mega Project\v2-05-showcase-20261201"
    )
    meta = json.loads((run_dir / "v2-runtime.json").read_text(encoding="utf-8"))
    api_base = f"http://127.0.0.1:{meta['ports']['api']}"

    # Bootstrap temporary super_admin on pytest DB? No: benchmark the showcase API directly
    # using clean read-only endpoints + an isolated admin account we bootstrap for Ops Studio!
    bench_env = os.environ.copy()
    bench_env["ADORA_BENCH_SA_PASS"] = "AdoraV205!Owner#2026"
    subprocess.run(
        [
            str(PYTHON),
            str(ROOT / "scripts" / "v2_local_runtime.py"),
            "bootstrap-admin",
            "--run",
            str(run_dir),
            "--email",
            "owner-admin@adora.example.com",
            "--display-name",
            "ADORA Super Admin",
            "--role",
            "super_admin",
            "--password-env",
            "ADORA_BENCH_SA_PASS",
        ],
        env=bench_env,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    c_sa, sa_login, sa_login_ms = _http_json(
        f"{api_base}/api/v1/admin/auth/login",
        method="POST",
        body={"email": "owner-admin@adora.example.com", "password": "AdoraV205!Owner#2026"},
    )
    assert c_sa == 200, sa_login
    sa_h = {"Authorization": f"Bearer {sa_login['access_token']}"}

    # Fetch authoritative CMS coverage audit
    c_cov, coverage_data, _ = _http_json(f"{api_base}/api/v1/admin/knowledge/coverage", headers=sa_h)
    assert c_cov == 200, coverage_data

    # Create a single anonymous concierge conversation to benchmark workspace mutation cleanly
    c_conv, conv_data, conv_create_ms = _http_json(
        f"{api_base}/api/v1/concierge/conversations", method="POST", body={}
    )
    assert c_conv == 201, conv_data
    conv_id = conv_data["id"]
    guest_h = {"X-Adora-Concierge-Guest": conv_data["guest_token"]}
    rev = conv_data["revision"]

    ws_samples: list[float] = []
    ws_errors = 0
    for i, pace in enumerate(["slow", "balanced", "slow", "balanced", "slow", "balanced"]):
        code, body, ms = _http_json(
            f"{api_base}/api/v1/concierge/conversations/{conv_id}/workspace",
            method="POST",
            headers=guest_h,
            body={
                "expected_revision": rev,
                "destination_cluster": "dalat",
                "origin": "SGN",
                "days": 3,
                "travelers": 2,
                "pace": pace,
            },
        )
        if code == 200:
            ws_samples.append(ms)
            rev = body["revision"]
        else:
            ws_errors += 1

    # Delete the temporary benchmark conversation so showcase DB stays spotless
    _http_json(
        f"{api_base}/api/v1/concierge/conversations/{conv_id}",
        method="DELETE",
        headers=guest_h,
    )

    endpoints: dict[str, Any] = {
        "health_check": _bench_endpoint(f"{api_base}/api/v1/health", 30),
        "concierge_status": _bench_endpoint(f"{api_base}/api/v1/concierge/status", 20),
        "discovery_catalog_170": _bench_endpoint(f"{api_base}/api/v1/concierge/destinations", 20),
        "destination_detail_dalat": _bench_endpoint(
            f"{api_base}/api/v1/concierge/destinations/da-lat", 20
        ),
        "workspace_compose_and_mutate": _summarize(ws_samples, ws_errors),
        "admin_auth_login_single": {"single_ms": round(sa_login_ms, 2)},
        "admin_overview": _bench_endpoint(f"{api_base}/api/v1/admin/overview", 15, headers=sa_h),
        "admin_customers_list": _bench_endpoint(
            f"{api_base}/api/v1/admin/customers", 15, headers=sa_h
        ),
        "admin_knowledge_coverage": _bench_endpoint(
            f"{api_base}/api/v1/admin/knowledge/coverage", 15, headers=sa_h
        ),
        "admin_knowledge_catalog_page": _bench_endpoint(
            f"{api_base}/api/v1/admin/knowledge/catalog?limit=50", 15, headers=sa_h
        ),
        "admin_pilot_places_page": _bench_endpoint(
            f"{api_base}/api/v1/admin/knowledge/pilot-places?limit=40", 15, headers=sa_h
        ),
        "admin_orders_list": _bench_endpoint(f"{api_base}/api/v1/admin/orders", 15, headers=sa_h),
    }

    # Concurrent read load burst (10 workers x 5 requests = 50 concurrent discovery/detail calls)
    burst_t0 = time.perf_counter()
    burst_latencies: list[float] = []
    burst_errors = 0

    def _burst_job(idx: int) -> tuple[int, float]:
        path = "/api/v1/concierge/destinations" if idx % 2 == 0 else "/api/v1/concierge/destinations/da-lat"
        code, _, ms = _http_json(f"{api_base}{path}")
        return code, ms

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        for code, ms in pool.map(_burst_job, range(50)):
            if code == 200:
                burst_latencies.append(ms)
            else:
                burst_errors += 1
    burst_total_s = time.perf_counter() - burst_t0
    concurrency_burst = {
        **_summarize(burst_latencies, burst_errors),
        "workers": 10,
        "total_requests": 50,
        "total_wall_seconds": round(burst_total_s, 3),
        "throughput_rps": round(50.0 / max(0.001, burst_total_s), 2),
    }

    # True two-process multi-worker test
    multi_worker = run_two_process_multiworker_test(meta)

    # Bounded PostgreSQL backup & restore test
    backup_restore = run_backup_restore_verification(meta)

    (EVIDENCE_DIR / "benchmarks").mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "verification").mkdir(parents=True, exist_ok=True)

    perf_payload = {
        "measured_at": datetime.now(UTC).isoformat(),
        "runtime_dir": str(run_dir),
        "api_base_url": api_base,
        "gemini_enabled": False,
        "backend_endpoints": endpoints,
        "concurrent_read_burst": concurrency_burst,
        "multi_worker_consistency": multi_worker,
    }
    (EVIDENCE_DIR / "benchmarks" / "backend-performance-and-multiworker.json").write_text(
        json.dumps(perf_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (EVIDENCE_DIR / "verification" / "cms-coverage-audit.json").write_text(
        json.dumps(
            {
                "verified_at": datetime.now(UTC).isoformat(),
                "coverage": coverage_data,
                "reconciliation_passed": (
                    coverage_data["province_count"] == 34
                    and coverage_data["national_discovery_total"] == 170
                    and coverage_data["settlement_anchor_count"] == 44
                    and coverage_data["attraction_reference_count"] == 126
                    and coverage_data["pilot_cluster_count"] == 3
                    and coverage_data["pilot_eligible_activity_total"] == 407
                ),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (EVIDENCE_DIR / "verification" / "backup-restore-verification.json").write_text(
        json.dumps(backup_restore, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "status": "OK",
                "multi_worker_passed": multi_worker["passed"],
                "multi_worker_publish_prop_ms": multi_worker["publish_end_to_end_propagation_ms"],
                "multi_worker_rollback_prop_ms": multi_worker["rollback_end_to_end_propagation_ms"],
                "backup_restore_exact_match": backup_restore["exact_match"],
                "burst_rps": concurrency_burst["throughput_rps"],
                "discovery_p95_ms": endpoints["discovery_catalog_170"]["p95_ms"],
                "workspace_p95_ms": endpoints["workspace_compose_and_mutate"]["p95_ms"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
