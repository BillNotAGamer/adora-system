"""Controlled cloud database migration engine (0002_atelier -> 0011_survey_discovery_ai).

Preserves the historical PE-01 `cloud_bootstrap.py` (`base -> 0002_atelier`) untouched while
providing a fail-closed, auditable upgrade path for managed PostgreSQL/PostGIS deployments
(such as Supabase PostgreSQL 17.12 + PostGIS 3.3.7 in schema `extensions`).

Safety invariants:
- Never uses `alembic stamp head` to bypass missing migrations.
- Verifies exact linear Alembic ancestry before any DDL runs.
- Enforces TLS (`require` / `verify-ca` / `verify-full`) and rejects Transaction Pooler `:6543`
  for cloud apply targets.
- Requires recent (<24h) backup archive + isolated restore verification evidence outside Git
  for non-local cloud upgrades.
- Acquires a PostgreSQL transactional advisory lock (`pg_try_advisory_xact_lock`) and executes
  post-upgrade `_audit_sync` before committing.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, event, text
from sqlalchemy.engine import URL

from app.domain import models as _adora_models  # noqa: F401
from app.infrastructure.baseline_compatibility import adapt_statement
from app.infrastructure.schema_audit import _audit_sync

EXPECTED_CLOUD_HEAD = "0011_survey_discovery_ai"
UPGRADE_LOCK_ID = 7549210831711
EXPECTED_TABLE_COUNT = 55
EXPECTED_COLUMN_COUNT = 662
ALLOWED_TLS_MODES = frozenset({"require", "verify-ca", "verify-full"})


class UpgradeBackupEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    archive_path: Path
    archive_sha256: str
    restore_report_path: Path
    restore_report_sha256: str
    restored_on_disposable: Literal[True]
    verified_at: datetime


class CloudTargetInspection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    server_version: str
    postgis_version: str | None
    postgis_namespace: str | None
    search_path: str
    alembic_revisions: list[str]
    adora_exists: bool
    adora_table_count: int
    adora_column_count: int
    total_adora_rows: int
    rls_enabled_count: int
    rls_disabled_count: int
    public_alembic_anon_or_auth_grants: list[str]
    adora_anon_or_auth_usage: bool
    target_fingerprint: str


def validate_cloud_migration_url(url: URL, *, allow_local_rehearsal: bool = False) -> None:
    """Validate PostgreSQL connection URL for controlled cloud migration execution."""
    if url.drivername not in {"postgresql+psycopg", "postgresql"}:
        raise ValueError("Cloud migration requires PostgreSQL psycopg driver")
    host = (url.host or "").lower()
    if not host:
        raise ValueError("Database host is required")
    port = url.port or 5432
    query = dict(url.query)
    if "host" in query or "hostaddr" in query:
        raise ValueError("Query host/hostaddr overrides are forbidden")

    is_loopback = host in {"127.0.0.1", "localhost", "::1"}
    if allow_local_rehearsal:
        if not is_loopback:
            raise ValueError("Local rehearsal mode only permits loopback targets")
        return

    if is_loopback:
        raise ValueError("Cloud migration target must not be loopback; use rehearse-local mode")
    if port == 6543:
        raise ValueError(
            "Supabase Transaction Pooler (:6543) is incompatible with Alembic DDL; "
            "use Session Pooler (:5432) or direct PostgreSQL (:5432)"
        )
    if port != 5432:
        raise ValueError(f"Unexpected cloud PostgreSQL migration port: {port}")
    sslmode = str(query.get("sslmode") or "").lower()
    if sslmode not in ALLOWED_TLS_MODES:
        raise ValueError(
            "Cloud migration requires explicit TLS sslmode "
            "in {'require', 'verify-ca', 'verify-full'}"
        )


def verify_migration_ancestry(
    repo_root: Path,
    *,
    from_revision: str,
    to_revision: str = EXPECTED_CLOUD_HEAD,
) -> list[str]:
    """Verify an unbroken linear Alembic revision chain from `from_revision` to `to_revision`."""
    cfg = Config(str(repo_root / "services/api/alembic.ini"))
    cfg.set_main_option("script_location", str(repo_root / "services/api/alembic"))
    scripts = ScriptDirectory.from_config(cfg)
    heads = scripts.get_heads()
    if heads != [to_revision]:
        raise ValueError(f"Expected single Alembic head {to_revision}, found {heads}")
    revs = list(scripts.iterate_revisions(to_revision, from_revision))
    ordered = [r.revision for r in reversed(revs)]
    if not ordered:
        raise ValueError(f"No migration path from {from_revision} to {to_revision}")
    if ordered[-1] != to_revision:
        raise ValueError("Migration ancestry does not terminate at expected head")
    return ordered


def verify_backup_evidence(evidence: UpgradeBackupEvidence, repo_root: Path) -> None:
    """Confirm recent (<24h) backup archive + isolated restore report exist outside Git."""
    now = datetime.now(UTC)
    if evidence.verified_at.tzinfo is None:
        raise ValueError("Backup verification timestamp must be timezone-aware")
    age = now - evidence.verified_at
    if age < timedelta(0) or age >= timedelta(hours=24):
        raise ValueError("Backup verification evidence must be less than 24 hours old")

    resolved_repo = repo_root.resolve()
    for file_path, expected_sha in (
        (evidence.archive_path, evidence.archive_sha256),
        (evidence.restore_report_path, evidence.restore_report_sha256),
    ):
        resolved = file_path.resolve()
        if resolved == resolved_repo or resolved.is_relative_to(resolved_repo):
            raise ValueError("Backup archive and restore report must reside outside Git")
        if not resolved.is_file():
            raise ValueError(f"Backup evidence file not found: {resolved.name}")
        with resolved.open("rb") as fh:
            actual_sha = hashlib.file_digest(fh, "sha256").hexdigest()
        if actual_sha != expected_sha.lower():
            raise ValueError(f"Backup evidence SHA-256 mismatch for {resolved.name}")


def inspect_cloud_target(connection: Connection) -> CloudTargetInspection:
    """Perform a read-only inspection of schema, PostGIS, rows, RLS, and role grants."""
    url = connection.engine.url
    db_name, current_user = connection.execute(
        text("SELECT current_database(), current_user")
    ).one()
    fingerprint = hashlib.sha256(
        json.dumps([url.host, url.port or 5432, db_name, current_user]).encode()
    ).hexdigest()

    server_version = str(connection.scalar(text("SELECT current_setting('server_version')")))
    search_path = str(connection.scalar(text("SHOW search_path")))
    ext = connection.execute(
        text(
            "SELECT e.extversion, n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace WHERE e.extname = 'postgis'"
        )
    ).one_or_none()
    postgis_version = str(ext[0]) if ext else None
    postgis_namespace = str(ext[1]) if ext else None

    adora_exists = bool(connection.scalar(text("SELECT to_regnamespace('adora') IS NOT NULL")))
    has_alembic = bool(
        connection.scalar(text("SELECT to_regclass('public.alembic_version') IS NOT NULL"))
    )
    revisions = (
        [
            str(r[0])
            for r in connection.execute(
                text("SELECT version_num FROM public.alembic_version")
            ).all()
        ]
        if has_alembic
        else []
    )

    tables = [
        str(r[0])
        for r in connection.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'adora' AND table_type = 'BASE TABLE' "
                "ORDER BY table_name"
            )
        ).all()
    ]
    col_count = int(
        connection.scalar(
            text("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'adora'")
        )
        or 0
    )

    total_rows = 0
    for tbl in tables:
        safe_tbl = tbl.replace('"', '""')
        total_rows += int(connection.scalar(text(f'SELECT count(*) FROM adora."{safe_tbl}"')) or 0)

    rls_rows = connection.execute(
        text(
            "SELECT c.relrowsecurity FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'adora' AND c.relkind = 'r'"
        )
    ).all()
    rls_enabled = sum(1 for r in rls_rows if bool(r[0]))
    rls_disabled = sum(1 for r in rls_rows if not bool(r[0]))

    alembic_grants = (
        [
            f"{r[0]}:{r[1]}"
            for r in connection.execute(
                text(
                    "SELECT grantee, privilege_type FROM information_schema.role_table_grants "
                    "WHERE table_schema = 'public' AND table_name = 'alembic_version' "
                    "AND grantee IN ('anon', 'authenticated', 'PUBLIC') "
                    "ORDER BY grantee, privilege_type"
                )
            ).all()
        ]
        if has_alembic
        else []
    )

    adora_exposed = False
    if adora_exists:
        for role_name in ("anon", "authenticated"):
            role_exists = bool(
                connection.scalar(
                    text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role_name}
                )
            )
            if role_exists and bool(
                connection.scalar(
                    text("SELECT has_schema_privilege(:r, 'adora', 'USAGE')"),
                    {"r": role_name},
                )
            ):
                adora_exposed = True

    return CloudTargetInspection(
        server_version=server_version,
        postgis_version=postgis_version,
        postgis_namespace=postgis_namespace,
        search_path=search_path,
        alembic_revisions=revisions,
        adora_exists=adora_exists,
        adora_table_count=len(tables),
        adora_column_count=col_count,
        total_adora_rows=total_rows,
        rls_enabled_count=rls_enabled,
        rls_disabled_count=rls_disabled,
        public_alembic_anon_or_auth_grants=alembic_grants,
        adora_anon_or_auth_usage=adora_exposed,
        target_fingerprint=fingerprint,
    )


def execute_controlled_upgrade(
    connection: Connection,
    *,
    repo_root: Path,
    expected_from_revision: str = "0002_atelier",
    target_revision: str = EXPECTED_CLOUD_HEAD,
    backup_evidence: UpgradeBackupEvidence | None = None,
    allow_local_rehearsal: bool = False,
) -> dict[str, Any]:
    """Execute a transactional Alembic upgrade with advisory lock and post-upgrade schema audit."""
    validate_cloud_migration_url(connection.engine.url, allow_local_rehearsal=allow_local_rehearsal)
    if not allow_local_rehearsal:
        if backup_evidence is None:
            raise ValueError("Verified backup and restore evidence is required for cloud upgrades")
        verify_backup_evidence(backup_evidence, repo_root)

    planned_chain = verify_migration_ancestry(
        repo_root, from_revision=expected_from_revision, to_revision=target_revision
    )
    if connection.in_transaction():
        raise ValueError("Controlled upgrade requires exclusive transaction ownership")

    def adapt(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        return adapt_statement(statement), parameters

    with connection.begin():
        connection.execute(text("SET LOCAL statement_timeout = '120s'"))
        connection.execute(text("SET LOCAL lock_timeout = '10s'"))
        connection.execute(text("SET LOCAL search_path = pg_catalog, public, extensions"))

        locked = bool(
            connection.scalar(
                text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": UPGRADE_LOCK_ID}
            )
        )
        if not locked:
            raise ValueError("Another migration process holds the ADORA upgrade lock")

        before = inspect_cloud_target(connection)
        if before.postgis_version is None:
            raise ValueError("PostGIS extension is required prior to upgrade")
        if before.alembic_revisions != [expected_from_revision]:
            raise ValueError(
                f"Expected current revision [{expected_from_revision}], "
                f"found {before.alembic_revisions}"
            )

        cfg = Config(str(repo_root / "services/api/alembic.ini"))
        cfg.set_main_option("script_location", str(repo_root / "services/api/alembic"))
        scripts = ScriptDirectory.from_config(cfg)

        def upgrade_steps(rev: Any, context: Any) -> Any:
            return scripts._upgrade_revs(target_revision, rev)

        event.listen(connection, "before_cursor_execute", adapt, retval=True)
        try:
            with EnvironmentContext(cfg, scripts, fn=upgrade_steps) as env_ctx:
                env_ctx.configure(
                    connection=connection,
                    version_table_schema="public",
                    transactional_ddl=True,
                )
                with env_ctx.begin_transaction():
                    env_ctx.run_migrations()
        finally:
            event.remove(connection, "before_cursor_execute", adapt)

        # Verify ORM / schema parity inside the exact same transaction before commit!
        _audit_sync(connection, expected_revision=target_revision)
        after = inspect_cloud_target(connection)
        if after.alembic_revisions != [target_revision]:
            raise ValueError(
                f"Post-upgrade revision mismatch: expected [{target_revision}], "
                f"got {after.alembic_revisions}"
            )
        if (
            after.adora_table_count != EXPECTED_TABLE_COUNT
            or after.adora_column_count != EXPECTED_COLUMN_COUNT
        ):
            raise ValueError(
                f"Post-upgrade schema count mismatch: {after.adora_table_count} tables / "
                f"{after.adora_column_count} columns"
            )

    return {
        "committed": True,
        "from_revision": expected_from_revision,
        "to_revision": target_revision,
        "applied_revisions": planned_chain,
        "before_tables": before.adora_table_count,
        "before_columns": before.adora_column_count,
        "after_tables": after.adora_table_count,
        "after_columns": after.adora_column_count,
        "postgis_version": after.postgis_version,
        "postgis_namespace": after.postgis_namespace,
        "schema_audit": "passed",
    }


def sanitize_url_for_log(raw_url: str) -> str:
    """Return scheme://host:port/database without exposing credentials."""
    parsed = urlparse(raw_url)
    host = parsed.hostname or "unknown"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}{parsed.path}"
