"""Fail-closed PE-01 migration/test target attestation. Never accepts cloud URLs."""

import os
import re

from sqlalchemy import Connection, text
from sqlalchemy.engine import make_url


def validate_local_target(value: str) -> None:
    try:
        url = make_url(value)
        valid = (
            url.drivername == "postgresql+psycopg"
            and url.host in {"127.0.0.1", "::1"}
            and bool(re.fullmatch(r"adora_pe01_[a-z0-9_]+", url.database or ""))
            and not url.query
        )
    except Exception:
        valid = False
    if not valid:
        raise ValueError("Migration target is not an explicit loopback PE-01 disposable database")


def attest_disposable(connection: Connection) -> None:
    token = os.environ.get("ADORA_DISPOSABLE_TOKEN", "")
    if not re.fullmatch(r"[a-f0-9]{32,64}", token):
        raise ValueError("A task-owned disposable database attestation token is required")
    marker = connection.scalar(
        text(
            "SELECT shobj_description(oid, 'pg_database') FROM pg_database "
            "WHERE datname = current_database()"
        )
    )
    if marker != f"adora-pe01-disposable:{token}":
        raise ValueError("Disposable database attestation does not match; no DDL permitted")


SPATIAL_CONNECT_ARGS = {"options": "-c search_path=pg_catalog,public,extensions"}
