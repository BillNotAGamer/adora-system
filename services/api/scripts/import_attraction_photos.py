"""Publish the reviewed attraction photos through the CMS (storage, variants, audit).

Reads the external workspace prepared for build_verified_attractions.py. Adds only: photos
already published from the same source page are skipped, and nothing is replaced or deleted.
Every created asset is listed in review/photo-import-<label>.json, which --withdraw accepts to
take the whole import offline again. Without --apply it only reports what would happen.

    python scripts/import_attraction_photos.py WORKSPACE --label production --admin-id UUID --apply
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.event_loop import platform_loop_factory  # noqa: E402
from app.domain.models.admin_ops import CmsMediaAsset  # noqa: E402
from app.domain.models.identity import User  # noqa: E402
from app.infrastructure.database import AsyncSessionFactory, engine  # noqa: E402
from app.modules.admin.dependencies import (  # noqa: E402
    AdminPrincipal,
    resolve_user_admin_roles_and_permissions,
)
from app.modules.concierge.editorial_catalog import PILOT_CLUSTER_METADATA  # noqa: E402
from app.modules.demo_planning.knowledge import load_verified  # noqa: E402
from app.modules.identity.security import AccessClaims  # noqa: E402
from app.modules.media.service import (  # noqa: E402
    EntityType,
    UploadInput,
    transition_media_status,
    upload_media_asset,
)

PARALLEL = 4
# The first photo of each region is its cover; the rest fill the gallery on its page.
REGION_PHOTOS = {
    "ha-noi": ("Q1151254", "Q1202019", "Q1186043"),
    "da-nang-hoi-an": ("Q5965459", "Q5305270", "Q391406"),
    "da-lat": ("Q10772031", "Q10800882", "Q3096348"),
}


def license_code(name: str) -> str:
    """Commons short names to the codes the CMS stores: "CC BY-SA 4.0" -> "CC-BY-SA-4.0"."""
    return {"CC0": "CC0-1.0", "Public domain": "Public-Domain"}.get(name, name.replace(" ", "-"))


async def principal(admin_id: UUID) -> AdminPrincipal:
    async with AsyncSessionFactory() as session:
        user = await session.get(User, admin_id)
        roles, permissions = await resolve_user_admin_roles_and_permissions(session, admin_id)
    if user is None or user.status != "active" or "knowledge.publish" not in permissions:
        raise SystemExit("--admin-id must be an active administrator allowed to publish content")
    now = datetime.now(UTC)
    claims = AccessClaims(subject=user.id, token_id=uuid4(), expires_at=now, issued_at=now)
    return AdminPrincipal(user, roles, permissions, claims, request_id="photo-import")


async def import_photos(args: argparse.Namespace) -> int:
    workspace: Path = args.workspace
    photos: dict[str, Any] = json.loads(
        (workspace / "review" / "photos.json").read_text(encoding="utf-8")
    )
    knowledge = load_verified()
    by_place = {
        place.id: photo
        for place in knowledge.published.values()
        if (photo := photos.get(place.id.split(":", 1)[1]) or photos.get(place.id)) is not None
    }
    # (entity type, entity id, place shown, display order)
    wanted: dict[tuple[str, str, str], int] = {
        ("activity", place_id, place_id): 0 for place_id in by_place
    }
    for slug, members in REGION_PHOTOS.items():
        for order, member in enumerate(members):
            if f"wikidata:{member}" in by_place:
                wanted["destination", slug, f"wikidata:{member}"] = order
    async with AsyncSessionFactory() as session:
        existing = {
            tuple(row)
            for row in await session.execute(
                select(
                    CmsMediaAsset.entity_type,
                    CmsMediaAsset.entity_id,
                    CmsMediaAsset.source_reference,
                ).where(CmsMediaAsset.status == "published")
            )
        }
    todo = {
        key: order
        for key, order in wanted.items()
        if (key[0], key[1], by_place[key[2]]["page"]) not in existing
    }
    settings = get_settings()
    print(
        f"{settings.environment}/{settings.media_storage_provider}: {len(wanted)} photos, "
        f"{len(wanted) - len(todo)} already published, {len(todo)} to add"
    )
    if not args.apply:
        return 0
    admin = await principal(args.admin_id)
    record = workspace / "review" / f"photo-import-{args.label}.json"
    done: list[dict[str, str]] = (
        json.loads(record.read_text(encoding="utf-8"))["assets"] if record.exists() else []
    )
    failed: list[str] = []

    def save_record() -> None:
        # After every photo, so an interrupted run can still be withdrawn completely.
        record.write_text(
            json.dumps({"label": args.label, "assets": done}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )

    gate = asyncio.Semaphore(PARALLEL)

    async def one(entity_type: EntityType, entity_id: str, place_id: str, order: int) -> None:
        place, photo = knowledge.published[place_id], by_place[place_id]
        async with gate:
            try:
                async with AsyncSessionFactory() as session:
                    asset = await upload_media_asset(
                        session,
                        knowledge,
                        admin,
                        UploadInput(
                            raw_bytes=(workspace / "images" / photo["file"]).read_bytes(),
                            filename=photo["file"],
                            target_slug=PILOT_CLUSTER_METADATA[place.cluster]["slug"],
                            entity_type=entity_type,
                            entity_id=entity_id,
                            category=(
                                "activity"
                                if entity_type == "activity"
                                else "gallery"
                                if order
                                else "hero"
                            ),
                            alt_text=photo["alt"],
                            caption=place.name,
                            source_creator=photo["author"],
                            license_code=license_code(photo["license"]),
                            attribution_text=(
                                f"Ảnh: {photo['author']} · {photo['license']} · "
                                "Wikimedia Commons (đã thu nhỏ)"
                            ),
                            source_reference=photo["page"],
                            rights_holder=photo["author"],
                            allowed_scope="customer_presentation",
                            display_order=order,
                            is_representative=order == 0,
                        ),
                    )
                async with AsyncSessionFactory() as session:
                    await transition_media_status(
                        session,
                        admin,
                        asset_id=UUID(asset["id"]),
                        action="publish",
                        review_notes="Reviewed photo of this place with a free licence",
                    )
                done.append(
                    {"asset_id": str(asset["id"]), "shown_for": entity_id, "place": place_id}
                )
                save_record()
            except Exception as error:  # noqa: BLE001 - report every photo, then exit non-zero
                detail = getattr(error, "detail", None) or str(error)
                failed.append(f"{entity_id} {place_id}: {type(error).__name__} {detail}")

    await asyncio.gather(
        *(
            one(cast(EntityType, entity_type), entity_id, place_id, order)
            for (entity_type, entity_id, place_id), order in todo.items()
        )
    )
    save_record()
    print(f"published {len(todo) - len(failed)}, failed {len(failed)}", *failed, sep="\n  ")
    return 1 if failed else 0


async def withdraw(args: argparse.Namespace) -> int:
    assets = json.loads(args.withdraw.read_text(encoding="utf-8"))["assets"]
    print(f"{len(assets)} photos to withdraw")
    if not args.apply:
        return 0
    admin = await principal(args.admin_id)
    for asset in assets:
        async with AsyncSessionFactory() as session:
            await transition_media_status(
                session,
                admin,
                asset_id=UUID(asset["asset_id"]),
                action="withdraw",
                review_notes="Attraction photo import rolled back",
            )
    print("withdrawn")
    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--label", default="local")
    parser.add_argument("--admin-id", type=UUID)
    parser.add_argument("--withdraw", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply and args.admin_id is None:
        parser.error("--apply needs --admin-id")
    try:
        return await (withdraw(args) if args.withdraw else import_photos(args))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    with asyncio.Runner(loop_factory=platform_loop_factory) as runner:
        raise SystemExit(runner.run(main()))
