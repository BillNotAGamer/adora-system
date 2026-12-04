"""Windows local demo: prepare/start/check/stop; no cloud target or destructive reset.

Use project .venv Python. State/secrets/evidence live in a fresh external directory.
Requires existing Docker images, dependencies, Chrome and accepted source workspace.
"""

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
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
API = ROOT / "services/api"
sys.path.insert(0, str(API))
from app.infrastructure.database_safety import validate_local_target  # noqa: E402
from app.modules.demo_planning.knowledge import load  # noqa: E402
from app.modules.demo_planning.smart import discovery  # noqa: E402

PYTHON = API / ".venv/Scripts/python.exe"
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
LABEL = "adora.local-demo.owner"


def write(path: Path, data: Any) -> None:
    path.write_bytes((json.dumps(data, indent=2) + "\n").encode())


def run(
    args: list[str],
    folder: Path,
    *,
    env: dict[str, str] | None = None,
    cwd: Path = ROOT,
    input_text: str | None = None,
) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        creationflags=HIDDEN,
        timeout=180,
    )
    with (folder / "commands.log").open("a", encoding="utf-8") as log:
        log.write(result.stdout + result.stderr)
    if result.returncode:
        raise ValueError("Local command failed; inspect private external commands.log")
    return result.stdout


def external(path: Path) -> Path:
    path = path.resolve()
    if path.is_relative_to(ROOT) or path == ROOT.parent or path == Path(path.anchor):
        raise ValueError("Dedicated external run directory required")
    return path


def check_port(port: int) -> None:
    if not 1024 <= port <= 65535:
        raise ValueError("Unprivileged port required")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def pins() -> dict[str, str]:
    paths = sorted(
        {
            *ROOT.glob("data/demo05/*.json"),
            *ROOT.glob("infrastructure/db/sql/000[1-5]*.sql"),
            *ROOT.glob("services/api/alembic/versions/000[1-5]*.py"),
            *ROOT.glob("services/api/app/modules/demo_planning/*.py"),
            ROOT / "services/api/scripts/local_demo.py",
        }
    )
    return {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }


