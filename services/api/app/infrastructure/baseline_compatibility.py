"""Versioned, opt-in execution adapter; immutable baseline artifacts stay unchanged."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, event, text

from app.infrastructure.database_safety import attest_disposable, validate_local_target

PROFILE = "postgis_extensions_v1"
BASELINE_SQL = "infrastructure/db/sql/0001_adora_baseline.sql"
BASELINE_RUNNER = "services/api/alembic/versions/0001_adora_baseline.py"
BASELINE_CHECKSUMS = {
    BASELINE_SQL: "b28d2c1877dc88adef6b04c1e424ef324308897ca5a1aba1b92c6254a7f56fe9",
    BASELINE_RUNNER: "6dd49c8b2f6d8d6ed0eff2f5acbb71de80135ca181482da3145d8afbbffc22b3",
}
ORIGINAL_SEARCH_PATH = "SET search_path TO adora, public"
ADAPTED_SEARCH_PATH = "SET search_path TO adora, public, extensions"


def verify_baseline(root: Path) -> None:
    """Accept only known artifacts, normalizing Git's Windows CRLF checkout convention."""
    for relative, expected in BASELINE_CHECKSUMS.items():
        canonical = (root / relative).read_bytes().replace(b"\r\n", b"\n")
        if sha256(canonical).hexdigest() != expected:
            raise ValueError("Immutable baseline checksum mismatch; compatibility denied")


def adapt_statement(statement: str) -> str:
    """One exact statement substitution, never a substring or general SQL rewrite."""
    return ADAPTED_SEARCH_PATH if statement == ORIGINAL_SEARCH_PATH else statement


@contextmanager
def baseline_compatibility(
    connection: Connection,
    root: Path,
    profile: str | None,
) -> Iterator[None]:
    if profile is None:
        yield
        return
    if profile != PROFILE:
        raise ValueError("Unknown baseline compatibility profile")
    validate_local_target(connection.engine.url.render_as_string(hide_password=False))
    attest_disposable(connection)
    verify_baseline(root)
    namespace = connection.scalar(
        text(
            "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace "
            "WHERE e.extname='postgis'"
        )
    )
    if namespace != "extensions":
        raise ValueError("Compatibility profile requires pre-existing PostGIS in extensions")
    transformed = 0

    def before_execute(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        execution_context: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal transformed
        adapted = adapt_statement(statement)
        if adapted != statement:
            transformed += 1
            if transformed > 1:
                raise ValueError("Unexpected repeated baseline search-path statement")
        return adapted, parameters

    event.listen(connection, "before_cursor_execute", before_execute, retval=True)
    try:
        yield
        if transformed != 1:
            raise ValueError("Expected baseline compatibility statement was not executed")
    finally:
        event.remove(connection, "before_cursor_execute", before_execute)
