"""Explicit, interactive initial-administrator provisioning command."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from pydantic import ValidationError  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.event_loop import platform_loop_factory  # noqa: E402
from app.domain.models.admin_ops import AdminRole, StaffRoleAssignment  # noqa: E402
from app.domain.models.governance import AuditLog  # noqa: E402
from app.domain.models.identity import User, UserRole  # noqa: E402
from app.infrastructure.database import AsyncSessionFactory, engine  # noqa: E402
from app.modules.identity.schemas import RegisterRequest  # noqa: E402
from app.modules.identity.security import hash_password  # noqa: E402


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Provision one initial ADORA Super Administrator")
    parser.add_argument("--email", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument(
        "--role-code",
        default="super_admin",
        choices=["super_admin", "operations_manager", "content_editor", "customer_support"],
        help="Operations Studio RBAC role code to assign (default: super_admin)",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required acknowledgement that this grants administrator privileges",
    )
    return parser.parse_args()


async def provision(args: argparse.Namespace, password: str) -> None:
    if not args.confirm:
        raise SystemExit("Refusing to provision without explicit --confirm")
    try:
        validated = RegisterRequest(
            email=args.email,
            display_name=args.display_name,
            password=password,
        )
    except ValidationError as exc:
        raise SystemExit("Administrator credentials do not satisfy validation policy") from exc

    settings = get_settings()
    if settings.environment == "production" and not os.getenv("JWT_SIGNING_KEY"):
        raise SystemExit("Production provisioning requires an explicit JWT_SIGNING_KEY")

    now = datetime.now(UTC)
    async with AsyncSessionFactory() as session, session.begin():
        role_row = await session.scalar(
            select(AdminRole.code).where(AdminRole.code == args.role_code)
        )
        if role_row is None:
            raise SystemExit(
                f"Required admin RBAC role '{args.role_code}' is absent from adora.admin_roles"
            )
        existing = await session.scalar(
            select(User).where(User.email == str(validated.email).lower())
        )
        if existing is not None:
            existing_base_roles = {r.role for r in existing.roles}
            existing_staff = await session.scalar(
                select(StaffRoleAssignment.id).where(
                    StaffRoleAssignment.user_id == existing.id,
                    StaffRoleAssignment.role_code == args.role_code,
                    StaffRoleAssignment.revoked_at.is_(None),
                )
            )
            if "admin" in existing_base_roles and existing_staff is not None:
                print(
                    f"Administrator {validated.email} already provisioned with role "
                    f"'{args.role_code}' (idempotent no-op)"
                )
                await engine.dispose()
                return
            raise SystemExit(
                "Refusing to modify or elevate an existing non-matching account"
            )
        user = User(
            email=str(validated.email).lower(),
            display_name=validated.display_name,
            password_hash=hash_password(password),
            status="active",
            email_verified_at=now,
        )
        user.roles.append(UserRole(role="admin"))
        session.add(user)
        await session.flush()
        session.add(
            StaffRoleAssignment(
                user_id=user.id,
                role_code=args.role_code,
                assigned_by=user.id,
                reason="initial_super_admin_bootstrap",
            )
        )
        session.add(
            AuditLog(
                actor_user_id=user.id,
                action="identity.admin_provisioned",
                entity_type="user",
                entity_id=user.id,
                event_metadata={
                    "mechanism": "explicit_cli_command",
                    "admin_role_code": args.role_code,
                },
            )
        )
    await engine.dispose()
    print(f"Provisioned administrator {validated.email} with role '{args.role_code}'")


def main() -> None:
    args = parse_arguments()
    password = os.getenv("ADORA_BOOTSTRAP_ADMIN_PASSWORD") or getpass.getpass(
        "Administrator password: "
    )
    asyncio.run(provision(args, password), loop_factory=platform_loop_factory)


if __name__ == "__main__":
    main()