def state(folder: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((external(folder) / "runtime.json").read_text())
    validate_local_target(data["environment"]["DATABASE_URL"])
    if data["pins"] != pins() or data["environment"]["ADORA_GEMINI_ENABLED"] != "false":
        raise ValueError("Runtime source/config identity changed; create a fresh run")
    for name in data["containers"]:
        actual = run(
            ["docker", "inspect", "--format", '{{index .Config.Labels "' + LABEL + '"}}', name],
            folder,
        ).strip()
        if actual != data["owner"]:
            raise ValueError("Container ownership mismatch")
    return data


def prepare(folder: Path, workspace: Path, ports: list[int], *, build: bool = True) -> None:
    folder = external(folder)
    if folder.exists() or len(set(ports)) != 4:
        raise ValueError("Fresh directory and four distinct ports required")
    for port in ports:
        check_port(port)
    knowledge = load(workspace)
    if discovery(knowledge)["verified_source_identity_entries"] != 170:
        raise ValueError("Reviewed national fixture required")
    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.is_file() or not shutil.which("docker") or not shutil.which("node"):
        raise ValueError("Existing Docker, Node and Chrome required")
    folder.mkdir(parents=True)
    owner = secrets.token_hex(16)
    database = "adora_pe01_backend_" + owner[:10]
    password = secrets.token_hex(24)
    token = secrets.token_hex(24)
    pg = "adora-backend-pg-" + owner[:10]
    redis = "adora-backend-redis-" + owner[:10]
    pg_port, redis_port, api_port, web_port = ports
    postgres_env = folder / "postgres-private.env"
    postgres_env.write_text(
        f"POSTGRES_USER=adora\nPOSTGRES_PASSWORD={password}\nPOSTGRES_DB={database}\n",
        encoding="utf-8",
    )
    environment = {
        "DATABASE_URL": f"postgresql+psycopg://adora:{password}@127.0.0.1:{pg_port}/{database}",
        "REDIS_URL": f"redis://127.0.0.1:{redis_port}/0",
        "JWT_SIGNING_KEY": secrets.token_hex(32),
        "ADORA_DISPOSABLE_TOKEN": token,
        "ADORA_ENVIRONMENT": "test",
        "ADORA_DEMO_REFERENCE_ENABLED": "true",
        "ADORA_DEMO_PAYMENT_ENABLED": "true",
        "ADORA_GEMINI_ENABLED": "false",
        "ADORA_REFERENCE_AI_ENABLED": "false",
        "ADORA_INTENT_AI_ENABLED": "false",
        "ADORA_DEMO_KNOWLEDGE_WORKSPACE": str(workspace.resolve()),
        "ADORA_DEMO_SERVICE_CATALOG_FILE": str(folder / "illustrative-catalog.json"),
        "ADORA_DEMO_PDF_EXECUTABLE": str(chrome),
        "ADORA_DEMO_DOCUMENT_WORKSPACE": str(folder / "documents"),
        "ADORA_CORS_ORIGINS": json.dumps([f"http://127.0.0.1:{web_port}", "http://test"]),
        "ADORA_DEMO_API_BASE_URL": f"http://127.0.0.1:{api_port}",
        "ADORA_CUSTOMER_LOCAL_ATTESTATION": token,
    }
    (folder / "documents").mkdir()
    shutil.copyfile(
        API / "tests/fixtures/demo_service_catalog.json", folder / "illustrative-catalog.json"
    )
    data = {
        "owner": owner,
        "database": database,
        "containers": [pg, redis],
        "ports": ports,
        "pins": pins(),
        "environment": environment,
        "status": "PREPARING",
        "processes": [],
    }
    write(folder / "runtime.json", data)
    write(folder / "local-test-environment.json", environment)
    run(["docker", "image", "inspect", "postgis/postgis:17-3.5"], folder)
    run(["docker", "image", "inspect", "redis:7.4-alpine"], folder)
    run(
        [
            "docker",
            "run",
            "--pull=never",
            "-d",
            "--name",
            pg,
            "--label",
            f"{LABEL}={owner}",
            "-p",
            f"127.0.0.1:{pg_port}:5432",
            "--env-file",
            str(postgres_env),
            "postgis/postgis:17-3.5",
        ],
        folder,
    )
    run(
        [
            "docker",
            "run",
            "--pull=never",
            "-d",
            "--name",
            redis,
            "--label",
            f"{LABEL}={owner}",
            "-p",
            f"127.0.0.1:{redis_port}:6379",
            "redis:7.4-alpine",
        ],
        folder,
    )
    for _ in range(40):
        ready = subprocess.run(
            ["docker", "exec", pg, "pg_isready", "-U", "adora", "-d", database],
            capture_output=True,
            creationflags=HIDDEN,
        )
        if ready.returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise ValueError("Disposable PostgreSQL did not become ready")
    run(
        [
            "docker",
            "exec",
            "-i",
            pg,
            "psql",
            "-U",
            "adora",
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
        ],
        folder,
        input_text=f"COMMENT ON DATABASE {database} IS 'adora-pe01-disposable:{token}';",
    )
    env = {**os.environ, **environment}
    run([str(PYTHON), "-m", "alembic", "upgrade", "0005_travel_pack"], folder, env=env, cwd=API)
    run([str(PYTHON), "-m", "alembic", "check"], folder, env=env, cwd=API)
    run([str(PYTHON), "scripts/audit_schema.py"], folder, env=env, cwd=API)
    if build:
        corepack = shutil.which("corepack.cmd") or shutil.which("corepack")
        if corepack is None:
            raise ValueError("Existing corepack required")
        run([corepack, "pnpm@12.16.1", "--filter", "@adora/web", "build"], folder, env=env)
    if not (ROOT / "apps/web/.next/BUILD_ID").is_file():
        raise ValueError("Production build required")
    data["status"] = "READY"
    write(folder / "runtime.json", data)
    print(
        json.dumps({"status": "READY", "database": database, "ports": ports, "cloud_access": False})
    )


def process_identity(port: int, folder: Path) -> dict[str, Any]:
    # Query the listener, not the Windows .venv launcher. No credentials in commands.
    command = (
        f"$taskPid=(Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort {port} "
        "-State Listen -ErrorAction Stop | Select-Object -First 1).OwningProcess; "
        'Get-CimInstance Win32_Process -Filter "ProcessId=$taskPid" | '
        "Select-Object ProcessId,ParentProcessId,CreationDate,CommandLine "
        "| ConvertTo-Json -Compress"
    )
    return json.loads(run(["powershell", "-NoProfile", "-Command", command], folder))  # type: ignore[no-any-return]


def start(folder: Path) -> None:
    data = state(folder)
    if data["status"] not in {"READY", "STOPPED"}:
        raise ValueError("Ready/stopped owned runtime required; no competing start")
    for container in data["containers"]:
        run(["docker", "start", container], folder)
    api_port, web_port = data["ports"][2:]
    for port in [api_port, web_port]:
        check_port(port)
    env = {**os.environ, **data["environment"]}
    for kind, port, args in [
        (
            "api",
            api_port,
            [str(PYTHON), str(API / "scripts/run_server.py"), "--port", str(api_port)],
        ),
        (
            "web",
            web_port,
            [
                shutil.which("node") or "node",
                str(ROOT / "apps/web/node_modules/next/dist/bin/next"),
                "start",
                "-H",
                "127.0.0.1",
                "-p",
                str(web_port),
            ],
        ),
    ]:
        with (folder / f"{kind}.log").open("ab") as output:
            child = subprocess.Popen(
                args,
                cwd=ROOT / "apps/web" if kind == "web" else ROOT,
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=HIDDEN,
            )
        for _ in range(60):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.5)
        else:
            raise ValueError("Owned local server did not become ready")
        identity = process_identity(port, folder)
        command = identity.get("CommandLine") or ""
        if ("run_server.py" if kind == "api" else "next") not in command or str(
            port
        ) not in command:
            raise ValueError("Unexpected listener; do not terminate it")
        # A listener must be our launched process or its immediate .venv child.
        if child.pid not in {identity["ProcessId"], identity["ParentProcessId"]}:
            raise ValueError("Listener ancestry not owned")
        data["processes"].append({"kind": kind, "port": port, "identity": identity})
        write(folder / "runtime.json", data)
    data["status"] = "RUNNING"
    write(folder / "runtime.json", data)
    check(folder)


