"""Operator CLI for controlled Supabase schema inspection, planning, and upgrade.

Usage:
  # Read-only inspection (safe, zero mutations)
  python scripts/supabase_upgrade.py --mode inspect

  # Plan upgrade 0002_atelier -> 0011_survey_discovery_ai (read-only)
  python scripts/supabase_upgrade.py --mode plan

  # Apply controlled upgrade (requires explicit owner approval + verified backup manifest)
  python scripts/supabase_upgrade.py --mode apply \\
      --backup-manifest /path/outside/repo/backup-manifest.json \\
      --i-confirm-owner-approval
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.infrastructure.cloud_migration import (  # noqa: E402
    EXPECTED_CLOUD_HEAD,
    UpgradeBackupEvidence,
    execute_controlled_upgrade,
    inspect_cloud_target,
    sanitize_url_for_log,
    validate_cloud_migration_url,
    verify_migration_ancestry,
)


def _normalize_psycopg_url(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def main() -> int:
    parser = argparse.ArgumentParser(description="ADORA Controlled Supabase Schema Upgrade CLI")
    parser.add_argument(
        "--mode",
        choices=("inspect", "plan", "apply", "rehearse-local"),
        default="inspect",
    )
    parser.add_argument("--env-var", default="SUPABASE_MIGRATION_DATABASE_URL")
    parser.add_argument("--from-revision", default="0002_atelier")
    parser.add_argument("--to-revision", default=EXPECTED_CLOUD_HEAD)
    parser.add_argument("--backup-manifest", type=Path, default=None)
    parser.add_argument("--i-confirm-owner-approval", action="store_true")
    args = parser.parse_args()

    raw_url = os.environ.get(args.env_var, "").strip()
    if not raw_url:
        print(
            json.dumps(
                {"status": "error", "detail": f"Environment variable {args.env_var} is unset"}
            )
        )
        return 2

    normalized = _normalize_psycopg_url(raw_url)
    is_local = args.mode == "rehearse-local"
    validate_cloud_migration_url(make_url(normalized), allow_local_rehearsal=is_local)

    engine = create_engine(normalized, hide_parameters=True, connect_args={"connect_timeout": 15})
    try:
        if args.mode in {"inspect", "plan"}:
            with engine.connect() as conn:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                info = inspect_cloud_target(conn)
            payload: dict[str, object] = {
                "status": "ok",
                "mode": args.mode,
                "target": sanitize_url_for_log(normalized),
                "inspection": info.model_dump(mode="json"),
            }
            if args.mode == "plan":
                current = info.alembic_revisions[0] if len(info.alembic_revisions) == 1 else "base"
                payload["planned_revisions"] = verify_migration_ancestry(
                    REPO_ROOT, from_revision=current, to_revision=args.to_revision
                )
            print(json.dumps(payload, indent=2))
            return 0

        if args.mode == "apply":
            if not args.i_confirm_owner_approval:
                print(
                    json.dumps(
                        {
                            "status": "blocked",
                            "detail": "Explicit --i-confirm-owner-approval flag is required",
                        }
                    )
                )
                return 3
            if args.backup_manifest is None or not args.backup_manifest.is_file():
                print(
                    json.dumps(
                        {
                            "status": "blocked",
                            "detail": "Valid --backup-manifest JSON outside Git is required",
                        }
                    )
                )
                return 3
            evidence = UpgradeBackupEvidence.model_validate_json(
                args.backup_manifest.read_text(encoding="utf-8")
            )
        else:
            evidence = None

        with engine.connect() as conn:
            result = execute_controlled_upgrade(
                conn,
                repo_root=REPO_ROOT,
                expected_from_revision=args.from_revision,
                target_revision=args.to_revision,
                backup_evidence=evidence,
                allow_local_rehearsal=is_local,
            )
        print(
            json.dumps(
                {"status": "upgraded", "target": sanitize_url_for_log(normalized), **result},
                indent=2,
            )
        )
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
