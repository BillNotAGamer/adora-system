"""Repository-owned reproducible local runtime CLI for ADORA V2.

Zero dependency on agent scratch/brain directories. All runtime state, secrets,
PID files, logs, and local email sink envelopes stay strictly inside a dedicated
external directory outside the Git repository.

Commands:
  prepare  Provision disposable local PostgreSQL + Redis, migrate to Alembic head
           (0007_admin_operations), audit schema, and write runtime metadata.
  start    Ensure containers are running, start FastAPI + Next.js production server,
           and wait for full health readiness.
  check    Verify PostgreSQL, Redis, Alembic revision, API health, Web routes,
           email sink configuration, and Gemini disabled default.
  stop     Stop API + Web processes (optionally also stop containers without deleting
           volumes so restart persistence works cleanly).
  status   Show live container/process/port status without exposing secrets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "services" / "api"
WEB_DIR = ROOT / "apps" / "web"
PYTHON = API_DIR / ".venv" / "Scripts" / "python.exe"
DEFAULT_WORKSPACE = ROOT.parent / "adora-data-workspace"
DEFAULT_CHROME = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
EXPECTED_REVISION = "0011_survey_discovery_ai"
LABEL_KEY = "adora.v2-runtime.owner"
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
ALLOWED_R2_ENV_KEYS = frozenset(
    {
        "MEDIA_STORAGE_PROVIDER",
        "R2_ENABLED",
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET_NAME",
        "R2_ENDPOINT_URL",
        "R2_REGION",
        "R2_PRIVATE_PREFIX",
        "R2_PUBLISHED_PREFIX",
        "R2_TEST_PREFIX",
        "R2_PUBLIC_ACCESS",
        "R2_PUBLIC_BASE_URL",
        "R2_PRESIGNED_URL_EXPIRY_SECONDS",
        "R2_LIVE_TEST_ENABLED",
        "MEDIA_MAX_UPLOAD_MB",
        "MEDIA_MAX_BATCH_FILES",
        "MEDIA_MAX_IMAGE_PIXELS",
        "MEDIA_OPTIMIZED_FORMAT",
        "MEDIA_WEBP_QUALITY",
        "MEDIA_THUMBNAIL_WIDTH",
        "MEDIA_CARD_WIDTH",
        "MEDIA_HERO_WIDTH",
    }
)
ALLOWED_BREVO_ENV_KEYS = frozenset(
    {
        "EMAIL_PROVIDER",
        "EMAIL_DELIVERY_MODE",
        "BREVO_API_KEY",
        "BREVO_API_URL",
        "EMAIL_TIMEOUT_SECONDS",
        "EMAIL_MAX_RETRIES",
        "EMAIL_FROM_NAME",
        "EMAIL_FROM_ADDRESS",
        "EMAIL_REPLY_TO",
        "BREVO_TEST_RECIPIENT",
        "BREVO_LIVE_TEST_ENABLED",
        "BREVO_LIVE_TEST_MAX_MESSAGES",
        "EMAIL_OTP_LENGTH",
        "EMAIL_OTP_EXPIRY_SECONDS",
        "EMAIL_OTP_RESEND_COOLDOWN_SECONDS",
        "EMAIL_OTP_MAX_ATTEMPTS",
        "EMAIL_OUTBOX_POLL_INTERVAL_SECONDS",
    }
)

sys.path.insert(0, str(API_DIR))
from app.infrastructure.database_safety import validate_local_target


def _ensure_external_dir(path: Path) -> Path:
    resolved = path.resolve()
    repo_root = ROOT.resolve()
    if (
        resolved == repo_root
        or repo_root in resolved.parents
        or resolved == repo_root.parent
        or resolved == Path(resolved.anchor)
    ):
        raise ValueError(
            "Runtime directory must be a dedicated external directory outside the Git repository"
        )
    return resolved


def _load_external_env_file(
    path: Path, allowed_keys: frozenset[str], label: str
) -> dict[str, str]:
    """Read an authorized external .env file without copying or logging secret values."""
    resolved = path.resolve()
    repo_root = ROOT.resolve()
    if resolved == repo_root or repo_root in resolved.parents:
        raise ValueError(f"{label} must reside outside the Git repository")
    if not resolved.is_file():
        raise FileNotFoundError(f"External {label} file not found: {resolved}")
    parsed: dict[str, str] = {}
    for raw_line in resolved.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        k = key.strip()
        if k not in allowed_keys:
            continue
        v = val.strip()
        if len(v) >= 2 and ((v[0] == v[-1] == '"') or (v[0] == v[-1] == "'")):
            v = v[1:-1]
        parsed[k] = v
    return parsed


def _load_external_brevo_env(path: Path) -> dict[str, str]:
    return _load_external_env_file(path, ALLOWED_BREVO_ENV_KEYS, "brevo.env")


def _load_external_r2_env(path: Path) -> dict[str, str]:
    return _load_external_env_file(path, ALLOWED_R2_ENV_KEYS, "r2.env")


def _query_email_queue_summary(db_url: str) -> dict[str, Any]:
    from sqlalchemy import create_engine
    from sqlalchemy import text as sa_text

    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                sa_text(
                    "SELECT status, count(*) FROM adora.email_outbox_messages GROUP BY status"
                )
            ).all()
            counts = {str(r[0]): int(r[1]) for r in rows}
            quota = conn.execute(
                sa_text(
                    "SELECT live_requests_used, max_requests FROM adora.email_live_quota_ledger "
                    "WHERE scope_key = 'brevo_live_test_default'"
                )
            ).first()
            return {
                "total": sum(counts.values()),
                "pending": counts.get("pending", 0),
                "processing": counts.get("processing", 0),
                "retry_scheduled": counts.get("retry_scheduled", 0),
                "provider_accepted": counts.get("provider_accepted", 0),
                "delivered": counts.get("delivered", 0),
                "failed": counts.get("failed", 0),
                "uncertain_delivery": counts.get("uncertain_delivery", 0),
                "expired": counts.get("expired", 0),
                "cancelled": counts.get("cancelled", 0),
                "live_requests_used": int(quota[0]) if quota else 0,
                "live_max_requests": int(quota[1]) if quota else 5,
            }
    finally:
        engine.dispose()


def _check_port_free(port: int) -> None:
    if not 1024 <= port <= 65535:
        raise ValueError(f"Unprivileged port required (1024..65535), got {port}")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise ValueError(f"Port 127.0.0.1:{port} is already in use") from exc


def _port_listening(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _write_json(path: Path, data: Any) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _run_cmd(
    args: list[str],
    run_dir: Path,
    *,
    env: dict[str, str] | None = None,
    cwd: Path = ROOT,
    input_text: str | None = None,
    timeout: int = 240,
) -> str:
    result = subprocess.run(
        args,
        check=False,
        cwd=cwd,
        env=env,
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        creationflags=HIDDEN,
        timeout=timeout,
    )
    with (run_dir / "commands.log").open("a", encoding="utf-8") as log:
        log.write(f"\n[{datetime.now(UTC).isoformat()}] CMD: {' '.join(args)}\n")
        if result.stdout:
            log.write(result.stdout)
        if result.stderr:
            log.write(result.stderr)
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {result.returncode}): {args[0]} — inspect {run_dir / 'commands.log'}"
        )
    return result.stdout


def _http_get(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 4.0,
) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    # Loopback health probes must bypass any host HTTP_PROXY / HTTPS_PROXY.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, ""


def _wait_http(
    url: str,
    *,
    expected_status: int = 200,
    headers: dict[str, str] | None = None,
    timeout_seconds: int = 45,
) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        code, _ = _http_get(url, headers=headers, timeout=3.0)
        if code == expected_status:
            return True
        time.sleep(0.5)
    return False


def _load_state(run_dir: Path) -> dict[str, Any]:
    resolved = _ensure_external_dir(run_dir)
    state_file = resolved / "v2-runtime.json"
    if not state_file.is_file():
        raise FileNotFoundError(
            f"Runtime metadata not found at {state_file}; run 'prepare' first"
        )
    data: dict[str, Any] = json.loads(state_file.read_text(encoding="utf-8"))
    validate_local_target(data["environment"]["DATABASE_URL"])
    return data


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        proc = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            check=False,
            capture_output=True,
            text=True,
            creationflags=HIDDEN,
        )
        return str(pid) in proc.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _kill_pid_tree(pid: int | None) -> None:
    if not pid or pid <= 0:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            check=False,
            capture_output=True,
            creationflags=HIDDEN,
        )
    else:
        try:
            os.kill(pid, 15)
        except OSError:
            pass


def _spawn_detached(
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    stdout_file: Any,
    stderr_file: Any,
) -> subprocess.Popen[bytes]:
    if os.name == "nt":
        breakaway = 0x01000000  # CREATE_BREAKAWAY_FROM_JOB
        base_flags = (
            HIDDEN | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
        try:
            return subprocess.Popen(
                args,
                cwd=cwd,
                env=env,
                stdout=stdout_file,
                stderr=stderr_file,
                creationflags=base_flags | breakaway,
            )
        except OSError:
            return subprocess.Popen(
                args,
                cwd=cwd,
                env=env,
                stdout=stdout_file,
                stderr=stderr_file,
                creationflags=base_flags,
            )
    return subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdout=stdout_file,
        stderr=stderr_file,
        start_new_session=True,
    )


def _listener_pid(port: int) -> int | None:
    if os.name != "nt":
        return None
    cmd = (
        f"$c = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort {port} "
        "-State Listen -ErrorAction SilentlyContinue | Select-Object -First 1; "
        "if ($c) { $c.OwningProcess }"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        check=False,
        capture_output=True,
        text=True,
        creationflags=HIDDEN,
    )
    raw = proc.stdout.strip()
    return int(raw) if raw.isdigit() else None


def cmd_prepare(args: argparse.Namespace) -> None:
    run_dir = _ensure_external_dir(Path(args.run))
    if run_dir.exists():
        raise ValueError(
            f"Target directory already exists: {run_dir}. Choose a fresh path."
        )
    ports: list[int] = args.ports
    if len(set(ports)) != 4:
        raise ValueError("Four distinct ports required: <pg> <redis> <api> <web>")
    for port in ports:
        _check_port_free(port)

    pg_port, redis_port, api_port, web_port = ports
    workspace = Path(args.workspace).resolve()
    if not workspace.is_dir():
        raise ValueError(f"Data workspace directory not found: {workspace}")
    if not PYTHON.is_file():
        raise ValueError(f"API Python venv not found: {PYTHON}")
    if not shutil.which("docker") or not shutil.which("node"):
        raise ValueError("Docker and Node.js must be installed on PATH")

    run_dir.mkdir(parents=True)
    email_sink_dir = run_dir / "email-sink"
    documents_dir = run_dir / "documents"
    admin_media_dir = run_dir / "admin-media"
    logs_dir = run_dir / "logs"
    email_sink_dir.mkdir()
    documents_dir.mkdir()
    admin_media_dir.mkdir()
    logs_dir.mkdir()

    owner = secrets.token_hex(12)
    pg_password = secrets.token_hex(16)
    disposable_token = secrets.token_hex(24)
    local_attestation = disposable_token
    jwt_key = secrets.token_hex(32)
    otp_hmac_key = secrets.token_hex(32)
    outbox_enc_key = secrets.token_hex(32)
    brevo_env_path = str(Path(args.brevo_env).resolve()) if args.brevo_env else None
    if brevo_env_path:
        # Validate location & readability without ever writing secret values into v2-runtime.json
        _load_external_brevo_env(Path(brevo_env_path))
    db_name = f"adora_pe01_v2_{owner[:8]}"
    pg_container = f"adora-v2-pg-{owner[:8]}"
    redis_container = f"adora-v2-redis-{owner[:8]}"
    catalog_file = run_dir / "illustrative-catalog.json"
    shutil.copyfile(
        API_DIR / "tests" / "fixtures" / "demo_service_catalog.json", catalog_file
    )

    pg_env_file = run_dir / ".postgres.env"
    pg_env_file.write_text(
        f"POSTGRES_USER=adora\nPOSTGRES_PASSWORD={pg_password}\nPOSTGRES_DB={db_name}\n",
        encoding="utf-8",
    )

    _run_cmd(
        [
            "docker",
            "run",
            "--pull=never",
            "-d",
            "--name",
            pg_container,
            "--label",
            f"{LABEL_KEY}={owner}",
            "-p",
            f"127.0.0.1:{pg_port}:5432",
            "--env-file",
            str(pg_env_file),
            "postgis/postgis:17-3.5",
        ],
        run_dir,
    )
    _run_cmd(
        [
            "docker",
            "run",
            "--pull=never",
            "-d",
            "--name",
            redis_container,
            "--label",
            f"{LABEL_KEY}={owner}",
            "-p",
            f"127.0.0.1:{redis_port}:6379",
            "redis:7.4-alpine",
        ],
        run_dir,
    )

    for _ in range(45):
        ready = subprocess.run(
            [
                "docker",
                "exec",
                pg_container,
                "pg_isready",
                "-U",
                "adora",
                "-d",
                db_name,
            ],
            check=False,
            capture_output=True,
            creationflags=HIDDEN,
        )
        if ready.returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("Disposable PostgreSQL did not become ready in time")

    _run_cmd(
        [
            "docker",
            "exec",
            "-i",
            pg_container,
            "psql",
            "-U",
            "adora",
            "-d",
            db_name,
            "-v",
            "ON_ERROR_STOP=1",
        ],
        run_dir,
        input_text=f"COMMENT ON DATABASE {db_name} IS 'adora-pe01-disposable:{disposable_token}';",
    )

    db_url = f"postgresql+psycopg://adora:{pg_password}@127.0.0.1:{pg_port}/{db_name}"
    redis_url = f"redis://127.0.0.1:{redis_port}/0"
    web_origin = f"http://127.0.0.1:{web_port}"
    api_base = f"http://127.0.0.1:{api_port}"

    environment: dict[str, str] = {
        "DATABASE_URL": db_url,
        "REDIS_URL": redis_url,
        "ADORA_DISPOSABLE_TOKEN": disposable_token,
        "ADORA_CUSTOMER_LOCAL_ATTESTATION": local_attestation,
        "ADORA_DEMO_API_BASE_URL": api_base,
        "ADORA_DEMO_REFERENCE_ENABLED": "true",
        "ADORA_DEMO_PAYMENT_ENABLED": "true",
        "ADORA_DEMO_KNOWLEDGE_WORKSPACE": str(workspace),
        "ADORA_DEMO_DOCUMENT_WORKSPACE": str(documents_dir),
        "ADORA_DEMO_SERVICE_CATALOG_FILE": str(catalog_file),
        "ADORA_DEMO_PDF_EXECUTABLE": str(DEFAULT_CHROME)
        if DEFAULT_CHROME.is_file()
        else "",
        "ADORA_ENVIRONMENT": "test",
        "ADORA_GEMINI_ENABLED": "false",
        "ADORA_CONCIERGE_AI_ENABLED": "false",
        "ADORA_REFERENCE_AI_ENABLED": "false",
        "ADORA_INTENT_AI_ENABLED": "false",
        "ADORA_EMAIL_DELIVERY_MODE": "local_sink",
        "EMAIL_DELIVERY_MODE": "local_sink",
        "BREVO_LIVE_TEST_ENABLED": "false",
        "ADORA_EMAIL_SINK_DIR": str(email_sink_dir),
        "EMAIL_OTP_HMAC_KEY": otp_hmac_key,
        "EMAIL_OUTBOX_ENCRYPTION_KEY": outbox_enc_key,
        "ADORA_ADMIN_MEDIA_DIR": str(admin_media_dir),
        "MEDIA_STORAGE_PROVIDER": "local",
        "R2_ENABLED": "false",
        "R2_PUBLIC_ACCESS": "false",
        "R2_LIVE_TEST_ENABLED": "false",
        "ADORA_PUBLIC_WEB_ORIGIN": web_origin,
        "ADORA_CORS_ORIGINS": json.dumps([web_origin, f"http://localhost:{web_port}"]),
        "JWT_SIGNING_KEY": jwt_key,
    }

    proc_env = {**os.environ, **environment}
    _run_cmd(
        [str(PYTHON), "-m", "alembic", "upgrade", "head"],
        run_dir,
        env=proc_env,
        cwd=API_DIR,
    )
    _run_cmd(
        [str(PYTHON), "-m", "alembic", "check"], run_dir, env=proc_env, cwd=API_DIR
    )
    _run_cmd(
        [str(PYTHON), "scripts/audit_schema.py"], run_dir, env=proc_env, cwd=API_DIR
    )

    if not args.use_existing_build:
        corepack = shutil.which("corepack.cmd") or shutil.which("corepack")
        if not corepack:
            raise RuntimeError("corepack not found on PATH")
        _run_cmd(
            [corepack, "pnpm@12.16.1", "--filter", "@adora/web", "build"],
            run_dir,
            env=proc_env,
            timeout=300,
        )
    if not (WEB_DIR / ".next" / "BUILD_ID").is_file():
        raise RuntimeError(
            "apps/web/.next/BUILD_ID not found; run without --use-existing-build or build web first"
        )

    runtime_meta = {
        "schema_version": "adora-v2-local-runtime-v1",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "owner": owner,
        "database": db_name,
        "containers": {
            "postgres": pg_container,
            "redis": redis_container,
        },
        "ports": {
            "postgres": pg_port,
            "redis": redis_port,
            "api": api_port,
            "web": web_port,
        },
        "paths": {
            "run_dir": str(run_dir),
            "email_sink_dir": str(email_sink_dir),
            "documents_dir": str(documents_dir),
            "admin_media_dir": str(admin_media_dir),
            "logs_dir": str(logs_dir),
            "workspace": str(workspace),
            "brevo_env_file": brevo_env_path,
            "r2_env_file": (
                str(Path(args.r2_env).resolve())
                if getattr(args, "r2_env", None)
                else None
            ),
        },
        "expected_alembic_revision": EXPECTED_REVISION,
        "environment": environment,
    }
    _write_json(run_dir / "v2-runtime.json", runtime_meta)
    # Also write pytest-compatible test environment JSON (leaving JWT_SIGNING_KEY & CORS out for pytest defaults)
    pytest_env = {
        k: v
        for k, v in environment.items()
        if k not in {"JWT_SIGNING_KEY", "ADORA_CORS_ORIGINS"}
    }
    _write_json(run_dir / "local-test-environment.json", pytest_env)

    print(
        json.dumps(
            {
                "status": "PREPARED",
                "run_dir": str(run_dir),
                "database": db_name,
                "alembic_revision": EXPECTED_REVISION,
                "ports": runtime_meta["ports"],
                "email_sink_dir": str(email_sink_dir),
                "brevo_env_linked": bool(brevo_env_path),
                "email_delivery_mode": "local_sink",
                "brevo_live_test_enabled": False,
                "gemini_enabled": False,
                "cloud_access": False,
            },
            indent=2,
        )
    )


def _load_external_key_value_env(
    env_path: Path, allowed_keys: set[str], *, label: str
) -> dict[str, str]:
    """Load allowlisted key=value pairs from an external env file strictly outside Git."""
    resolved = _ensure_external_dir(env_path.parent) / env_path.name
    if not resolved.is_file():
        raise FileNotFoundError(f"External {label} file not found: {resolved}")
    loaded: dict[str, str] = {}
    for raw_line in resolved.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key in allowed_keys and val:
            loaded[key] = val
    return loaded


def cmd_start(args: argparse.Namespace) -> None:
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    pg_container = state["containers"]["postgres"]
    redis_container = state["containers"]["redis"]
    api_port = int(state["ports"]["api"])
    web_port = int(state["ports"]["web"])
    env_map: dict[str, str] = dict(state["environment"])
    env_map["ADORA_BACKEND_BASE_URL"] = f"http://127.0.0.1:{api_port}"

    # Trusted public web origin + explicit CORS origins (never wildcards)
    cors_list: list[str] = []
    try:
        parsed_cors = json.loads(env_map.get("ADORA_CORS_ORIGINS", "[]"))
        if isinstance(parsed_cors, list):
            cors_list = [str(o).rstrip("/") for o in parsed_cors if str(o).strip()]
    except ValueError:
        cors_list = []
    for local_o in (f"http://127.0.0.1:{web_port}", f"http://localhost:{web_port}"):
        if local_o not in cors_list:
            cors_list.append(local_o)

    public_web_origin = getattr(args, "public_web_origin", None)
    if public_web_origin:
        cleaned_origin = str(public_web_origin).strip().rstrip("/")
        if not cleaned_origin.startswith(("https://", "http://127.0.0.1:")):
            raise ValueError("--public-web-origin must be https://... or local loopback http://127.0.0.1:...")
        env_map["ADORA_PUBLIC_WEB_ORIGIN"] = cleaned_origin
        if cleaned_origin not in cors_list:
            cors_list.append(cleaned_origin)
    for extra_o in getattr(args, "extra_trusted_origin", None) or []:
        co = str(extra_o).strip().rstrip("/")
        if co and co.startswith("https://") and co not in cors_list:
            cors_list.append(co)
    env_map["ADORA_CORS_ORIGINS"] = json.dumps(cors_list)

    # Server-to-server Origin Authentication (fail-closed when requested)
    origin_secret = ""
    if getattr(args, "origin_auth_env", None):
        loaded_origin = _load_external_key_value_env(
            Path(args.origin_auth_env),
            {"ADORA_ORIGIN_AUTH_SECRET"},
            label="origin-auth.env",
        )
        origin_secret = loaded_origin.get("ADORA_ORIGIN_AUTH_SECRET", "").strip()
    elif getattr(args, "origin_auth_secret_env", None):
        origin_secret = os.environ.get(str(args.origin_auth_secret_env), "").strip()

    origin_auth_required = bool(origin_secret or getattr(args, "require_origin_auth", False))
    if origin_auth_required:
        if len(origin_secret) < 32:
            raise ValueError(
                "Origin authentication requires ADORA_ORIGIN_AUTH_SECRET (>=32 chars) via "
                "--origin-auth-env or --origin-auth-secret-env"
            )
        env_map["ADORA_ORIGIN_AUTH_REQUIRED"] = "true"
        env_map["ADORA_ORIGIN_AUTH_SECRET"] = origin_secret
        env_map["ADORA_DISABLE_API_DOCS"] = "true"
    else:
        env_map["ADORA_ORIGIN_AUTH_REQUIRED"] = "false"
        env_map.pop("ADORA_ORIGIN_AUTH_SECRET", None)
        env_map["ADORA_DISABLE_API_DOCS"] = (
            "true" if getattr(args, "disable_api_docs", False) else "false"
        )

    # Enforce Gemini disabled by default unless caller explicitly opted in via
    # bounded verification (--enable-demo-gemini) or owner-managed operational mode
    # (--enable-operational-gemini --gemini-operational-env <external-file>).
    gemini_enabled_live = False
    gemini_runtime_model: str | None = None
    if getattr(args, "enable_operational_gemini", False):
        op_env_ref = getattr(args, "gemini_operational_env", None)
        if not op_env_ref:
            raise ValueError(
                "--enable-operational-gemini requires an external --gemini-operational-env file outside Git"
            )
        op_env_path = Path(op_env_ref).resolve(strict=True)
        _ensure_external_dir(op_env_path.parent)
        loaded_op = _load_external_key_value_env(
            op_env_path,
            {
                "GEMINI_API_KEY",
                "ADORA_GEMINI_PROFILE_MODE",
                "ADORA_GEMINI_OPERATIONAL_ENABLED",
                "ADORA_GEMINI_FAST_MODEL",
                "ADORA_GEMINI_PLANNER_MODEL",
                "ADORA_GEMINI_DAILY_BUDGET_USD",
                "ADORA_GEMINI_MONTHLY_BUDGET_USD",
                "ADORA_GEMINI_MAX_REQUESTS_PER_DAY",
                "ADORA_GEMINI_MAX_TOKENS_PER_REQUEST",
                "ADORA_GEMINI_CUSTOMER_RPM_LIMIT",
                "ADORA_GEMINI_APP_RPM_LIMIT",
            },
            label="gemini-operational.env",
        )
        op_key = loaded_op.get("GEMINI_API_KEY", "").strip()
        if not op_key:
            raise ValueError("gemini-operational.env must define GEMINI_API_KEY")
        runtime_model = (
            loaded_op.get("ADORA_GEMINI_PLANNER_MODEL")
            or loaded_op.get("ADORA_GEMINI_FAST_MODEL")
            or "gemini-3.5-flash-lite"
        ).strip()
        env_map["GEMINI_API_KEY"] = op_key
        env_map["ADORA_GEMINI_ENABLED"] = "true"
        env_map["ADORA_CONCIERGE_AI_ENABLED"] = "true"
        env_map["ADORA_GEMINI_PROFILE_MODE"] = "operational"
        env_map["ADORA_GEMINI_OPERATIONAL_ENABLED"] = loaded_op.get(
            "ADORA_GEMINI_OPERATIONAL_ENABLED", "true"
        )
        env_map["ADORA_GEMINI_FAST_MODEL"] = runtime_model
        env_map["ADORA_GEMINI_PLANNER_MODEL"] = runtime_model
        for k, default_v in (
            ("ADORA_GEMINI_DAILY_BUDGET_USD", "0.50"),
            ("ADORA_GEMINI_MONTHLY_BUDGET_USD", "5.00"),
            ("ADORA_GEMINI_MAX_REQUESTS_PER_DAY", "100"),
            ("ADORA_GEMINI_MAX_TOKENS_PER_REQUEST", "4096"),
            ("ADORA_GEMINI_CUSTOMER_RPM_LIMIT", "6"),
            ("ADORA_GEMINI_APP_RPM_LIMIT", "20"),
        ):
            env_map[k] = loaded_op.get(k, default_v)
        gemini_enabled_live = True
        gemini_runtime_model = runtime_model
    elif getattr(args, "enable_demo_gemini", False):
        approval_ref = getattr(args, "gemini_approval_file", None)
        ledger_ref = getattr(args, "gemini_ledger_file", None)
        if not approval_ref or not ledger_ref:
            raise ValueError(
                "--enable-demo-gemini requires external --gemini-approval-file and --gemini-ledger-file"
            )
        approval_path = Path(approval_ref).resolve(strict=True)
        ledger_path = Path(ledger_ref).resolve(strict=True)
        _ensure_external_dir(approval_path.parent)
        _ensure_external_dir(ledger_path.parent)

        gemini_key = ""
        if getattr(args, "gemini_env", None):
            loaded_g = _load_external_key_value_env(
                Path(args.gemini_env),
                {"GEMINI_API_KEY"},
                label="gemini.env",
            )
            gemini_key = loaded_g.get("GEMINI_API_KEY", "").strip()
        if not gemini_key:
            gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not gemini_key:
            # Read GEMINI_API_KEY from repo .env ONLY into child process env (never persisted)
            dot_env = ROOT / ".env"
            if dot_env.is_file():
                for raw_line in dot_env.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if line.startswith("GEMINI_API_KEY="):
                        gemini_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                        break
        if not gemini_key:
            raise ValueError(
                "--enable-demo-gemini requires GEMINI_API_KEY via --gemini-env, process env, or local .env"
            )

        approval_raw = approval_path.read_bytes()
        approval_doc = json.loads(approval_raw)
        approval_sha = hashlib.sha256(approval_raw).hexdigest()
        runtime_model = str(approval_doc.get("runtime_model") or "").strip()
        max_calls = int(approval_doc.get("max_provider_calls") or 0)
        if not runtime_model or max_calls < 1:
            raise ValueError("Invalid Gemini approval file: runtime_model and max_provider_calls required")

        env_map["GEMINI_API_KEY"] = gemini_key
        env_map["ADORA_GEMINI_ENABLED"] = "true"
        env_map["ADORA_CONCIERGE_AI_ENABLED"] = "true"
        env_map["ADORA_GEMINI_FAST_MODEL"] = runtime_model
        env_map["ADORA_GEMINI_PLANNER_MODEL"] = runtime_model
        env_map["ADORA_CONCIERGE_APPROVAL_FILE"] = str(approval_path)
        env_map["ADORA_CONCIERGE_APPROVAL_SHA256"] = approval_sha
        env_map["ADORA_CONCIERGE_LEDGER_FILE"] = str(ledger_path)
        env_map["ADORA_CONCIERGE_MAX_CALLS"] = str(max_calls)
        gemini_enabled_live = True
        gemini_runtime_model = runtime_model
    else:
        env_map["ADORA_GEMINI_ENABLED"] = "false"
        env_map["ADORA_CONCIERGE_AI_ENABLED"] = "false"
        for k in (
            "GEMINI_API_KEY",
            "ADORA_CONCIERGE_APPROVAL_FILE",
            "ADORA_CONCIERGE_APPROVAL_SHA256",
            "ADORA_CONCIERGE_LEDGER_FILE",
        ):
            env_map.pop(k, None)

    # Load external brevo.env at process launch time (never persisted into v2-runtime.json)
    brevo_env_ref = args.brevo_env or state.get("paths", {}).get("brevo_env_file")
    brevo_loaded: dict[str, str] = {}
    if brevo_env_ref:
        brevo_loaded = _load_external_brevo_env(Path(brevo_env_ref))
        env_map.update(brevo_loaded)

    # Load external r2.env at process launch time (never persisted into v2-runtime.json)
    r2_env_ref = getattr(args, "r2_env", None) or state.get("paths", {}).get(
        "r2_env_file"
    )
    r2_loaded: dict[str, str] = {}
    if r2_env_ref:
        r2_loaded = _load_external_r2_env(Path(r2_env_ref))

    requested_provider = getattr(args, "media_storage_provider", None)
    enable_r2 = bool(
        getattr(args, "enable_r2", False)
        or getattr(args, "enable_r2_live_test", False)
        or requested_provider == "r2"
    )
    if enable_r2:
        if (
            not r2_env_ref
            or not r2_loaded.get("R2_ACCESS_KEY_ID")
            or not r2_loaded.get("R2_SECRET_ACCESS_KEY")
        ):
            raise ValueError(
                "Enabling Cloudflare R2 requires an external --r2-env with S3 credentials"
            )
        env_map.update(r2_loaded)
        env_map["MEDIA_STORAGE_PROVIDER"] = "r2"
        env_map["R2_ENABLED"] = "true"
        env_map["R2_PUBLIC_ACCESS"] = "false"
        if getattr(args, "enable_r2_live_test", False):
            r2_campaign_id = (
                getattr(args, "r2_campaign_id", None)
                or f"adora-v2-1-02-r2-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
            ).strip()
            r2_ledger_ref = getattr(args, "r2_campaign_ledger", None)
            r2_ledger_path = (
                Path(r2_ledger_ref).resolve()
                if r2_ledger_ref
                else Path(r2_env_ref).resolve().parent / f"{r2_campaign_id}-ledger.json"
            )
            r2_auth_id = getattr(args, "r2_authorization_id", None)
            if r2_auth_id:
                from app.modules.media.campaign_ledger import R2LiveCampaignLedger

                # Bind/verify single campaign per authorization before starting runtime
                R2LiveCampaignLedger(
                    ledger_file=r2_ledger_path,
                    campaign_id=r2_campaign_id,
                    bucket=r2_loaded.get("R2_BUCKET_NAME", "adora-system"),
                    authorization_id=str(r2_auth_id).strip(),
                )
                env_map["R2_LIVE_AUTHORIZATION_ID"] = str(r2_auth_id).strip()
            else:
                env_map.pop("R2_LIVE_AUTHORIZATION_ID", None)
            env_map["R2_LIVE_TEST_ENABLED"] = "true"
            env_map["R2_LIVE_CAMPAIGN_ID"] = r2_campaign_id
            env_map["R2_LIVE_CAMPAIGN_LEDGER_FILE"] = str(r2_ledger_path)
            state.setdefault("paths", {})["r2_live_campaign_ledger_file"] = str(
                r2_ledger_path
            )
            _write_json(run_dir / "v2-runtime.json", state)
        else:
            env_map["R2_LIVE_TEST_ENABLED"] = "false"
            env_map.pop("R2_LIVE_CAMPAIGN_ID", None)
            env_map.pop("R2_LIVE_CAMPAIGN_LEDGER_FILE", None)
    else:
        # Safe offline default / provider rollback
        env_map["MEDIA_STORAGE_PROVIDER"] = "local"
        env_map["R2_ENABLED"] = "false"
        env_map["R2_PUBLIC_ACCESS"] = "false"
        env_map["R2_LIVE_TEST_ENABLED"] = "false"
        for k in (
            "R2_ACCESS_KEY_ID",
            "R2_SECRET_ACCESS_KEY",
            "R2_LIVE_CAMPAIGN_ID",
            "R2_LIVE_CAMPAIGN_LEDGER_FILE",
        ):
            env_map.pop(k, None)

    # Safe-by-default delivery guard: never activate live Brevo sending silently!
    live_campaign_meta: dict[str, Any] | None = None
    if args.enable_controlled_live_test:
        if not brevo_env_ref or not brevo_loaded.get("BREVO_API_KEY"):
            raise ValueError(
                "--enable-controlled-live-test requires an external --brevo-env with BREVO_API_KEY"
            )
        if not brevo_loaded.get("BREVO_TEST_RECIPIENT"):
            raise ValueError(
                "--enable-controlled-live-test requires BREVO_TEST_RECIPIENT in brevo.env"
            )
        req_max = int(
            args.live_max_messages
            or brevo_loaded.get("BREVO_LIVE_TEST_MAX_MESSAGES")
            or 5
        )
        if not 1 <= req_max <= 8:
            raise ValueError("--live-max-messages must be between 1 and 8")
        campaign_hours = int(args.live_campaign_hours or 24)
        if not 1 <= campaign_hours <= 24:
            raise ValueError("--live-campaign-hours must be between 1 and 24")
        campaign_id = (
            args.live_campaign_id
            or f"adora-live-{datetime.now(UTC).strftime('%Y%m%d')}"
        ).strip()
        ledger_file = (
            Path(args.live_campaign_ledger).resolve()
            if args.live_campaign_ledger
            else Path(brevo_env_ref).resolve().parent / f"{campaign_id}-ledger.json"
        )
        now_utc = datetime.now(UTC)
        exp_utc = now_utc + timedelta(hours=campaign_hours)

        from app.modules.email.campaign_ledger import (
            initialize_external_campaign_ledger,
        )
        from app.modules.email.crypto import hash_email

        recipient_hash = hash_email(brevo_loaded["BREVO_TEST_RECIPIENT"])
        ext_ledger = initialize_external_campaign_ledger(
            ledger_file,
            campaign_id=campaign_id,
            authorized_recipient_hash=recipient_hash,
            max_requests=req_max,
            authorized_at=now_utc,
            expires_at=exp_utc,
        )
        env_map["EMAIL_DELIVERY_MODE"] = "brevo"
        env_map["ADORA_EMAIL_DELIVERY_MODE"] = "brevo"
        env_map["BREVO_LIVE_TEST_ENABLED"] = "true"
        env_map["BREVO_LIVE_TEST_MAX_MESSAGES"] = str(ext_ledger["max_requests"])
        env_map["BREVO_LIVE_CAMPAIGN_ID"] = campaign_id
        env_map["BREVO_LIVE_CAMPAIGN_EXPIRES_AT"] = str(ext_ledger["expires_at"])
        env_map["BREVO_LIVE_CAMPAIGN_LEDGER_FILE"] = str(ledger_file)
        live_campaign_meta = {
            "campaign_id": campaign_id,
            "authorized_recipient_hash": recipient_hash,
            "max_requests": int(ext_ledger["max_requests"]),
            "authorized_at": str(ext_ledger["authorized_at"]),
            "expires_at": str(ext_ledger["expires_at"]),
            "ledger_file": str(ledger_file),
        }
    else:
        env_map["EMAIL_DELIVERY_MODE"] = "local_sink"
        env_map["ADORA_EMAIL_DELIVERY_MODE"] = "local_sink"
        env_map["BREVO_LIVE_TEST_ENABLED"] = "false"
        env_map.pop("BREVO_LIVE_CAMPAIGN_ID", None)
        env_map.pop("BREVO_LIVE_CAMPAIGN_EXPIRES_AT", None)
        env_map.pop("BREVO_LIVE_CAMPAIGN_LEDGER_FILE", None)

    # Let the dedicated background email_worker process drain PostgreSQL outbox asynchronously
    env_map["ADORA_EMAIL_INLINE_DISPATCH_IN_LOCAL_SINK"] = "false"

    # Ensure Docker containers are running (supports stop-containers + restart persistence)
    _run_cmd(["docker", "start", pg_container, redis_container], run_dir)
    for _ in range(30):
        ready = subprocess.run(
            [
                "docker",
                "exec",
                pg_container,
                "pg_isready",
                "-U",
                "adora",
                "-d",
                state["database"],
            ],
            check=False,
            capture_output=True,
            creationflags=HIDDEN,
        )
        if ready.returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("PostgreSQL container failed to become ready after start")

    proc_env = {**os.environ, **env_map}
    _run_cmd(
        [str(PYTHON), "-m", "alembic", "upgrade", "head"],
        run_dir,
        env=proc_env,
        cwd=API_DIR,
    )

    # Bind DB live quota ledger atomically to campaign metadata (never resetting existing counts!)
    if live_campaign_meta is not None:
        from sqlalchemy import create_engine
        from sqlalchemy import text as sa_text

        eng = create_engine(state["environment"]["DATABASE_URL"])
        try:
            with eng.begin() as conn:
                existing_row = conn.execute(
                    sa_text(
                        "SELECT campaign_id, closed_at, live_requests_used, max_requests "
                        "FROM adora.email_live_quota_ledger "
                        "WHERE scope_key = 'brevo_live_test_default'"
                    )
                ).first()
                if existing_row is None:
                    conn.execute(
                        sa_text(
                            """
                            INSERT INTO adora.email_live_quota_ledger (
                                scope_key, live_requests_used, max_requests, live_enabled_since,
                                campaign_id, authorized_recipient_hash, authorized_at, expires_at
                            )
                            VALUES (
                                'brevo_live_test_default', 0, :max_req, CAST(:auth_at AS timestamptz),
                                :cid, :rhash, CAST(:auth_at AS timestamptz), CAST(:exp_at AS timestamptz)
                            )
                            """
                        ),
                        {
                            "max_req": live_campaign_meta["max_requests"],
                            "auth_at": live_campaign_meta["authorized_at"],
                            "exp_at": live_campaign_meta["expires_at"],
                            "cid": live_campaign_meta["campaign_id"],
                            "rhash": live_campaign_meta["authorized_recipient_hash"],
                        },
                    )
                else:
                    if existing_row[1] is not None:
                        raise RuntimeError(
                            "Database live campaign ledger is permanently closed"
                        )
                    if (
                        existing_row[0]
                        and existing_row[0] != live_campaign_meta["campaign_id"]
                    ):
                        raise RuntimeError(
                            f"Database live quota ledger already bound to campaign '{existing_row[0]}'"
                        )
        finally:
            eng.dispose()
        state.setdefault("paths", {})["live_campaign_ledger_file"] = live_campaign_meta[
            "ledger_file"
        ]
        _write_json(run_dir / "v2-runtime.json", state)

    logs_dir = Path(state["paths"]["logs_dir"])
    logs_dir.mkdir(parents=True, exist_ok=True)

    proc_file = run_dir / "processes.json"
    existing = (
        json.loads(proc_file.read_text(encoding="utf-8")) if proc_file.is_file() else {}
    )

    api_pid = existing.get("api_pid")
    if not (_pid_alive(api_pid) and _port_listening(api_port)):
        if _port_listening(api_port):
            raise RuntimeError(
                f"Port 127.0.0.1:{api_port} is occupied by another process"
            )
        api_out = (logs_dir / "api.stdout.log").open("ab")
        api_err = (logs_dir / "api.stderr.log").open("ab")
        api_proc = _spawn_detached(
            [
                str(PYTHON),
                str(API_DIR / "scripts" / "run_server.py"),
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
            ],
            cwd=API_DIR,
            env=proc_env,
            stdout_file=api_out,
            stderr_file=api_err,
        )
        api_pid = api_proc.pid

    if not _wait_http(f"http://127.0.0.1:{api_port}/api/v1/health", timeout_seconds=35):
        raise RuntimeError(
            f"FastAPI did not become healthy on 127.0.0.1:{api_port}; inspect {logs_dir / 'api.stderr.log'}"
        )

    web_pid = existing.get("web_pid")
    if not (_pid_alive(web_pid) and _port_listening(web_port)):
        if _port_listening(web_port):
            raise RuntimeError(
                f"Port 127.0.0.1:{web_port} is occupied by another process"
            )
        next_bin = WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"
        if not next_bin.is_file():
            raise RuntimeError(f"Next.js binary not found at {next_bin}")
        web_out = (logs_dir / "web.stdout.log").open("ab")
        web_err = (logs_dir / "web.stderr.log").open("ab")
        # Principle of least privilege: never pass backend DB/provider secrets to Next.js child process
        web_secret_denylist = {
            "GEMINI_API_KEY",
            "BREVO_API_KEY",
            "R2_ACCESS_KEY_ID",
            "R2_SECRET_ACCESS_KEY",
            "JWT_SIGNING_KEY",
            "DATABASE_URL",
            "REDIS_URL",
            "EMAIL_OTP_HMAC_KEY",
            "EMAIL_OUTBOX_ENCRYPTION_KEY",
        }
        web_env = {
            k: v for k, v in proc_env.items() if k not in web_secret_denylist
        }
        web_env["NODE_ENV"] = "production"
        web_env["ADORA_BACKEND_BASE_URL"] = f"http://127.0.0.1:{api_port}"
        web_env["ADORA_DEMO_API_BASE_URL"] = f"http://127.0.0.1:{api_port}"
        web_proc = _spawn_detached(
            ["node", str(next_bin), "start", "-H", "127.0.0.1", "-p", str(web_port)],
            cwd=WEB_DIR,
            env=web_env,
            stdout_file=web_out,
            stderr_file=web_err,
        )
        web_pid = web_proc.pid

    if not _wait_http(f"http://127.0.0.1:{web_port}/login", timeout_seconds=35):
        raise RuntimeError(
            f"Next.js did not become ready on 127.0.0.1:{web_port}; inspect {logs_dir / 'web.stderr.log'}"
        )

    worker_pid = existing.get("email_worker_pid")
    if not _pid_alive(worker_pid):
        worker_out = (logs_dir / "email-worker.stdout.log").open("ab")
        worker_err = (logs_dir / "email-worker.stderr.log").open("ab")
        worker_proc = _spawn_detached(
            [
                str(PYTHON),
                "-m",
                "app.modules.email.worker",
                "--poll-interval",
                "0.5",
                "--batch-size",
                "20",
            ],
            cwd=API_DIR,
            env=proc_env,
            stdout_file=worker_out,
            stderr_file=worker_err,
        )
        worker_pid = worker_proc.pid
        time.sleep(0.6)
        if not _pid_alive(worker_pid):
            raise RuntimeError(
                f"Email outbox worker exited immediately; inspect {logs_dir / 'email-worker.stderr.log'}"
            )

    actual_api_pid = _listener_pid(api_port) or api_pid
    actual_web_pid = _listener_pid(web_port) or web_pid
    _write_json(
        proc_file,
        {
            "started_at_utc": datetime.now(UTC).isoformat(),
            "api_pid": actual_api_pid,
            "api_launcher_pid": api_pid,
            "web_pid": actual_web_pid,
            "web_launcher_pid": web_pid,
            "email_worker_pid": worker_pid,
            "email_delivery_mode": env_map["EMAIL_DELIVERY_MODE"],
            "brevo_live_test_enabled": env_map["BREVO_LIVE_TEST_ENABLED"] == "true",
            "media_storage_provider": env_map.get("MEDIA_STORAGE_PROVIDER", "local"),
            "r2_enabled": env_map.get("R2_ENABLED") == "true",
            "r2_live_test_enabled": env_map.get("R2_LIVE_TEST_ENABLED") == "true",
            "r2_live_campaign_id": env_map.get("R2_LIVE_CAMPAIGN_ID"),
            "origin_auth_required": origin_auth_required,
            "disable_api_docs": env_map.get("ADORA_DISABLE_API_DOCS") == "true",
            "public_web_origin": env_map.get("ADORA_PUBLIC_WEB_ORIGIN"),
            "gemini_enabled": gemini_enabled_live,
            "gemini_runtime_model": gemini_runtime_model,
            "api_url": f"http://127.0.0.1:{api_port}",
            "web_url": f"http://127.0.0.1:{web_port}",
        },
    )

    print(
        json.dumps(
            {
                "status": "RUNNING",
                "api_url": f"http://127.0.0.1:{api_port}",
                "web_url": f"http://127.0.0.1:{web_port}",
                "api_pid": actual_api_pid,
                "web_pid": actual_web_pid,
                "email_worker_pid": worker_pid,
                "email_delivery_mode": env_map["EMAIL_DELIVERY_MODE"],
                "brevo_live_test_enabled": env_map["BREVO_LIVE_TEST_ENABLED"] == "true",
                "media_storage_provider": env_map.get(
                    "MEDIA_STORAGE_PROVIDER", "local"
                ),
                "r2_enabled": env_map.get("R2_ENABLED") == "true",
                "r2_live_test_enabled": env_map.get("R2_LIVE_TEST_ENABLED") == "true",
                "r2_live_campaign_id": env_map.get("R2_LIVE_CAMPAIGN_ID"),
                "origin_auth_required": origin_auth_required,
                "disable_api_docs": env_map.get("ADORA_DISABLE_API_DOCS") == "true",
                "public_web_origin": env_map.get("ADORA_PUBLIC_WEB_ORIGIN"),
                "email_sink_dir": state["paths"]["email_sink_dir"],
                "gemini_enabled": gemini_enabled_live,
                "gemini_runtime_model": gemini_runtime_model,
            },
            indent=2,
        )
    )


def cmd_check(args: argparse.Namespace) -> None:
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    api_port = int(state["ports"]["api"])
    web_port = int(state["ports"]["web"])
    pg_container = state["containers"]["postgres"]
    redis_container = state["containers"]["redis"]
    attestation = state["environment"]["ADORA_CUSTOMER_LOCAL_ATTESTATION"]

    pg_ok = (
        subprocess.run(
            [
                "docker",
                "exec",
                pg_container,
                "pg_isready",
                "-U",
                "adora",
                "-d",
                state["database"],
            ],
            check=False,
            capture_output=True,
            creationflags=HIDDEN,
        ).returncode
        == 0
    )
    redis_proc = subprocess.run(
        ["docker", "exec", redis_container, "redis-cli", "PING"],
        check=False,
        capture_output=True,
        text=True,
        creationflags=HIDDEN,
    )
    redis_ok = redis_proc.returncode == 0 and "PONG" in redis_proc.stdout

    proc_env = {**os.environ, **state["environment"]}
    rev_out = _run_cmd(
        [str(PYTHON), "-m", "alembic", "current"], run_dir, env=proc_env, cwd=API_DIR
    ).strip()
    revision_ok = EXPECTED_REVISION in rev_out

    proc_file = run_dir / "processes.json"
    procs = (
        json.loads(proc_file.read_text(encoding="utf-8")) if proc_file.is_file() else {}
    )
    origin_auth_active = bool(procs.get("origin_auth_required", False))
    gemini_expected_live = bool(procs.get("gemini_enabled", False))
    origin_headers: dict[str, str] = {}
    if origin_auth_active:
        token_val = ""
        if getattr(args, "origin_auth_env", None):
            token_val = _load_external_key_value_env(
                Path(args.origin_auth_env),
                {"ADORA_ORIGIN_AUTH_SECRET"},
                label="origin-auth.env",
            ).get("ADORA_ORIGIN_AUTH_SECRET", "")
        elif getattr(args, "origin_auth_secret_env", None):
            token_val = os.environ.get(str(args.origin_auth_secret_env), "").strip()
        if token_val:
            origin_headers["X-Adora-Origin-Token"] = token_val

    health_code, _ = _http_get(f"http://127.0.0.1:{api_port}/api/v1/health")
    origin_unauth_rejected = True
    docs_hidden = True
    if origin_auth_active:
        unauth_status_code, _ = _http_get(
            f"http://127.0.0.1:{api_port}/api/v1/concierge/status"
        )
        origin_unauth_rejected = unauth_status_code == 403
        docs_code, _ = _http_get(
            f"http://127.0.0.1:{api_port}/docs", headers=origin_headers
        )
        docs_hidden = docs_code == 404

    runtime_code, runtime_body = _http_get(
        f"http://127.0.0.1:{api_port}/api/v1/demo-planning/runtime",
        headers={**origin_headers, "X-Adora-Local-Attestation": attestation},
    )
    runtime_ok = (
        runtime_code == 200
        and '"local_disposable":true' in runtime_body.replace(" ", "")
    )

    status_code, status_body = _http_get(
        f"http://127.0.0.1:{api_port}/api/v1/concierge/status",
        headers=origin_headers,
    )
    status_json: dict[str, Any] = {}
    if status_code == 200:
        try:
            status_json = json.loads(status_body)
        except ValueError:
            status_json = {}
    gemini_disabled = (
        status_code == 200 and status_json.get("live_ai_authorized") is False
    )
    gemini_state_ok = (
        (status_code == 200 and status_json.get("live_ai_authorized") is True)
        if gemini_expected_live
        else gemini_disabled
    )

    web_home_code, _ = _http_get(f"http://127.0.0.1:{web_port}/")
    web_login_code, _ = _http_get(f"http://127.0.0.1:{web_port}/login")
    web_verify_code, _ = _http_get(f"http://127.0.0.1:{web_port}/verify-email")
    web_account_code, _ = _http_get(f"http://127.0.0.1:{web_port}/account")
    web_admin_login_code, _ = _http_get(f"http://127.0.0.1:{web_port}/admin/login")
    admin_unauth_code, _ = _http_get(
        f"http://127.0.0.1:{api_port}/api/v1/admin/overview", headers=origin_headers
    )
    admin_email_unauth_code, _ = _http_get(
        f"http://127.0.0.1:{api_port}/api/v1/admin/email/overview",
        headers=origin_headers,
    )

    email_worker_alive = _pid_alive(procs.get("email_worker_pid"))
    email_queue = (
        _query_email_queue_summary(state["environment"]["DATABASE_URL"])
        if pg_ok
        else {}
    )

    sink_dir = Path(state["paths"]["email_sink_dir"])
    sink_count = len(list(sink_dir.glob("*.json"))) if sink_dir.is_dir() else 0

    all_ok = all(
        [
            pg_ok,
            redis_ok,
            revision_ok,
            health_code == 200,
            origin_unauth_rejected,
            docs_hidden,
            runtime_ok,
            gemini_state_ok,
            email_worker_alive,
            web_home_code == 200,
            web_login_code == 200,
            web_verify_code == 200,
            web_account_code == 200,
            web_admin_login_code == 200,
            admin_unauth_code == 401,
            admin_email_unauth_code == 401,
        ]
    )
    summary = {
        "ok": all_ok,
        "postgres_ready": pg_ok,
        "redis_ready": redis_ok,
        "alembic_current": rev_out,
        "alembic_matches_expected": revision_ok,
        "api_health_status": health_code,
        "origin_auth_active": origin_auth_active,
        "origin_unauth_rejected_403": origin_unauth_rejected,
        "api_docs_hidden_404": docs_hidden,
        "local_runtime_attested": runtime_ok,
        "gemini_expected_live": gemini_expected_live,
        "gemini_live_ai_authorized": status_json.get("live_ai_authorized"),
        "gemini_runtime_model": status_json.get("runtime_model"),
        "gemini_calls_used": status_json.get("calls_used"),
        "gemini_calls_remaining": status_json.get("calls_remaining"),
        "gemini_max_cost_usd": status_json.get("max_cost_usd"),
        "gemini_disabled_verified": gemini_disabled,
        "email_worker_alive": email_worker_alive,
        "email_delivery_mode": procs.get("email_delivery_mode", "local_sink"),
        "brevo_live_test_enabled": bool(procs.get("brevo_live_test_enabled", False)),
        "email_queue": email_queue,
        "web_home_status": web_home_code,
        "web_login_status": web_login_code,
        "web_verify_email_status": web_verify_code,
        "web_account_status": web_account_code,
        "web_admin_login_status": web_admin_login_code,
        "admin_unauth_fail_closed_status": admin_unauth_code,
        "admin_email_unauth_fail_closed_status": admin_email_unauth_code,
        "email_sink_envelopes": sink_count,
    }
    print(json.dumps(summary, indent=2))
    if not all_ok:
        raise SystemExit(1)


def cmd_stop(args: argparse.Namespace) -> None:
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    api_port = int(state["ports"]["api"])
    web_port = int(state["ports"]["web"])
    proc_file = run_dir / "processes.json"
    pids: set[int] = set()
    if proc_file.is_file():
        data = json.loads(proc_file.read_text(encoding="utf-8"))
        for key in (
            "api_pid",
            "api_launcher_pid",
            "web_pid",
            "web_launcher_pid",
            "email_worker_pid",
        ):
            val = data.get(key)
            if isinstance(val, int) and val > 0:
                pids.add(val)
    for port in (api_port, web_port):
        lp = _listener_pid(port)
        if lp:
            pids.add(lp)

    for pid in pids:
        _kill_pid_tree(pid)

    for _ in range(20):
        if not _port_listening(api_port) and not _port_listening(web_port):
            break
        time.sleep(0.25)

    if args.stop_containers:
        _run_cmd(
            [
                "docker",
                "stop",
                state["containers"]["postgres"],
                state["containers"]["redis"],
            ],
            run_dir,
        )

    if proc_file.is_file():
        proc_file.unlink()

    print(
        json.dumps(
            {
                "status": "STOPPED",
                "api_port_released": not _port_listening(api_port),
                "web_port_released": not _port_listening(web_port),
                "containers_stopped": bool(args.stop_containers),
                "data_preserved": True,
            },
            indent=2,
        )
    )


def cmd_status(args: argparse.Namespace) -> None:
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    api_port = int(state["ports"]["api"])
    web_port = int(state["ports"]["web"])
    proc_file = run_dir / "processes.json"
    procs = (
        json.loads(proc_file.read_text(encoding="utf-8")) if proc_file.is_file() else {}
    )
    sink_dir = Path(state["paths"]["email_sink_dir"])
    queue_info: dict[str, Any] = {}
    try:
        queue_info = _query_email_queue_summary(state["environment"]["DATABASE_URL"])
    except (OSError, RuntimeError, ValueError):
        queue_info = {}
    print(
        json.dumps(
            {
                "run_dir": str(run_dir),
                "database": state["database"],
                "ports": state["ports"],
                "api_listening": _port_listening(api_port),
                "web_listening": _port_listening(web_port),
                "email_worker_alive": _pid_alive(procs.get("email_worker_pid")),
                "api_pid": procs.get("api_pid"),
                "web_pid": procs.get("web_pid"),
                "email_worker_pid": procs.get("email_worker_pid"),
                "email_delivery_mode": procs.get("email_delivery_mode", "local_sink"),
                "brevo_live_test_enabled": bool(
                    procs.get("brevo_live_test_enabled", False)
                ),
                "email_queue": queue_info,
                "email_sink_dir": str(sink_dir),
                "email_sink_envelopes": len(list(sink_dir.glob("*.json")))
                if sink_dir.is_dir()
                else 0,
            },
            indent=2,
        )
    )


def cmd_bootstrap_admin(args: argparse.Namespace) -> None:
    """Securely bootstrap a local staff account reading password ONLY from env or stdin."""
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    if args.password_env:
        raw_pw = os.environ.get(args.password_env, "")
        if not raw_pw:
            raise ValueError(
                f"Environment variable '{args.password_env}' is unset or empty"
            )
    else:
        raw_pw = sys.stdin.read().strip()
    if len(raw_pw) < 12:
        raise ValueError("Staff bootstrap password must be at least 12 characters")

    valid_roles = {
        "super_admin",
        "operations_manager",
        "content_editor",
        "customer_support",
    }
    if args.role not in valid_roles:
        raise ValueError(
            f"Invalid role '{args.role}'; choose one of {sorted(valid_roles)}"
        )

    email = args.email.strip().lower()
    display_name = args.display_name.strip()
    if not email or "@" not in email or len(display_name) < 2:
        raise ValueError("Valid email and display_name (>= 2 chars) required")

    from app.modules.identity.security import hash_password
    from sqlalchemy import create_engine
    from sqlalchemy import text as sa_text

    pw_hash = hash_password(raw_pw)
    engine = create_engine(state["environment"]["DATABASE_URL"])
    with engine.begin() as conn:
        row = conn.execute(
            sa_text("SELECT id FROM adora.users WHERE lower(email) = :email"),
            {"email": email},
        ).first()
        if row is None:
            user_id = conn.execute(
                sa_text(
                    """
                    INSERT INTO adora.users (email, password_hash, display_name, status, email_verified_at)
                    VALUES (:email, :pw_hash, :display_name, 'active', now())
                    RETURNING id
                    """
                ),
                {"email": email, "pw_hash": pw_hash, "display_name": display_name},
            ).scalar_one()
        else:
            user_id = row[0]
            conn.execute(
                sa_text(
                    """
                    UPDATE adora.users
                    SET password_hash = :pw_hash,
                        display_name = :display_name,
                        status = 'active',
                        email_verified_at = COALESCE(email_verified_at, now()),
                        updated_at = now()
                    WHERE id = :uid
                    """
                ),
                {"pw_hash": pw_hash, "display_name": display_name, "uid": user_id},
            )
        conn.execute(
            sa_text(
                """
                INSERT INTO adora.user_roles (user_id, role)
                VALUES (:uid, 'admin')
                ON CONFLICT (user_id, role) DO NOTHING
                """
            ),
            {"uid": user_id},
        )
        conn.execute(
            sa_text(
                """
                INSERT INTO adora.staff_role_assignments (user_id, role_code, reason)
                SELECT :uid, :role_code, 'secure_cli_bootstrap'
                WHERE NOT EXISTS (
                    SELECT 1 FROM adora.staff_role_assignments
                    WHERE user_id = :uid AND role_code = :role_code AND revoked_at IS NULL
                )
                """
            ),
            {"uid": user_id, "role_code": args.role},
        )
        conn.execute(
            sa_text(
                """
                INSERT INTO adora.audit_logs (actor_user_id, action, entity_type, entity_id, metadata)
                VALUES (
                    :uid,
                    'admin.staff.bootstrapped',
                    'staff_account',
                    :uid,
                    jsonb_build_object('role', CAST(:role_code AS text), 'via', 'v2_local_runtime_cli')
                )
                """
            ),
            {"uid": user_id, "role_code": args.role},
        )
    engine.dispose()
    print(
        json.dumps(
            {
                "status": "BOOTSTRAPPED",
                "staff_id": str(user_id),
                "email": email,
                "display_name": display_name,
                "role": args.role,
            },
            indent=2,
        )
    )


def cmd_close_live_campaign(args: argparse.Namespace) -> None:
    """Permanently close the controlled live campaign without resetting usage history."""
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    now_utc = datetime.now(UTC)

    from sqlalchemy import create_engine
    from sqlalchemy import text as sa_text

    eng = create_engine(state["environment"]["DATABASE_URL"])
    db_summary: dict[str, Any] = {}
    cancelled_leftovers = 0
    try:
        with eng.begin() as conn:
            res = conn.execute(
                sa_text(
                    """
                    UPDATE adora.email_outbox_messages
                    SET status = 'cancelled',
                        encrypted_payload = NULL,
                        last_error_code = 'campaign_closed_cleanup',
                        last_error_redacted = 'Cancelled leftover pending message when closing live campaign',
                        updated_at = now()
                    WHERE status IN ('pending', 'retry_scheduled')
                    """
                )
            )
            cancelled_leftovers = int(res.rowcount or 0)
            row = conn.execute(
                sa_text(
                    """
                    UPDATE adora.email_live_quota_ledger
                    SET closed_at = COALESCE(closed_at, now()),
                        updated_at = now()
                    WHERE scope_key = 'brevo_live_test_default'
                    RETURNING campaign_id, live_requests_used, max_requests, closed_at
                    """
                )
            ).first()
            if row is not None:
                db_summary = {
                    "campaign_id": row[0],
                    "live_requests_used": int(row[1]),
                    "max_requests": int(row[2]),
                    "closed_at": row[3].isoformat() if row[3] else None,
                }
    finally:
        eng.dispose()

    ext_summary: dict[str, Any] | None = None
    ledger_ref = args.live_campaign_ledger or state.get("paths", {}).get(
        "live_campaign_ledger_file"
    )
    if ledger_ref and Path(ledger_ref).is_file():
        from app.modules.email.campaign_ledger import close_external_campaign_ledger

        closed = close_external_campaign_ledger(
            Path(ledger_ref), reason=args.reason, now=now_utc
        )
        ext_summary = {
            "ledger_file": str(Path(ledger_ref).resolve()),
            "campaign_id": closed.get("campaign_id"),
            "requests_used": closed.get("requests_used"),
            "max_requests": closed.get("max_requests"),
            "closed_at": closed.get("closed_at"),
        }

    print(
        json.dumps(
            {
                "status": "CAMPAIGN_CLOSED",
                "cancelled_leftover_outbox_messages": cancelled_leftovers,
                "database_ledger": db_summary,
                "external_ledger": ext_summary,
            },
            indent=2,
        )
    )


def cmd_check_r2(args: argparse.Namespace) -> None:
    """Minimal read-only Cloudflare R2 connectivity check (ListObjectsV2 MaxKeys=1; zero secret logs)."""
    import asyncio

    r2_loaded = _load_external_r2_env(Path(args.r2_env))
    from app.core.config import Settings
    from app.modules.media.storage import CloudflareR2MediaStorage

    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        media_storage_provider="r2",
        r2_enabled=True,
        r2_account_id=r2_loaded.get("R2_ACCOUNT_ID", ""),
        r2_access_key_id=r2_loaded.get("R2_ACCESS_KEY_ID"),
        r2_secret_access_key=r2_loaded.get("R2_SECRET_ACCESS_KEY"),
        r2_bucket_name=r2_loaded.get("R2_BUCKET_NAME", "adora-system"),
        r2_endpoint_url=r2_loaded.get("R2_ENDPOINT_URL", ""),
        r2_region=r2_loaded.get("R2_REGION", "auto"),
        r2_public_access=False,
    )
    storage = CloudflareR2MediaStorage(settings=cfg)
    result = asyncio.run(storage.check_connectivity())
    print(
        json.dumps(
            {
                "ok": result.ok,
                "provider": result.provider,
                "bucket": result.bucket,
                "region": result.region,
                "status_code": result.status_code,
                "http_status": result.http_status,
                "detail": result.detail,
            },
            indent=2,
        )
    )
    if not result.ok:
        sys.exit(1)


def cmd_close_r2_campaign(args: argparse.Namespace) -> None:
    """Clean up ONLY exact manifest keys created in a controlled live R2 campaign and close ledger."""
    import asyncio

    from app.core.config import Settings
    from app.modules.media.campaign_ledger import R2LiveCampaignLedger
    from app.modules.media.storage import (
        CloudflareR2MediaStorage,
        MediaStorageNotFoundError,
    )

    ledger_path = Path(args.r2_campaign_ledger).resolve()
    raw = json.loads(ledger_path.read_text(encoding="utf-8"))
    campaign_id = str(raw["campaign_id"])
    bucket = str(raw["bucket"])
    ledger = R2LiveCampaignLedger(
        ledger_file=ledger_path,
        campaign_id=campaign_id,
        bucket=bucket,
    )

    cleanup_report: list[dict[str, Any]] = []
    if args.cleanup_manifest:
        if not args.r2_env:
            raise ValueError("--cleanup-manifest requires --r2-env")
        r2_loaded = _load_external_r2_env(Path(args.r2_env))
        cfg = Settings(
            _env_file=None,  # type: ignore[call-arg]
            media_storage_provider="r2",
            r2_enabled=True,
            r2_account_id=r2_loaded.get("R2_ACCOUNT_ID", ""),
            r2_access_key_id=r2_loaded.get("R2_ACCESS_KEY_ID"),
            r2_secret_access_key=r2_loaded.get("R2_SECRET_ACCESS_KEY"),
            r2_bucket_name=bucket,
            r2_endpoint_url=r2_loaded.get("R2_ENDPOINT_URL", ""),
            r2_region=r2_loaded.get("R2_REGION", "auto"),
            r2_public_access=False,
            r2_live_test_enabled=True,
            r2_live_campaign_id=campaign_id,
            r2_live_campaign_ledger_file=ledger_path,
        )
        storage = CloudflareR2MediaStorage(settings=cfg, campaign_ledger=ledger)

        async def _cleanup() -> None:
            # Reconcile ALL unresolved keys (both confirmed manifest keys AND ambiguous writes)
            for key in ledger.list_unresolved_keys():
                deleted = False
                verified_absent = False
                try:
                    await storage.head_object(key=key)
                    exists = True
                except MediaStorageNotFoundError:
                    exists = False
                    verified_absent = True
                if exists:
                    deleted = await storage.delete_object(key=key)
                    try:
                        await storage.head_object(key=key)
                    except MediaStorageNotFoundError:
                        verified_absent = True
                    ledger.record_deleted_object(key=key, verified_absent=verified_absent)
                cleanup_report.append(
                    {
                        "key": key,
                        "existed_before_cleanup": exists,
                        "deleted": deleted,
                        "verified_absent_404": verified_absent,
                    }
                )

        asyncio.run(_cleanup())

    closed = ledger.close(reason=args.reason)
    summary = closed.get("cleanup_summary") or ledger.cleanup_summary()
    print(
        json.dumps(
            {
                "status": "R2_CAMPAIGN_CLOSED",
                "campaign_id": campaign_id,
                "bucket": bucket,
                "source_images_used": closed.get("source_images_used"),
                "source_images_reserved": closed.get(
                    "source_images_reserved", closed.get("source_images_used")
                ),
                "objects_reserved_count": closed.get(
                    "objects_reserved_count", closed.get("objects_created_count")
                ),
                "objects_confirmed_created_count": summary["confirmed_created_count"],
                "objects_ambiguous_count": summary["ambiguous_count"],
                "objects_failed_before_send_count": summary[
                    "failed_before_transmission_count"
                ],
                "bytes_reserved": closed.get(
                    "bytes_reserved", closed.get("bytes_uploaded")
                ),
                "bytes_confirmed_uploaded": closed.get("bytes_confirmed_uploaded"),
                "api_attempts_used": closed.get("api_attempts_used"),
                "cleaned_objects_count": len(cleanup_report),
                "unresolved_count": summary["unresolved_count"],
                "unresolved_keys": summary["unresolved_keys"],
                "all_cleaned_verified_absent": summary["all_cleaned_verified_absent"],
                "cleanup_verdict": summary["cleanup_verdict"],
                "cleanup_report": cleanup_report,
                "closed_at": closed.get("closed_at"),
            },
            indent=2,
        )
    )


def cmd_migrate(args: argparse.Namespace) -> None:
    """Run Alembic migrations + schema, dataset, commerce catalog, and PDF checks on an existing runtime."""
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    pg_container = state["containers"]["postgres"]
    redis_container = state["containers"]["redis"]

    _run_cmd(["docker", "start", pg_container, redis_container], run_dir)
    for _ in range(30):
        ready = subprocess.run(
            [
                "docker",
                "exec",
                pg_container,
                "pg_isready",
                "-U",
                "adora",
                "-d",
                state["database"],
            ],
            check=False,
            capture_output=True,
            creationflags=HIDDEN,
        )
        if ready.returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("PostgreSQL container did not become ready for migration")

    proc_env = {**os.environ, **state["environment"]}
    _run_cmd([str(PYTHON), "-m", "alembic", "upgrade", "head"], run_dir, env=proc_env, cwd=API_DIR)
    rev_out = _run_cmd(
        [str(PYTHON), "-m", "alembic", "current"], run_dir, env=proc_env, cwd=API_DIR
    ).strip()
    _run_cmd([str(PYTHON), "-m", "alembic", "check"], run_dir, env=proc_env, cwd=API_DIR)
    audit_out = _run_cmd(
        [str(PYTHON), "scripts/audit_schema.py"], run_dir, env=proc_env, cwd=API_DIR
    ).strip()

    # Verify dataset manifest, commerce catalog ADORA-PLANNING-DEMO (100000 VND), and PDF renderer
    catalog_path = Path(state["environment"]["ADORA_DEMO_SERVICE_CATALOG_FILE"])
    catalog_doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    if isinstance(catalog_doc, dict) and catalog_doc.get("sku") == "ADORA-PLANNING-DEMO":
        commerce_code: str | None = str(catalog_doc["sku"])
        fee_vnd: int | None = int(catalog_doc["amount_vnd"])
    else:
        svc_items = catalog_doc.get("services") or catalog_doc.get("items") or []
        demo_svc = next(
            (s for s in svc_items if (s.get("sku") or s.get("code")) == "ADORA-PLANNING-DEMO"),
            None,
        )
        commerce_code = str(demo_svc.get("sku") or demo_svc.get("code")) if demo_svc else None
        raw_fee = demo_svc.get("amount_vnd") or demo_svc.get("unit_price_vnd") if demo_svc else None
        fee_vnd = int(raw_fee) if raw_fee is not None else None
    pdf_exe = Path(state["environment"]["ADORA_DEMO_PDF_EXECUTABLE"])
    workspace_dir = Path(state["environment"]["ADORA_DEMO_KNOWLEDGE_WORKSPACE"])
    manifest_file = workspace_dir / "coverage-20261126-final-v2" / "manifests" / "batch.json"
    manifest_sha = hashlib.sha256(manifest_file.read_bytes()).hexdigest() if manifest_file.is_file() else ""

    print(
        json.dumps(
            {
                "status": "MIGRATED_AND_VERIFIED",
                "run_dir": str(run_dir),
                "database": state["database"],
                "alembic_current": rev_out,
                "alembic_matches_head": EXPECTED_REVISION in rev_out,
                "schema_audit": audit_out,
                "dataset_manifest_sha256": manifest_sha,
                "dataset_manifest_ok": (
                    manifest_sha
                    == "fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159"
                ),
                "commerce_code": commerce_code,
                "commerce_fee_vnd": fee_vnd,
                "commerce_canonical_ok": commerce_code == "ADORA-PLANNING-DEMO" and fee_vnd == 100000,
                "pdf_renderer_ready": pdf_exe.is_file(),
            },
            indent=2,
        )
    )


def cmd_init_gemini_demo_auth(args: argparse.Namespace) -> None:
    """Create a fresh, time-bounded Gemini instructor-demo authorization & ledger outside Git."""
    run_dir = _ensure_external_dir(Path(args.run))
    auth_dir = run_dir / "gemini-demo-auth"
    auth_dir.mkdir(parents=True, exist_ok=True)
    ts_tag = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    approval_path = (
        Path(args.approval_file).resolve()
        if args.approval_file
        else auth_dir / f"gemini-demo-approval-{ts_tag}.json"
    )
    ledger_path = (
        Path(args.ledger_file).resolve()
        if args.ledger_file
        else auth_dir / f"gemini-demo-ledger-{ts_tag}.json"
    )
    _ensure_external_dir(approval_path.parent)
    _ensure_external_dir(ledger_path.parent)

    max_calls = int(args.max_calls)
    max_hours = int(args.max_hours)
    max_cost_usd = float(args.max_cost_usd)
    if not (1 <= max_calls <= 40):
        raise ValueError("--max-calls must be between 1 and 40")
    if not (1 <= max_hours <= 6):
        raise ValueError("--max-hours must be between 1 and 6 for instructor demo safety")
    if not (0.05 <= max_cost_usd <= 2.0):
        raise ValueError("--max-cost-usd must be between 0.05 and 2.00")

    now = datetime.now(UTC)
    expires = now + timedelta(hours=max_hours)
    model = str(args.model).strip()
    if model not in {"gemini-3.5-flash-lite", "gemini-3.8-flash"}:
        raise ValueError(f"Unsupported model '{model}'; use gemini-3.5-flash-lite or gemini-3.8-flash")

    permitted_fields = [
        "sanitized_user_message",
        "bounded_sanitized_history",
        "preferences.origin",
        "preferences.destination_cluster",
        "preferences.days",
        "preferences.interests",
        "preferences.budget",
        "preferences.pace",
        "preferences.travelers",
        "preferences.avoid_flight",
        "preferences.preferred_transport_mode",
        "preferences.mobility",
        "preferences.crowd_preference",
        "preferences.excluded_count",
        "tool_opaque_signals",
        "active_workspace_summary",
        "date_resolution",
    ]
    approval_doc = {
        "phase": "ADORA-INSTRUCTOR-DEMO-20261206",
        "contract": "adora-concierge-v1",
        "runtime_model": model,
        "external_gemini_transmission_permitted": True,
        "approved_by": "Product Owner (explicit emergency instructor demonstration authorization)",
        "approved_at_iso": now.isoformat(),
        "expires_at_iso": expires.isoformat(),
        "expires_unix": int(expires.timestamp()),
        "max_provider_calls": max_calls,
        "max_input_tokens": 4000,
        "max_output_tokens": 1024,
        "max_cumulative_input_tokens": min(80000, 4000 * max_calls),
        "max_cumulative_output_tokens": min(16000, 1536 * max_calls),
        "max_cost_usd": max_cost_usd,
        "synthetic_test_profiles_only": True,
        "no_real_customer_pii": True,
        "no_raw_third_party_datasets": True,
        "auto_renewal_permitted": False,
        "permitted_payload_fields": permitted_fields,
    }
    approval_bytes = (json.dumps(approval_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    approval_path.write_bytes(approval_bytes)
    approval_sha = hashlib.sha256(approval_bytes).hexdigest()

    ledger_doc = {
        "contract": "adora-concierge-v1",
        "model": model,
        "maximum_calls": max_calls,
        "approval_sha256": approval_sha,
        "created_iso": now.isoformat(),
        "expires_unix": int(expires.timestamp()),
        "cumulative_input_tokens": 0,
        "cumulative_output_tokens": 0,
        "estimated_cost_usd": 0.0,
        "calls": [],
    }
    ledger_path.write_text(json.dumps(ledger_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "GEMINI_DEMO_AUTH_INITIALIZED",
                "runtime_model": model,
                "max_provider_calls": max_calls,
                "max_hours": max_hours,
                "max_cost_usd": max_cost_usd,
                "expires_at_iso": expires.isoformat(),
                "approval_file": str(approval_path),
                "approval_sha256": approval_sha,
                "ledger_file": str(ledger_path),
            },
            indent=2,
        )
    )


def cmd_bootstrap_customer(args: argparse.Namespace) -> None:
    """Securely bootstrap a verified synthetic traveler account reading password from env or stdin."""
    run_dir = _ensure_external_dir(Path(args.run))
    state = _load_state(run_dir)
    if args.password_env:
        raw_pw = os.environ.get(args.password_env, "")
        if not raw_pw:
            raise ValueError(f"Environment variable '{args.password_env}' is unset or empty")
    else:
        raw_pw = sys.stdin.read().strip()
    if len(raw_pw) < 12:
        raise ValueError("Customer demo password must be at least 12 characters")

    email = args.email.strip().lower()
    display_name = args.display_name.strip()
    if not email or "@" not in email or len(display_name) < 2:
        raise ValueError("Valid email and display_name (>= 2 chars) required")

    from app.modules.identity.security import hash_password
    from sqlalchemy import create_engine
    from sqlalchemy import text as sa_text

    pw_hash = hash_password(raw_pw)
    engine = create_engine(state["environment"]["DATABASE_URL"])
    with engine.begin() as conn:
        row = conn.execute(
            sa_text("SELECT id FROM adora.users WHERE lower(email) = :email"),
            {"email": email},
        ).first()
        if row is None:
            user_id = conn.execute(
                sa_text(
                    """
                    INSERT INTO adora.users (email, password_hash, display_name, status, email_verified_at)
                    VALUES (:email, :pw_hash, :display_name, 'active', now())
                    RETURNING id
                    """
                ),
                {"email": email, "pw_hash": pw_hash, "display_name": display_name},
            ).scalar_one()
        else:
            user_id = row[0]
            conn.execute(
                sa_text(
                    """
                    UPDATE adora.users
                    SET password_hash = :pw_hash,
                        display_name = :display_name,
                        status = 'active',
                        email_verified_at = COALESCE(email_verified_at, now()),
                        updated_at = now()
                    WHERE id = :uid
                    """
                ),
                {"pw_hash": pw_hash, "display_name": display_name, "uid": user_id},
            )
        conn.execute(
            sa_text(
                """
                INSERT INTO adora.user_roles (user_id, role)
                VALUES (:uid, 'traveler')
                ON CONFLICT (user_id, role) DO NOTHING
                """
            ),
            {"uid": user_id},
        )
    engine.dispose()
    print(
        json.dumps(
            {
                "status": "CUSTOMER_BOOTSTRAPPED",
                "user_id": str(user_id),
                "email": email,
                "display_name": display_name,
                "email_verified": True,
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="ADORA V2 reproducible local runtime CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser(
        "prepare", help="Provision fresh local containers and migrate to head"
    )
    p_prep.add_argument("--run", required=True, help="Fresh external runtime directory")
    p_prep.add_argument(
        "--ports",
        nargs=4,
        type=int,
        required=True,
        metavar=("PG", "REDIS", "API", "WEB"),
        help="Four distinct loopback ports",
    )
    p_prep.add_argument(
        "--workspace",
        default=str(DEFAULT_WORKSPACE),
        help="Path to external adora-data-workspace",
    )
    p_prep.add_argument(
        "--use-existing-build",
        action="store_true",
        help="Skip next build and reuse existing apps/web/.next",
    )
    p_prep.add_argument(
        "--brevo-env",
        default=None,
        help="Optional external brevo.env file path (outside Git repo; values never copied to state)",
    )
    p_prep.add_argument(
        "--r2-env",
        default=None,
        help="Optional external r2.env file path (outside Git repo; values never copied to state)",
    )
    p_prep.set_defaults(func=cmd_prepare)

    p_start = sub.add_parser(
        "start", help="Start containers, API, email worker, and Web servers"
    )
    p_start.add_argument("--run", required=True)
    p_start.add_argument(
        "--brevo-env",
        default=None,
        help="Optional override path to external brevo.env file",
    )
    p_start.add_argument(
        "--r2-env",
        default=None,
        help="Optional path to external r2.env file (outside Git repo; never copied to state)",
    )
    p_start.add_argument(
        "--media-storage-provider",
        choices=["local", "r2"],
        default=None,
        help="Explicit media storage provider selection (default: local offline)",
    )
    p_start.add_argument(
        "--enable-r2",
        action="store_true",
        help="Explicitly activate Cloudflare R2 media storage using --r2-env",
    )
    p_start.add_argument(
        "--enable-r2-live-test",
        action="store_true",
        help="Activate bounded controlled live R2 verification under verification/<campaign_id>/",
    )
    p_start.add_argument(
        "--r2-campaign-id",
        default=None,
        help="Unique campaign identifier for bounded live R2 verification",
    )
    p_start.add_argument(
        "--r2-authorization-id",
        default=None,
        help="Written authorization identifier enforcing strictly one live R2 campaign per authorization",
    )
    p_start.add_argument(
        "--r2-campaign-ledger",
        default=None,
        help="External file-locked R2 live campaign ledger JSON path outside Git",
    )
    p_start.add_argument(
        "--enable-controlled-live-test",
        action="store_true",
        help=(
            "Explicitly activate bounded Brevo live sending (<=8 messages, strictly restricted "
            "to BREVO_TEST_RECIPIENT). Default is local_sink with BREVO_LIVE_TEST_ENABLED=false."
        ),
    )
    p_start.add_argument(
        "--live-max-messages",
        type=int,
        default=None,
        help="Authorized campaign cap (1..8; default 5)",
    )
    p_start.add_argument(
        "--live-campaign-id",
        default=None,
        help="Explicit campaign identifier bound to DB + external campaign ledger",
    )
    p_start.add_argument(
        "--live-campaign-hours",
        type=int,
        default=24,
        help="Campaign expiration horizon in hours (1..24; default 24)",
    )
    p_start.add_argument(
        "--live-campaign-ledger",
        default=None,
        help="External OS-locked campaign ledger JSON path outside Git repository",
    )
    p_start.add_argument(
        "--enable-demo-gemini",
        action="store_true",
        help="Explicitly activate bounded live Gemini for instructor demo (requires approval+ledger files)",
    )
    p_start.add_argument(
        "--gemini-env",
        default=None,
        help="Optional external env file containing GEMINI_API_KEY (outside Git)",
    )
    p_start.add_argument(
        "--gemini-approval-file",
        default=None,
        help="External time-bounded Gemini approval JSON path outside Git",
    )
    p_start.add_argument(
        "--gemini-ledger-file",
        default=None,
        help="External initialized Gemini call/cost ledger JSON path outside Git",
    )
    p_start.add_argument(
        "--enable-operational-gemini",
        action="store_true",
        help="Enable owner-managed paid Gemini Operational Mode using --gemini-operational-env",
    )
    p_start.add_argument(
        "--gemini-operational-env",
        default=None,
        help=(
            "External owner-managed env file outside Git (e.g. "
            r"F:\Coding\Adora System Mega Project\adora-local-secrets\gemini-operational.env)"
        ),
    )
    p_start.add_argument(
        "--public-web-origin",
        default=None,
        help="Trusted public web origin (e.g. https://adora-system-five.vercel.app) for CORS and email links",
    )
    p_start.add_argument(
        "--extra-trusted-origin",
        action="append",
        default=None,
        help="Additional trusted HTTPS web origin (e.g. Vercel branch preview URL); repeatable",
    )
    p_start.add_argument(
        "--origin-auth-env",
        default=None,
        help="External env file containing ADORA_ORIGIN_AUTH_SECRET (>=32 chars) outside Git",
    )
    p_start.add_argument(
        "--origin-auth-secret-env",
        default=None,
        help="Process environment variable name containing ADORA_ORIGIN_AUTH_SECRET",
    )
    p_start.add_argument(
        "--require-origin-auth",
        action="store_true",
        help="Fail closed unless ADORA_ORIGIN_AUTH_SECRET is provided",
    )
    p_start.add_argument(
        "--disable-api-docs",
        action="store_true",
        help="Disable FastAPI /docs, /redoc, and /openapi.json endpoints",
    )
    p_start.set_defaults(func=cmd_start)

    p_check = sub.add_parser("check", help="Run health, revision, and safety checks")
    p_check.add_argument("--run", required=True)
    p_check.add_argument("--origin-auth-env", default=None)
    p_check.add_argument("--origin-auth-secret-env", default=None)
    p_check.set_defaults(func=cmd_check)

    p_migrate = sub.add_parser(
        "migrate",
        help="Run Alembic upgrade/check, schema audit, dataset, commerce, and PDF checks on an existing runtime",
    )
    p_migrate.add_argument("--run", required=True)
    p_migrate.set_defaults(func=cmd_migrate)

    p_gauth = sub.add_parser(
        "init-gemini-demo-auth",
        help="Create a fresh, time-bounded Gemini instructor-demo authorization and ledger outside Git",
    )
    p_gauth.add_argument("--run", required=True)
    p_gauth.add_argument("--model", default="gemini-3.5-flash-lite")
    p_gauth.add_argument("--max-calls", type=int, default=24)
    p_gauth.add_argument("--max-hours", type=int, default=6)
    p_gauth.add_argument("--max-cost-usd", type=float, default=1.5)
    p_gauth.add_argument("--approval-file", default=None)
    p_gauth.add_argument("--ledger-file", default=None)
    p_gauth.set_defaults(func=cmd_init_gemini_demo_auth)

    p_cust = sub.add_parser(
        "bootstrap-customer",
        help="Securely bootstrap a verified synthetic customer account (password via --password-env or stdin)",
    )
    p_cust.add_argument("--run", required=True)
    p_cust.add_argument("--email", required=True)
    p_cust.add_argument("--display-name", required=True)
    p_cust.add_argument("--password-env", default=None)
    p_cust.set_defaults(func=cmd_bootstrap_customer)

    p_stop = sub.add_parser(
        "stop", help="Stop API and Web servers (preserving DB data)"
    )
    p_stop.add_argument("--run", required=True)
    p_stop.add_argument(
        "--stop-containers",
        action="store_true",
        help="Also stop PostgreSQL and Redis containers without deleting data",
    )
    p_stop.set_defaults(func=cmd_stop)

    p_status = sub.add_parser("status", help="Inspect runtime status")
    p_status.add_argument("--run", required=True)
    p_status.set_defaults(func=cmd_status)

    p_boot = sub.add_parser(
        "bootstrap-admin",
        help="Securely bootstrap a local staff account (reads password from --password-env or stdin)",
    )
    p_boot.add_argument("--run", required=True)
    p_boot.add_argument("--email", required=True)
    p_boot.add_argument("--display-name", required=True)
    p_boot.add_argument(
        "--role",
        default="super_admin",
        choices=[
            "super_admin",
            "operations_manager",
            "content_editor",
            "customer_support",
        ],
    )
    p_boot.add_argument(
        "--password-env",
        default=None,
        help="Environment variable containing the staff password (if omitted, reads from stdin)",
    )
    p_boot.set_defaults(func=cmd_bootstrap_admin)

    p_close = sub.add_parser(
        "close-live-campaign",
        help="Permanently close the controlled live campaign without resetting usage history",
    )
    p_close.add_argument("--run", required=True)
    p_close.add_argument("--live-campaign-ledger", default=None)
    p_close.add_argument(
        "--reason", default="Controlled live verification campaign completed"
    )
    p_close.set_defaults(func=cmd_close_live_campaign)

    p_check_r2 = sub.add_parser(
        "check-r2",
        help="Perform minimal read-only Cloudflare R2 connectivity preflight (ListObjectsV2 MaxKeys=1)",
    )
    p_check_r2.add_argument("--r2-env", required=True)
    p_check_r2.set_defaults(func=cmd_check_r2)

    p_close_r2 = sub.add_parser(
        "close-r2-campaign",
        help="Clean up exact manifest objects from a controlled R2 campaign and close its ledger",
    )
    p_close_r2.add_argument("--r2-campaign-ledger", required=True)
    p_close_r2.add_argument("--r2-env", default=None)
    p_close_r2.add_argument("--cleanup-manifest", action="store_true")
    p_close_r2.add_argument(
        "--reason", default="Controlled live R2 verification campaign completed"
    )
    p_close_r2.set_defaults(func=cmd_close_r2_campaign)

    parsed = parser.parse_args()
    parsed.func(parsed)


if __name__ == "__main__":
    main()
