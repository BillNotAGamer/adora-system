"""Explicit, bounded cloud metadata inspection. No migration imports or write operations."""

import json
import os
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from sqlalchemy.engine import make_url


def inspect_cloud() -> dict[str, object]:
    root = Path(__file__).resolve().parents[3]
    value = os.environ.get("SUPABASE_DATABASE_URL") or dotenv_values(root / ".env").get(
        "SUPABASE_DATABASE_URL"
    )
    if not value:
        return {"configured": False}
    result: dict[str, object] = {"configured": True}
    try:
        url = make_url(value)
        mode = "session" if (url.host or "").endswith(".pooler.supabase.com") else "direct"
        result.update(mode=mode, port=url.port or 5432, driver="psycopg3")
        if not (url.host or "").endswith((".supabase.co", ".supabase.com")):
            return {"configured": True, "status": "rejected_host"}
        if (url.port or 5432) != 5432:
            return {"configured": True, "status": "rejected_non_session_port"}
        if url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
            return {"configured": True, "status": "rejected_driver"}
        with psycopg.connect(
            host=url.host,
            port=url.port or 5432,
            dbname=url.database,
            user=url.username,
            password=url.password,
            connect_timeout=5,
            sslmode="require",
            autocommit=False,
        ) as connection:
            connection.read_only = True
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute("SET LOCAL statement_timeout = '5s'")
                cursor.execute("SET LOCAL lock_timeout = '2s'")
                cursor.execute(
                    "SELECT current_setting('server_version'), "
                    "current_setting('search_path'), "
                    "current_setting('transaction_read_only')"
                )
                row = cursor.fetchone()
                result["server"] = row
                cursor.execute(
                    "SELECT e.extversion, n.nspname FROM pg_extension e "
                    "JOIN pg_namespace n ON n.oid=e.extnamespace "
                    "WHERE e.extname='postgis'"
                )
                result["postgis"] = cursor.fetchone()
                cursor.execute(
                    "SELECT to_regtype('extensions.geography') IS NOT NULL, "
                    "to_regnamespace('adora') IS NOT NULL, "
                    "has_database_privilege(current_database(),'CREATE')"
                )
                result["capabilities"] = cursor.fetchone()
            connection.rollback()
        result["status"] = "readonly_success"
        return result
    except Exception as error:
        # Exception text/tracebacks may contain libpq credentials or connection metadata.
        message = str(error).lower()
        category = "connection_failure"
        for needle, label in (
            ("tenant or user not found", "pooler_tenant_or_user"),
            ("unsupported startup parameter", "pooler_startup_parameter"),
            ("ssl", "tls"),
            ("password authentication", "authentication"),
            ("translate host", "dns_resolution"),
            ("resolve host", "dns_resolution"),
            ("getaddrinfo", "dns_resolution"),
            ("no such host", "dns_resolution"),
            ("name resolution", "dns_resolution"),
            ("network is unreachable", "network_routing"),
            ("timeout", "timeout"),
            ("refused", "connection_refused"),
        ):
            if needle in message:
                category = label
                break
        result.update(status="failed", error_type=type(error).__name__, category=category)
        return result


if __name__ == "__main__":
    print(json.dumps(inspect_cloud()))
