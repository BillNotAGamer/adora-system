"""Attest only the ephemeral database declared by this repository's hosted CI job.

Does not create databases. Never run as a local/cloud provisioning utility.
"""

import os
import secrets
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url


def main() -> None:
    if os.getenv("GITHUB_ACTIONS") != "true" or not os.getenv("GITHUB_ENV"):
        raise ValueError("Only explicitly invoked hosted CI service attestation is supported")
    url = make_url(os.environ["DATABASE_URL"])
    if (
        url.drivername != "postgresql+psycopg"
        or url.host != "127.0.0.1"
        or url.port != 5432
        or url.database != "adora_pe01_ci"
        or url.query
    ):
        raise ValueError("CI attestation requires the workflow-owned loopback service")
    token = secrets.token_hex(16)
    with psycopg.connect(
        host=url.host,
        port=url.port,
        dbname=url.database,
        user=url.username,
        password=url.password,
        connect_timeout=3,
    ) as connection, connection.cursor() as cursor:
        cursor.execute(
            sql.SQL("COMMENT ON DATABASE {} IS {}").format(
                sql.Identifier(url.database),
                sql.Literal(f"adora-pe01-disposable:{token}"),
            )
        )
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as output:
        output.write(f"ADORA_DISPOSABLE_TOKEN={token}\n")
    print("Attested the workflow-owned disposable PostgreSQL service")


if __name__ == "__main__":
    main()