def check(folder: Path) -> None:
    import httpx

    data = state(folder)
    env = data["environment"]
    with httpx.Client(timeout=30) as client:
        base = env["ADORA_DEMO_API_BASE_URL"]
        proof = client.get(
            base + "/api/v1/demo-planning/runtime",
            headers={"X-Adora-Local-Attestation": env["ADORA_DISPOSABLE_TOKEN"]},
        )
        proof.raise_for_status()
        assert proof.json() == {"local_disposable": True}
        catalog = client.get(base + "/api/v1/smart-travel/discovery")
        catalog.raise_for_status()
        assert len(catalog.json()["entries"]) == 170
        survey = {"destination_id": "osm:way/340128580", "start_date": "2026-12-10"}
        composed = client.post(base + "/api/v1/smart-travel/compose", json=survey)
        composed.raise_for_status()
        assert composed.json()["composition"]["status"] == "complete"
        web = client.get(f"http://127.0.0.1:{data['ports'][3]}/api/smart-travel")
        web.raise_for_status()
        assert len(web.json()["entries"]) == 170
    write(
        folder / "smoke.json",
        {
            "status": "passed",
            "entries": 170,
            "local_attestation": True,
            "fastapi_compose": True,
            "next_bff": True,
            "external_inference_enabled": False,
        },
    )
    print("Local attestation / 170-entry discovery / grounded composition / Next BFF: PASS")


def stop(folder: Path) -> None:
    data = state(folder)
    for process in reversed(data["processes"]):
        current = process_identity(process["port"], folder)
        if current != process["identity"]:
            raise ValueError("PID/creation/command identity changed; manual owner review required")
        pid = int(current["ProcessId"])
        run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"[System.Diagnostics.Process]::GetProcessById({pid}).Kill()",
            ],
            folder,
        )
    for name in data["containers"]:
        run(["docker", "stop", name], folder)
    data.update(status="STOPPED", processes=[])
    write(folder / "runtime.json", data)
    print("Stopped verified owned workers/containers; evidence and data retained")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "start", "check", "stop"])
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=ROOT.parent / "adora-data-workspace")
    parser.add_argument("--ports", type=int, nargs=4, default=[55446, 56393, 8116, 3121])
    parser.add_argument(
        "--use-existing-build",
        action="store_true",
        help="Only after explicitly building current source",
    )
    args = parser.parse_args()
    try:
        folder = external(args.run)
        if args.action == "prepare":
            prepare(folder, args.workspace, args.ports, build=not args.use_existing_build)
        else:
            {"start": start, "check": check, "stop": stop}[args.action](folder)
    except Exception as error:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "category": type(error).__name__,
                    "message": (
                        "Local setup failed; no cloud fallback, reset or automatic retry. "
                        "Inspect retained private evidence."
                    ),
                }
            )
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
