"""Mock-only cloud safety tests. Never contact Supabase or read owner credentials."""

from typing import Any

import pytest

from scripts import supabase_readonly_preflight as preflight


@pytest.mark.parametrize("port", [6543, 6432])
def test_transaction_and_unknown_pooler_ports_rejected(
    monkeypatch: pytest.MonkeyPatch, port: int
) -> None:
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        f"postgresql://example:placeholder@region.pooler.supabase.com:{port}/postgres",
    )
    monkeypatch.setattr(preflight.psycopg, "connect", lambda **kw: pytest.fail("Must not connect"))
    assert preflight.inspect_cloud()["status"] == "rejected_non_session_port"


def test_preflight_has_explicit_readonly_bounded_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        "postgresql://example:placeholder@region.pooler.supabase.com:5432/postgres",
    )
    statements: list[str] = []
    options: dict[str, Any] = {}

    class Cursor:
        def __enter__(self) -> "Cursor":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def execute(self, sql: str) -> None:
            statements.append(sql)

        def fetchone(self) -> tuple[str, ...]:
            return ("TEST ONLY",)

    class Connection:
        read_only = False
        rolled_back = False

        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def cursor(self) -> Cursor:
            return Cursor()

        def rollback(self) -> None:
            self.rolled_back = True

    connection = Connection()

    def connect(**kwargs: Any) -> Connection:
        options.update(kwargs)
        return connection

    monkeypatch.setattr(preflight.psycopg, "connect", connect)
    result = preflight.inspect_cloud()
    assert result["status"] == "readonly_success"
    assert connection.read_only and connection.rolled_back
    assert options["sslmode"] == "require" and options["connect_timeout"] == 5
    assert options["autocommit"] is False
    assert statements[:3] == [
        "SET TRANSACTION READ ONLY",
        "SET LOCAL statement_timeout = '5s'",
        "SET LOCAL lock_timeout = '2s'",
    ]
    assert all(statement.startswith("SELECT ") for statement in statements[3:])


def test_preflight_error_never_emits_connection_details(monkeypatch: pytest.MonkeyPatch) -> None:
    marker = "test-private-marker"
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        f"postgresql://example:{marker}@region.pooler.supabase.com:5432/postgres",
    )

    def fail(**kwargs: Any) -> None:
        raise RuntimeError(f"password authentication failed: {marker}")

    monkeypatch.setattr(preflight.psycopg, "connect", fail)
    result = preflight.inspect_cloud()
    assert result["status"] == "failed" and result["category"] == "authentication"
    assert marker not in str(result)


@pytest.mark.parametrize(
    "message",
    [
        "failed to resolve host private-marker: no addresses",
        "getaddrinfo failed: private-marker",
        "No such host: private-marker",
    ],
)
def test_dns_failures_are_classified_without_identifiers(
    monkeypatch: pytest.MonkeyPatch,
    message: str,
) -> None:
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        "postgresql://example:placeholder@region.pooler.supabase.com:5432/postgres",
    )

    def fail(**kwargs: Any) -> None:
        raise preflight.psycopg.OperationalError(message)

    monkeypatch.setattr(preflight.psycopg, "connect", fail)
    result = preflight.inspect_cloud()
    assert result["category"] == "dns_resolution"
    assert "private-marker" not in str(result)
