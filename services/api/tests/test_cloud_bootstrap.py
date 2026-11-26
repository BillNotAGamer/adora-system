"""Cloud runner authorization unit tests and LOCAL ONLY restricted-role rehearsal.

Backup evidence here is explicitly mocked TEST ONLY data, never a real backup claim.
"""

import hashlib
import hmac
import json
import os
import runpy
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.engine import make_url

from app.infrastructure.cloud_bootstrap import (
    ARTIFACTS,
    INITIAL_APPROVAL,
    INITIAL_CA,
    INITIAL_TARGET,
    LOCK_ID,
    Authorization,
    Backup,
    InitialBootstrapNoBackup,
    Manifest,
    cloud_url_allowed,
    digest,
    execute_bootstrap,
    inspect_target,
    plan,
    validate_approval,
)
from app.infrastructure.database_safety import attest_disposable, validate_local_target

ROOT = Path(__file__).resolve().parents[3]
RELEASE = "a" * 40
SECRET = "TEST-ONLY-" + ("x" * 40)


def approval(manifest: Manifest, reference: str = "TEST ONLY local rehearsal") -> Authorization:
    now = datetime.now(UTC)
    value = {
        "manifest_sha256": digest(manifest.model_dump(mode="json")),
        "owner_approval_reference": reference,
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=10)).isoformat(),
        "nonce": uuid4().hex,
    }
    unsigned = Authorization.model_validate({**value, "signature": ""})
    signature = hmac.new(
        SECRET.encode(),
        json.dumps(
            unsigned.model_dump(mode="json", exclude={"signature"}),
            sort_keys=True,
            separators=(",", ":"),
        ).encode(),
        hashlib.sha256,
    ).hexdigest()
    return unsigned.model_copy(update={"signature": signature})


def mock_backup(tmp_path: Path) -> Backup:
    archive = tmp_path / "TEST-ONLY-mock-archive"
    archive.write_bytes(b"TEST ONLY MOCK BACKUP EVIDENCE - NOT AN ARCHIVE")
    report = tmp_path / "TEST-ONLY-mock-restore-report"
    report.write_bytes(b"TEST ONLY MOCK RESTORE ATTESTATION - NOT A REAL RESTORE")
    return Backup(
        archive_path=archive,
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        restore_report_path=report,
        restore_report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
        restored_on_disposable=True,
        verified_at=datetime.now(UTC),
    )


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://example:placeholder@127.0.0.1/db",
        "postgresql+psycopg://example:placeholder@region.pooler.supabase.com:6543/postgres",
        "postgresql+psycopg://example:placeholder@region.pooler.supabase.com:5432/postgres?host=other",
    ],
)
def test_reject_unsafe_cloud_connection(url: str) -> None:
    with pytest.raises(ValueError):
        cloud_url_allowed(make_url(url))


@pytest.fixture
def target(
    tmp_path: Path, request: pytest.FixtureRequest
) -> Iterator[tuple[Engine, Engine, Manifest]]:
    value = os.getenv("A2_LOCAL_ADMIN_DATABASE_URL")
    if not value:
        pytest.skip("Explicit task-owned A2 local admin target required")
    validate_local_target(value)
    admin = create_engine(value, hide_parameters=True, connect_args={"connect_timeout": 3})
    with admin.connect() as connection:
        attest_disposable(connection)
    name = "adora_pe01_a2_" + uuid4().hex[:12]
    role = "a2_" + uuid4().hex[:12]
    password = uuid4().hex
    # These identifiers are generated hex only; never supplied by HTTP/cloud input.
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql(
            f"CREATE ROLE {role} LOGIN PASSWORD '{password}' "
            "NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS"
        )
        connection.exec_driver_sql(f"CREATE DATABASE {name} TEMPLATE template0")
        connection.exec_driver_sql(f"GRANT CREATE ON DATABASE {name} TO {role}")
    local = make_url(value).set(database=name)
    supervisor = create_engine(local, hide_parameters=True)
    namespace = getattr(request, "param", "extensions")
    assert namespace in ("public", "extensions")
    with supervisor.begin() as connection:
        connection.exec_driver_sql("CREATE SCHEMA extensions")
        connection.exec_driver_sql(f"CREATE EXTENSION postgis WITH SCHEMA {namespace}")
        connection.exec_driver_sql("CREATE SCHEMA auth")
        connection.exec_driver_sql(
            "CREATE TABLE auth.sentinel(value text); INSERT INTO auth.sentinel VALUES ('TEST ONLY')"
        )
        connection.exec_driver_sql(f"GRANT USAGE ON SCHEMA extensions TO {role}")
        connection.exec_driver_sql(f"GRANT USAGE,CREATE ON SCHEMA public TO {role}")
    restricted = create_engine(local.set(username=role, password=password), hide_parameters=True)
    with restricted.connect() as connection:
        if namespace == "extensions":
            manifest = plan(connection, ROOT, RELEASE)
        else:
            info = inspect_target(connection)
            manifest = Manifest(
                release_sha=RELEASE,
                artifacts=ARTIFACTS,
                target_fingerprint=info["target_fingerprint"],
                server_version=info["server_version"],
                postgis_version=info["postgis_version"],
            )
        manifest = manifest.model_copy(update={"backup": mock_backup(tmp_path)})
    yield restricted, supervisor, manifest
    restricted.dispose()
    supervisor.dispose()
    admin.dispose()
    # Fixtures disappear with the task-owned container; no unknown database reset.


