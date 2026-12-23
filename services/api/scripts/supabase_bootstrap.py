"""Dedicated cloud bootstrap. Default plan is read-only. Gate B approval is separate."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "services/api"))
from app.infrastructure.cloud_bootstrap import (  # noqa: E402
    Authorization,
    Manifest,
    cloud_url_allowed,
    execute_bootstrap,
    plan,
    validate_approval,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["plan", "apply"], default="plan")
    parser.add_argument("--connection", choices=["session", "direct"], default="session")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument(
        "--ca-file", type=Path, help="Owner-verified TLS CA, never disable verify-full"
    )
    args = parser.parse_args()
    try:
        release = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        manifest = None
        approval = None
        secret = os.getenv("ADORA_CLOUD_APPROVAL_SECRET", "")
        ca_hash = None
        if args.ca_file is not None:
            with args.ca_file.open("rb") as source:
                ca_hash = hashlib.file_digest(source, "sha256").hexdigest()
        if args.mode == "apply":
            if args.manifest is None or args.authorization is None:
                raise ValueError("manifest_and_separate_approval_required")
            if subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True
            ).strip():
                raise ValueError("tracked_release_must_be_clean")
            manifest = Manifest.model_validate_json(args.manifest.read_text(encoding="utf-8"))
            approval = Authorization.model_validate_json(
                args.authorization.read_text(encoding="utf-8")
            )
            validate_approval(manifest, approval, secret, ROOT, release)
            if manifest.tls_ca_sha256 != ca_hash:
                raise ValueError("approved_tls_ca_mismatch")
        key = (
            "SUPABASE_DATABASE_URL"
            if args.connection == "session"
            else "SUPABASE_MIGRATION_DATABASE_URL"
        )
        value = os.getenv(key) or dotenv_values(ROOT / ".env").get(key)
        if not value:
            raise ValueError("explicit_owner_connection_not_configured")
        url = make_url(value)
        if url.drivername in ("postgres", "postgresql"):
            # Owner-supplied libpq URI; explicitly pin Psycopg 3 without editing .env.
            url = url.set(drivername="postgresql+psycopg")
        cloud_url_allowed(url)
        mode = "session" if (url.host or "").endswith(".pooler.supabase.com") else "direct"
        if mode != args.connection:
            raise ValueError("connection_method_mismatch")
        # Production apply demands validated certificate trust, not encryption alone.
        tls = (
            {"sslmode": "require"}
            if args.mode == "plan" and args.ca_file is None
            else {
                "sslmode": "verify-full",
                "sslrootcert": str(args.ca_file.resolve()) if args.ca_file else "system",
            }
        )
        engine = create_engine(
            url,
            hide_parameters=True,
            connect_args={
                **tls,
                "connect_timeout": 5,
            },
        )
        try:
            with engine.connect() as connection:
                if args.mode == "plan":
                    with connection.begin():
                        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                        connection.exec_driver_sql("SET LOCAL statement_timeout='5s'")
                        connection.exec_driver_sql("SET LOCAL lock_timeout='2s'")
                        result = (
                            plan(connection, ROOT, release)
                            .model_copy(update={"tls_ca_sha256": ca_hash})
                            .model_dump(mode="json")
                        )
                else:
                    assert manifest is not None
                    result = execute_bootstrap(
                        connection, manifest, approval, secret, ROOT, release
                    )
            print(
                json.dumps(
                    {
                        "status": "planned" if args.mode == "plan" else "applied",
                        "connection": mode,
                        "result": result,
                    }
                )
            )
        finally:
            engine.dispose()
    except Exception as error:
        # Never echo DB exceptions, input DTO errors, URLs or credential-bearing config.
        print(json.dumps({"status": "blocked", "error_class": type(error).__name__}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
