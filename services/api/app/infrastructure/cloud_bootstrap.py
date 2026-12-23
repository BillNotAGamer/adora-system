"""Dedicated first-bootstrap engine. Local Alembic guards are never altered or imported."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final, Literal

from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, event, text
from sqlalchemy.engine import URL

from app.infrastructure.baseline_compatibility import adapt_statement
from app.infrastructure.schema_audit import _audit_sync

ARTIFACTS = {
    "infrastructure/db/sql/0001_adora_baseline.sql": (
        "b28d2c1877dc88adef6b04c1e424ef324308897ca5a1aba1b92c6254a7f56fe9"
    ),
    "services/api/alembic/versions/0001_adora_baseline.py": (
        "6dd49c8b2f6d8d6ed0eff2f5acbb71de80135ca181482da3145d8afbbffc22b3"
    ),
    "infrastructure/db/sql/0002_atelier_and_provenance.sql": (
        "9b3c54cba413fe5ab304e5e7685c1134c1e6e8b135528872c3d8108b47e5413a"
    ),
    "services/api/alembic/versions/0002_atelier_and_provenance.py": (
        "faacb9bd935447294595332c93a5b8fd01fd1a62d0a2c95c40adebcf00bbe87e"
    ),
}
LOCK_ID = 7549210831701
INITIAL_APPROVAL: Final = "ADORA-PE01D-GATE-B-OWNER-2026-11-26"
INITIAL_TARGET: Final = "acc193f0e6eb49d192c23c778cf0f8c9da2099fef4f821748f4545678069b28b"
INITIAL_CA: Final = "700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7"
# This dated exception cannot authorize later releases/deployments indefinitely.
INITIAL_DEADLINE = datetime(2026, 11, 26, 17, tzinfo=UTC)  # Nov 27 00:00 Asia/Bangkok


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Backup(Contract):
    archive_path: Path
    archive_sha256: str
    restore_report_path: Path
    restore_report_sha256: str
    restored_on_disposable: Literal[True]
    verified_at: datetime


class InitialBootstrapNoBackup(Contract):
    """Specific owner instruction, not backup evidence or a generic force option."""

    approval_reference: Literal["ADORA-PE01D-GATE-B-OWNER-2026-11-26"]
    release_sha: str
    target_fingerprint: Literal["acc193f0e6eb49d192c23c778cf0f8c9da2099fef4f821748f4545678069b28b"]
    scope: Literal["initial-adora-base-to-0002"] = "initial-adora-base-to-0002"
    backup_performed: Literal[False] = False
    owner_accepted_no_backup_risk: Literal[True] = True


class Manifest(Contract):
    environment: Literal["supabase-production"] = "supabase-production"
    release_sha: str
    artifacts: dict[str, str]
    target_fingerprint: str
    server_version: str
    postgis_version: str
    expected_adora_absent: Literal[True] = True
    expected_history_absent: Literal[True] = True
    from_revision: Literal["base"] = "base"
    to_revision: Literal["0002_atelier"] = "0002_atelier"
    compatibility: Literal["postgis_extensions_v1"] = "postgis_extensions_v1"
    tls_ca_sha256: str | None = None
    backup: Backup | None = None
    initial_bootstrap_no_backup: InitialBootstrapNoBackup | None = None


class Authorization(Contract):
    manifest_sha256: str
    owner_approval_reference: str
    issued_at: datetime
    expires_at: datetime
    nonce: str
    signature: str


def verify_artifacts(root: Path) -> None:
    for relative, expected in ARTIFACTS.items():
        if (
            hashlib.sha256((root / relative).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            != expected
        ):
            raise ValueError("Migration artifact checksum mismatch")


def inspect_target(connection: Connection) -> dict[str, Any]:
    url = connection.engine.url
    identity = connection.execute(text("SELECT current_database(),current_user")).one()
    fingerprint = digest([url.host, url.port or 5432, *identity])
    state = connection.execute(
        text(
            "SELECT to_regnamespace('adora') IS NOT NULL, "
            "to_regclass('public.alembic_version') IS NOT NULL"
        )
    ).one()
    extension = connection.execute(
        text(
            "SELECT e.extversion,n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='postgis'"
        )
    ).one_or_none()
    return {
        "target_fingerprint": fingerprint,
        "server_version": connection.scalar(text("SELECT current_setting('server_version')")),
        "adora_exists": bool(state[0]),
        "history_exists": bool(state[1]),
        "postgis_version": extension[0] if extension else None,
        "postgis_namespace": extension[1] if extension else None,
    }


def require_empty(info: dict[str, Any]) -> None:
    if info["adora_exists"] or info["history_exists"]:
        raise ValueError("Existing application schema/history; bootstrap rejected")
    if info["postgis_namespace"] != "extensions":
        raise ValueError("Pre-existing PostGIS in extensions is required")


def plan(connection: Connection, root: Path, release_sha: str) -> Manifest:
    verify_artifacts(root)
    info = inspect_target(connection)
    require_empty(info)
    return Manifest(
        release_sha=release_sha,
        artifacts=dict(ARTIFACTS),
        target_fingerprint=info["target_fingerprint"],
        server_version=info["server_version"],
        postgis_version=info["postgis_version"],
    )


def validate_approval(
    manifest: Manifest, approval: Authorization | None, secret: str, root: Path, release_sha: str
) -> None:
    # Revalidate even library callers; model_copy/model_construct can bypass literals.
    Manifest.model_validate(manifest.model_dump())
    if approval is None or len(secret) < 32:
        raise ValueError("Separate owner authorization and signing secret are required")
    now = datetime.now(UTC)
    if (
        approval.issued_at.tzinfo is None
        or approval.expires_at.tzinfo is None
        or not approval.issued_at <= now < approval.expires_at
        or approval.expires_at - approval.issued_at > timedelta(minutes=15)
        or len(approval.nonce) < 32
        or not approval.owner_approval_reference.strip()
    ):
        raise ValueError("Authorization is invalid or expired")
    if manifest.release_sha != release_sha or manifest.artifacts != ARTIFACTS:
        raise ValueError("Release/artifact manifest mismatch")
    if approval.manifest_sha256 != digest(manifest.model_dump(mode="json")):
        raise ValueError("Authorization is not bound to this manifest")
    payload = approval.model_dump(mode="json", exclude={"signature"})
    expected = hmac.new(
        secret.encode(),
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, approval.signature):
        raise ValueError("Owner authorization signature mismatch")
    verify_artifacts(root)
    exception = manifest.initial_bootstrap_no_backup
    if exception is not None:
        if (
            manifest.backup is not None
            or exception.release_sha != release_sha
            or manifest.target_fingerprint != INITIAL_TARGET
            or manifest.server_version != "17.12"
            or manifest.postgis_version != "3.3.7"
            or manifest.tls_ca_sha256 != INITIAL_CA
            or approval.owner_approval_reference != INITIAL_APPROVAL
            or now >= INITIAL_DEADLINE
        ):
            raise ValueError("Dated initial-bootstrap owner authorization mismatch")
        # All ordinary manifest/HMAC/checksum checks above still apply. Empty state
        # and actual target identity are rechecked under the deployment lock below.
        return
    evidence = manifest.backup
    if evidence is None:
        raise ValueError("Verified backup and isolated restore evidence are required")
    if evidence.verified_at.tzinfo is None or not timedelta(
        0
    ) <= now - evidence.verified_at < timedelta(hours=24):
        raise ValueError("Backup evidence must be recent")
    for path, expected_hash in (
        (evidence.archive_path, evidence.archive_sha256),
        (evidence.restore_report_path, evidence.restore_report_sha256),
    ):
        resolved = path.resolve()
        if resolved.is_relative_to(root.resolve()) or not resolved.is_file():
            raise ValueError("Backup evidence must exist outside the repository")
        with resolved.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected_hash:
                raise ValueError("Backup evidence checksum mismatch")


def protected_inventory(connection: Connection) -> str:
    # Includes managed/user namespaces, excluding system-created TOAST and allowed version objects.
    rows = connection.execute(
        text(
            "SELECT n.nspname,c.relname,c.relkind::text FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname NOT IN ('adora','information_schema') AND n.nspname NOT LIKE 'pg_%' "
            "AND NOT (n.nspname='public' "
            "AND c.relname IN ('alembic_version','alembic_version_pkc')) "
            "UNION ALL SELECT n.nspname,p.proname,p.proargtypes::text FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE n.nspname NOT IN ('adora','information_schema') AND n.nspname NOT LIKE 'pg_%' "
            "UNION ALL SELECT n.nspname,t.typname,t.typtype::text FROM pg_type t "
            "JOIN pg_namespace n ON n.oid=t.typnamespace "
            "WHERE n.nspname NOT IN ('adora','information_schema') AND n.nspname NOT LIKE 'pg_%' "
            "AND NOT (n.nspname='public' AND t.typname IN ('alembic_version','_alembic_version')) "
            "UNION ALL SELECT n.nspname,'namespace','namespace' FROM pg_namespace n "
            "WHERE n.nspname NOT IN ('adora','information_schema') AND n.nspname NOT LIKE 'pg_%' "
            "ORDER BY 1,2,3"
        )
    ).all()
    return digest([tuple(row) for row in rows])


def execute_bootstrap(
    connection: Connection,
    manifest: Manifest,
    approval: Authorization | None,
    secret: str,
    root: Path,
    release_sha: str,
) -> dict[str, Any]:
    """Caller must provide a clean connection; owns one all-or-nothing transaction."""
    validate_approval(manifest, approval, secret, root, release_sha)
    if connection.in_transaction():
        raise ValueError("Bootstrap requires exclusive transaction ownership")
    transformed = 0

    def adapt(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal transformed
        replacement = adapt_statement(statement)
        if replacement != statement:
            transformed += 1
            if transformed > 1:
                raise ValueError("Unexpected repeated compatibility transformation")
        return replacement, parameters

    with connection.begin():
        connection.execute(text("SET LOCAL statement_timeout='30s'"))
        connection.execute(text("SET LOCAL lock_timeout='3s'"))
        connection.execute(text("SET LOCAL search_path=pg_catalog,public,extensions"))
        if not connection.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": LOCK_ID}):
            raise ValueError("Another bootstrap owns the deployment lock")
        info = inspect_target(connection)
        require_empty(info)
        for key in ("target_fingerprint", "server_version", "postgis_version"):
            if info[key] != getattr(manifest, key):
                raise ValueError("Target identity/version mismatch")
        before = protected_inventory(connection)
        configuration = Config(str(root / "services/api/alembic.ini"))
        scripts = ScriptDirectory.from_config(configuration)
        if len(scripts.get_heads()) != 1 or scripts.get_revision("0002_atelier") is None:
            raise ValueError("Unexpected Alembic head")

        def steps(revision: Any, context: Any) -> Any:
            if revision:
                raise ValueError("Non-base history")
            return scripts._upgrade_revs("0002_atelier", revision)

        event.listen(connection, "before_cursor_execute", adapt, retval=True)
        try:
            with EnvironmentContext(configuration, scripts, fn=steps) as context:
                context.configure(
                    connection=connection,
                    version_table_schema="public",
                    transactional_ddl=True,
                    transaction_per_migration=False,
                )
                context.run_migrations()
            if transformed != 1:
                raise ValueError("Expected exactly one compatibility transformation")
            result = _audit_sync(connection)
            if protected_inventory(connection) != before:
                raise ValueError("Unrelated schema inventory changed; transaction rejected")
        finally:
            event.remove(connection, "before_cursor_execute", adapt)
    outcome = {"revision": result.revision, "table_count": result.table_count, "committed": True}
    if manifest.initial_bootstrap_no_backup is not None:
        outcome.update(backup_performed=False, owner_accepted_no_backup_risk=True)
    return outcome


def cloud_url_allowed(url: URL) -> None:
    if (
        url.drivername != "postgresql+psycopg"
        or url.port not in (None, 5432)
        or not (url.host or "").endswith((".supabase.co", ".pooler.supabase.com"))
        or url.query
    ):
        raise ValueError(
            "Only explicit Supabase direct/Session targets without overrides are supported"
        )