def test_restricted_bootstrap(target: tuple[Engine, Engine, Manifest]) -> None:
    engine, supervisor, manifest = target
    with engine.connect() as connection:
        result = execute_bootstrap(connection, manifest, approval(manifest), SECRET, ROOT, RELEASE)
        assert result == {"revision": "0002_atelier", "table_count": 30, "committed": True}
    with supervisor.connect() as connection:
        assert connection.scalar(text("SELECT value FROM auth.sentinel")) == "TEST ONLY"
        flags = connection.execute(
            text(
                "SELECT rolsuper,rolcreatedb,rolcreaterole,rolbypassrls "
                "FROM pg_roles WHERE rolname=:role"
            ),
            {"role": engine.url.username},
        ).one()
        assert not any(flags)
        assert (
            connection.scalar(
                text(
                    "SELECT extensions.st_distance("
                    "'SRID=4326;POINT(108.44 11.94)'::extensions.geography,"
                    "'SRID=4326;POINT(108.44 11.94)'::extensions.geography)"
                )
            )
            == 0
        )
    with engine.connect() as connection, pytest.raises(ValueError, match="Existing"):
        execute_bootstrap(connection, manifest, approval(manifest), SECRET, ROOT, RELEASE)


@pytest.mark.parametrize(
    "case", ["approval", "expired", "signature", "manifest", "target", "backup", "release"]
)
def test_reject_bad_approval_and_target(target: tuple[Engine, Engine, Manifest], case: str) -> None:
    engine, supervisor, manifest = target
    auth: Authorization | None = approval(manifest)
    release = RELEASE
    if case == "approval":
        auth = None
    elif case == "expired":
        assert auth is not None
        auth = auth.model_copy(update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)})
    elif case == "signature":
        assert auth is not None
        auth = auth.model_copy(update={"signature": "wrong"})
    elif case == "manifest":
        manifest = manifest.model_copy(update={"to_revision": "bad"})
    elif case == "target":
        manifest = manifest.model_copy(update={"target_fingerprint": "wrong"})
        auth = approval(manifest)
    elif case == "backup":
        manifest = manifest.model_copy(update={"backup": None})
        auth = approval(manifest)
    elif case == "release":
        release = "b" * 40
    with engine.connect() as connection, pytest.raises(ValueError):
        execute_bootstrap(connection, manifest, auth, SECRET, ROOT, release)
    with supervisor.connect() as connection:
        assert not inspect_target(connection)["adora_exists"]


def test_concurrent_deployment_rejected(target: tuple[Engine, Engine, Manifest]) -> None:
    engine, supervisor, manifest = target
    with supervisor.connect() as held, held.begin():
        held.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_ID})
        with engine.connect() as connection, pytest.raises(ValueError, match="lock"):
            execute_bootstrap(connection, manifest, approval(manifest), SECRET, ROOT, RELEASE)


