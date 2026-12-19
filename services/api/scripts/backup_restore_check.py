"""Back up the ADORA database and prove the copy can be restored.

Needs only Docker: the PostgreSQL client tools come from the image the project already uses.
Connection strings are read from named environment variables and are never printed or passed on a
command line.

    python scripts/backup_restore_check.py backup --env-var DATABASE_URL --output-dir D:/backups
    python scripts/backup_restore_check.py verify --dump D:/backups/adora-....dump

`backup` only reads the source. `verify` restores into a throw-away local container that has no
published port, compares every table with the manifest written by `backup`, then deletes it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

IMAGE = "postgis/postgis:18-3.6"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DATABASE = "restore_check"
# Extensions the schema may rely on; hosted-platform extensions are not part of the backup.
EXTENSIONS = ("btree_gist", "citext", "pg_trgm", "pgcrypto", "postgis", "unaccent", "uuid-ossp")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class CheckFailed(RuntimeError):
    pass


def _docker(
    *args: str, env: dict[str, str] | None = None, **kwargs: object
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(  # type: ignore[call-overload,no-any-return]
        ["docker", *args], env={**os.environ, **(env or {})}, check=False, **kwargs
    )


def _libpq(variable: str) -> dict[str, str]:
    raw = os.environ.get(variable, "").strip()
    if not raw:
        raise CheckFailed(f"{variable} is not set in this shell")
    url = make_url(raw)
    if not (url.host and url.database and url.username):
        raise CheckFailed(f"{variable} is not a complete PostgreSQL URL")
    remote = url.host not in LOOPBACK
    return {
        "PGHOST": url.host,
        "PGPORT": str(url.port or 5432),
        "PGDATABASE": url.database,
        "PGUSER": url.username,
        "PGPASSWORD": str(url.password or ""),
        "PGSSLMODE": str(url.query.get("sslmode") or ("require" if remote else "prefer")),
    }


def _measure(connection: psycopg.Connection[tuple[object, ...]]) -> dict[str, object]:
    """Row count and an order-independent content fingerprint for every application table."""
    revision = connection.execute("SELECT version_num FROM public.alembic_version").fetchone()
    names = connection.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'adora' ORDER BY tablename"
    ).fetchall()
    tables: dict[str, dict[str, object]] = {}
    for (name,) in names:
        row = connection.execute(
            sql.SQL(
                "SELECT count(*), coalesce(sum(hashtextextended(t::text, 0)::numeric), 0)::text "
                "FROM {} AS t"
            ).format(sql.Identifier("adora", str(name)))
        ).fetchone()
        assert row is not None
        tables[str(name)] = {"rows": row[0], "fingerprint": row[1]}
    extensions = connection.execute(
        "SELECT extname, nspname FROM pg_extension e JOIN pg_namespace n ON n.oid = extnamespace "
        "WHERE extname = ANY(%s) ORDER BY extname",
        (list(EXTENSIONS),),
    ).fetchall()
    return {
        "revision": revision[0] if revision else None,
        "extensions": {str(name): str(schema) for name, schema in extensions},
        "tables": tables,
    }


def _connect(values: dict[str, str]) -> psycopg.Connection[tuple[object, ...]]:
    connection = psycopg.connect(
        host=values["PGHOST"],
        port=int(values["PGPORT"]),
        dbname=values["PGDATABASE"],
        user=values["PGUSER"],
        password=values["PGPASSWORD"],
        sslmode=values["PGSSLMODE"],
        connect_timeout=15,
    )
    # The text form of a row must not depend on either server's defaults.
    for statement in (
        "SET TIME ZONE 'UTC'",
        "SET datestyle TO ISO",
        "SET extra_float_digits TO 1",
        "SET bytea_output TO hex",
        "SET search_path TO public, extensions",
    ):
        connection.execute(statement)
    connection.commit()
    return connection


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def backup(variable: str, output_dir: Path) -> Path:
    output_dir = output_dir.resolve()
    if output_dir.is_relative_to(REPOSITORY_ROOT):
        raise CheckFailed("Store backups outside the Git repository: they contain customer data")
    output_dir.mkdir(parents=True, exist_ok=True)
    source = _libpq(variable)
    stem = f"adora-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    dump = output_dir / f"{stem}.dump"
    with _connect(source) as connection:
        # One exported snapshot, so the manifest describes exactly the rows in the dump.
        connection.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        exported = connection.execute("SELECT pg_export_snapshot()").fetchone()
        assert exported is not None
        inside = dict(source)
        if inside["PGHOST"] in LOOPBACK:
            inside["PGHOST"] = "host.docker.internal"
        passed = [item for name in inside for item in ("-e", name)]
        with dump.open("xb") as stream:
            result = _docker(
                "run", "--rm", "--add-host", "host.docker.internal:host-gateway", *passed, IMAGE,
                "pg_dump", "--format=custom", "--no-owner", "--no-privileges",
                # Everything ADORA owns, including functions and triggers. The one-row revision
                # table lives in `public`, so the manifest carries its value instead.
                "--schema=adora",
                f"--snapshot={exported[0]}",
                env=inside, stdout=stream,
            )  # fmt: skip
        if result.returncode:
            dump.unlink(missing_ok=True)
            raise CheckFailed("pg_dump failed; nothing was kept")
        measured = _measure(connection)
        connection.execute("ROLLBACK")
    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "dump": dump.name,
        "sha256": _digest(dump),
        "bytes": dump.stat().st_size,
        **measured,
    }
    dump.with_suffix(".json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Backup written: {dump} ({manifest['bytes']} bytes, revision {manifest['revision']})")
    print("It contains customer data: keep it on an encrypted disk and never share or commit it.")
    return dump


def verify(dump: Path) -> None:
    dump = dump.resolve(strict=True)
    manifest = json.loads(dump.with_suffix(".json").read_text(encoding="utf-8"))
    if _digest(dump) != manifest["sha256"]:
        raise CheckFailed("The dump does not match its manifest checksum")
    name = f"adora-restore-check-{secrets.token_hex(4)}"
    started = _docker(
        "run", "-d", "--rm", "--name", name, "-e", "POSTGRES_PASSWORD",
        "--network", "none", IMAGE,
        env={"POSTGRES_PASSWORD": secrets.token_hex(16)}, stdout=subprocess.DEVNULL,
    )  # fmt: skip
    if started.returncode:
        raise CheckFailed("Could not start the temporary PostgreSQL container")

    def psql(statement: str, database: str = DATABASE) -> str:
        done = _docker(
            "exec", name, "psql", "-U", "postgres", "-d", database, "-v",
            "ON_ERROR_STOP=1", "-X", "-q", "-A", "-t", "-c", statement,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )  # fmt: skip
        if done.returncode:
            raise CheckFailed(done.stderr.decode("utf-8", "replace").strip()[:400])
        return str(done.stdout.decode("utf-8").strip())

    try:
        # The image restarts once while initialising; wait until PostGIS answers twice.
        ready = 0
        for _ in range(90):
            try:
                psql("SELECT postgis_version()", "postgres")
                ready += 1
            except CheckFailed:
                ready = 0
            if ready >= 2:
                break
            time.sleep(1)
        else:
            raise CheckFailed("The temporary PostgreSQL container did not become ready")
        psql(f"CREATE DATABASE {DATABASE} TEMPLATE template0", "postgres")
        for extension, schema in manifest["extensions"].items():
            if extension not in EXTENSIONS or not re.fullmatch(r"[a-z_]{2,40}", schema):
                raise CheckFailed("The manifest lists an unexpected extension")
            psql(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            psql(f'CREATE EXTENSION "{extension}" WITH SCHEMA "{schema}"')
        with dump.open("rb") as stream:
            restored = _docker(
                "exec", "-i", name, "pg_restore", "-U", "postgres", "-d", DATABASE,
                "--no-owner", "--no-privileges", "--exit-on-error",
                stdin=stream, stderr=subprocess.PIPE,
            )  # fmt: skip
        if restored.returncode:
            raise CheckFailed(restored.stderr.decode("utf-8", "replace").strip()[-600:])
        settings = (
            "SET TIME ZONE 'UTC'; SET datestyle TO ISO; SET extra_float_digits TO 1; "
            "SET bytea_output TO hex; SET search_path TO public, extensions; "
        )
        present = psql("SELECT tablename FROM pg_tables WHERE schemaname='adora' ORDER BY 1")
        if present.split() != sorted(manifest["tables"]):
            raise CheckFailed("The restored table list differs from the manifest")
        wrong = []
        for table, expected in manifest["tables"].items():
            found = psql(
                settings + "SELECT count(*) || '|' || "
                "coalesce(sum(hashtextextended(t::text, 0)::numeric), 0)::text "
                f'FROM adora."{table}" AS t'
            )
            if found != f"{expected['rows']}|{expected['fingerprint']}":
                wrong.append(table)
        if wrong:
            raise CheckFailed("Content differs after restore: " + ", ".join(wrong))
        rows = sum(int(item["rows"]) for item in manifest["tables"].values())
        print(
            f"RESTORE VERIFIED: {len(manifest['tables'])} tables, {rows} rows, "
            f"revision {manifest['revision']}"
        )
    finally:
        _docker("rm", "-f", name, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("backup")
    create.add_argument("--env-var", default="DATABASE_URL")
    create.add_argument("--output-dir", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("--dump", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            backup(args.env_var, args.output_dir)
        else:
            verify(args.dump)
    except CheckFailed as exc:
        raise SystemExit(f"FAILED: {exc}") from None
    except psycopg.Error as exc:
        # Driver messages can repeat connection details.
        raise SystemExit(f"FAILED: database error ({type(exc).__name__})") from None


if __name__ == "__main__":
    sys.exit(main())