def test_transaction_rolls_back_unexpected_failure(
    target: tuple[Engine, Engine, Manifest], monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, supervisor, manifest = target

    def reject(connection: Connection) -> None:
        raise ValueError("TEST ONLY final audit failure")

    monkeypatch.setattr("app.infrastructure.cloud_bootstrap._audit_sync", reject)
    with engine.connect() as connection, pytest.raises(ValueError, match="audit failure"):
        execute_bootstrap(connection, manifest, approval(manifest), SECRET, ROOT, RELEASE)
    with supervisor.connect() as connection:
        info = inspect_target(connection)
        assert not info["adora_exists"] and not info["history_exists"]


def test_changed_artifact_rejected(tmp_path: Path) -> None:
    from app.infrastructure.cloud_bootstrap import verify_artifacts

    for path in ARTIFACTS:
        target_path = tmp_path / path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes((ROOT / path).read_bytes())
    (tmp_path / next(iter(ARTIFACTS))).write_text("TEST ONLY changed file")
    with pytest.raises(ValueError, match="checksum"):
        verify_artifacts(tmp_path)


@pytest.mark.parametrize("conflict", ["schema", "history"])
def test_existing_state_rejected(target: tuple[Engine, Engine, Manifest], conflict: str) -> None:
    engine, supervisor, manifest = target
    with supervisor.begin() as connection:
        if conflict == "schema":
            connection.exec_driver_sql("CREATE SCHEMA adora")
        else:
            connection.exec_driver_sql("CREATE TABLE public.alembic_version(version_num text)")
    with engine.connect() as connection, pytest.raises(ValueError, match="Existing"):
        execute_bootstrap(connection, manifest, approval(manifest), SECRET, ROOT, RELEASE)


@pytest.mark.parametrize("target", ["public"], indirect=True)
def test_missing_postgis_namespace_rejected(target: tuple[Engine, Engine, Manifest]) -> None:
    engine, supervisor, manifest = target
    with engine.connect() as connection, pytest.raises(ValueError, match="extensions"):
        execute_bootstrap(connection, manifest, approval(manifest), SECRET, ROOT, RELEASE)


def test_backup_tampering_rejected(tmp_path: Path) -> None:
    backup = mock_backup(tmp_path)
    manifest = Manifest(
        release_sha=RELEASE,
        artifacts=ARTIFACTS,
        target_fingerprint="TEST ONLY",
        server_version="17.0",
        postgis_version="3.4.3",
        backup=backup,
    )
    auth = approval(manifest)
    backup.archive_path.write_bytes(b"TEST ONLY modified evidence")
    with pytest.raises(ValueError, match="checksum"):
        validate_approval(manifest, auth, SECRET, ROOT, RELEASE)


def test_cli_apply_without_approval_never_connects(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Unauthorized apply attempted a connection")

    monkeypatch.setattr("sqlalchemy.create_engine", forbidden)
    monkeypatch.setattr(sys, "argv", ["supabase_bootstrap", "--mode", "apply"])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(
            str(ROOT / "services/api/scripts/supabase_bootstrap.py"), run_name="__main__"
        )
    assert error.value.code == 1


def initial_manifest(monkeypatch: pytest.MonkeyPatch) -> Manifest:
    """Synthetic guard test only: no cloud connection or backup claim."""
    # Keep tests deterministic after the real, deliberately expiring execution date.
    monkeypatch.setattr(
        "app.infrastructure.cloud_bootstrap.INITIAL_DEADLINE",
        datetime.now(UTC) + timedelta(days=1),
    )
    return Manifest(
        release_sha=RELEASE,
        artifacts=ARTIFACTS,
        target_fingerprint=INITIAL_TARGET,
        server_version="17.12",
        postgis_version="3.3.7",
        tls_ca_sha256=INITIAL_CA,
        initial_bootstrap_no_backup=InitialBootstrapNoBackup(
            approval_reference=INITIAL_APPROVAL,
            release_sha=RELEASE,
            target_fingerprint=INITIAL_TARGET,
        ),
    )


def test_specific_initial_no_backup_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = initial_manifest(monkeypatch)
    validate_approval(manifest, approval(manifest, INITIAL_APPROVAL), SECRET, ROOT, RELEASE)
    assert manifest.backup is None
    assert manifest.initial_bootstrap_no_backup is not None
    assert not manifest.initial_bootstrap_no_backup.backup_performed


@pytest.mark.parametrize(
    "field,value",
    [
        ("target_fingerprint", "wrong"),
        ("server_version", "18.6"),
        ("postgis_version", "3.4.3"),
        ("tls_ca_sha256", None),
        ("from_revision", "0001_adora"),
        ("to_revision", "0003"),
        ("expected_adora_absent", False),
        ("expected_history_absent", False),
        ("environment", "test"),
        ("release_sha", "b" * 40),
    ],
)
def test_initial_exception_mismatch_rejected(
    field: str,
    value: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = initial_manifest(monkeypatch).model_copy(update={field: value})
    with pytest.raises(ValueError):
        validate_approval(manifest, approval(manifest, INITIAL_APPROVAL), SECRET, ROOT, RELEASE)


@pytest.mark.parametrize("case", ["reference", "release", "risk", "backup", "date", "signature"])
def test_initial_exception_acceptance_rejected(
    case: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = initial_manifest(monkeypatch)
    exception = manifest.initial_bootstrap_no_backup
    assert exception is not None
    if case == "release":
        manifest = manifest.model_copy(
            update={
                "initial_bootstrap_no_backup": exception.model_copy(
                    update={"release_sha": "b" * 40}
                ),
            }
        )
    elif case == "risk":
        manifest = manifest.model_copy(
            update={
                "initial_bootstrap_no_backup": exception.model_copy(
                    update={"owner_accepted_no_backup_risk": False}
                ),
            }
        )
    elif case == "backup":
        manifest = manifest.model_copy(update={"backup": mock_backup(tmp_path)})
    elif case == "date":
        monkeypatch.setattr(
            "app.infrastructure.cloud_bootstrap.INITIAL_DEADLINE", datetime(2000, 1, 1, tzinfo=UTC)
        )
    auth = approval(manifest, INITIAL_APPROVAL if case != "reference" else "not approved")
    if case == "signature":
        auth = auth.model_copy(update={"signature": "invalid"})
    with pytest.raises(ValueError):
        validate_approval(manifest, auth, SECRET, ROOT, RELEASE)


@pytest.mark.parametrize("custom_ca", [False, True])
def test_cli_defaults_to_readonly_plan(
    target: tuple[Engine, Engine, Manifest],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    custom_ca: bool,
) -> None:
    engine, supervisor, _ = target
    statements: list[str] = []
    ca = tmp_path / "TEST-ONLY-CA.pem"
    ca.write_text("TEST ONLY not an actual certificate")

    def record(
        connection: Connection,
        cursor: object,
        statement: str,
        parameters: object,
        context: object,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    def isolated_engine(url: object, **kwargs: object) -> Engine:
        assert make_url(str(url)).drivername == "postgresql+psycopg"
        expected: dict[str, object] = {"sslmode": "require", "connect_timeout": 5}
        if custom_ca:
            expected.update(sslmode="verify-full", sslrootcert=str(ca.resolve()))
        assert kwargs["connect_args"] == expected
        return engine

    event.listen(engine, "before_cursor_execute", record)
    monkeypatch.setattr("sqlalchemy.create_engine", isolated_engine)
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        "postgresql://TEST:PLACEHOLDER@region.pooler.supabase.com:5432/postgres",
    )
    arguments = ["supabase_bootstrap"]
    if custom_ca:
        arguments += ["--ca-file", str(ca)]
    monkeypatch.setattr(sys, "argv", arguments)
    try:
        runpy.run_path(
            str(ROOT / "services/api/scripts/supabase_bootstrap.py"), run_name="__main__"
        )
    finally:
        event.remove(engine, "before_cursor_execute", record)
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "planned"
    assert result["result"]["tls_ca_sha256"] == (
        hashlib.sha256(ca.read_bytes()).hexdigest() if custom_ca else None
    )
    assert statements[0] == "SET TRANSACTION READ ONLY"
    assert all(s.startswith(("SET ", "SELECT ")) for s in statements)
    with supervisor.connect() as connection:
        assert not inspect_target(connection)["adora_exists"]


def test_apply_rejects_ca_not_bound_to_manifest(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    manifest = Manifest(
        release_sha=RELEASE,
        artifacts=ARTIFACTS,
        target_fingerprint="TEST ONLY",
        server_version="17.0",
        postgis_version="3.4.3",
        backup=mock_backup(tmp_path),
        tls_ca_sha256="TEST ONLY approved CA differs",
    )
    manifest_path = tmp_path / "manifest.json"
    authorization_path = tmp_path / "authorization.json"
    manifest_path.write_text(manifest.model_dump_json())
    authorization_path.write_text(approval(manifest).model_dump_json())

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Mismatched TLS CA attempted a connection")

    def git_output(command: list[str], **kwargs: object) -> str:
        return RELEASE if "rev-parse" in command else ""

    monkeypatch.setattr("sqlalchemy.create_engine", forbidden)
    monkeypatch.setattr("subprocess.check_output", git_output)
    monkeypatch.setenv("ADORA_CLOUD_APPROVAL_SECRET", SECRET)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "supabase_bootstrap",
            "--mode",
            "apply",
            "--manifest",
            str(manifest_path),
            "--authorization",
            str(authorization_path),
        ],
    )
    with pytest.raises(SystemExit) as error:
        runpy.run_path(
            str(ROOT / "services/api/scripts/supabase_bootstrap.py"), run_name="__main__"
        )
    assert error.value.code == 1
