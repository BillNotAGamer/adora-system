"""Owner-only, paid-demo-only documents from an immutable order journey snapshot."""

import asyncio
import hashlib
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.domain.models import ServiceOrderJourney, ServicePaymentEvent
from app.modules.demo_planning.journeys import Principal, Session
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.service_commerce.router import owned_order
from app.modules.service_commerce.simulation import enabled, receipt_pdf

router = APIRouter(
    prefix="/service-commerce", tags=["travel-pack"], dependencies=[Depends(enabled)]
)
RENDERER = "demo05-chromium-v1"
_render_lock = asyncio.Semaphore(1)


def snapshot_hash(data: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def pack_html(result: ReferenceResult, receipt: dict[str, object]) -> str:
    from string import Template

    composition = result.composition
    if composition is None:
        raise ValueError("composition_snapshot_required")

    def esc(value: object) -> str:
        return html.escape(str(value))

    def clock(value: int) -> str:
        return f"{value // 60:02d}:{value % 60:02d}"

    places = {v.place.id: v.place for day in result.days for v in day.visits}
    sections = []
    for day in composition.days:
        sections.append(
            f'<section><p class="eyebrow">DAY {day.day} / {esc(day.date)}</p>'
            f"<h2>{esc(day.area)}</h2>"
        )
        for stop in day.visits:
            place = places[stop.reference_id]
            sections.append(
                f"<article><span>{clock(stop.start_minute)} - {clock(stop.end_minute)}</span>"
                f"<h3>{esc(place.name)}</h3><p>{esc(place.quality)} / "
                f"{esc(place.geometry_method)}</p>"
                "<p>Estimated visit; actual hours/access unknown.</p>"
                f'<p class="source">{esc(place.id)} / {esc(place.source_url)} / '
                f"{esc(', '.join(place.licenses))}</p></article>"
            )
        if not day.visits:
            sections.append("<p>Insufficient compatible time/references. No invented stops.</p>")
        sections.append(
            "<p>Rest/lunch allowance: 60 minutes; no operational guarantee.</p></section>"
        )
    transport = []
    for label, option in [("INBOUND", composition.inbound), ("OUTBOUND", composition.outbound)]:
        if option:
            transport.append(
                f'<article><p class="eyebrow">{label} / DEMO - NOT VALID FOR TRAVEL</p>'
                f"<h3>{esc(option.carrier)} / {esc(option.mode)}</h3>"
                f"<p>{esc(option.origin_hub)} - {esc(option.destination_hub)}</p>"
                f"<p>{esc(option.departure)} - {esc(option.arrival)}</p>"
                f"<p>{option.estimated_door_to_door_minutes} minutes, door-to-door estimate; "
                f"{option.illustrative_fare_vnd:,} VND illustrative fare per person.</p>"
                "<p>No ticket, seat, PNR, QR or supplier confirmation.</p></article>"
            )
    legs = "".join(
        f"<li>Day {leg.day}: {esc(leg.kind)}, {leg.estimated_minutes} estimated minutes; "
        f"{leg.illustrative_cost_vnd:,} VND illustrative group cost.</li>"
        for leg in composition.local_legs
    )
    warnings = "".join(f"<li>{esc(w)}</li>" for w in composition.warnings)
    template = Template(
        Path(__file__).with_name("travel_pack_template.html").read_text(encoding="utf-8")
    )
    return template.substitute(
        trip_summary=esc(
            f"{composition.request.start_date} / {composition.request.days} days / "
            f"{composition.request.days - 1} nights / {composition.request.travelers} people"
        ),
        journey_id=esc(receipt["journey_id"]),
        journey_revision=esc(receipt["journey_revision"]),
        transport="".join(transport),
        accommodation=esc(composition.accommodation.label),
        anchor=esc(composition.accommodation.anchor_source_id),
        legs=legs,
        days="".join(sections),
        transport_total=f"{composition.estimated_transport_subtotal_vnd:,}",
        warnings=warnings,
        order_id=esc(receipt["order_id"]),
        transaction_id=esc(receipt["transaction_id"]),
        timestamp=esc(receipt["timestamp"]),
        service_amount=f"{receipt['amount_vnd']:,}",
        receipt_hash=hashlib.sha256(receipt_pdf(receipt)).hexdigest(),
        source_snapshot=esc(result.manifest_sha256),
        discovery_version=esc(composition.discovery_version),
        discovery_hash=esc(composition.discovery_sha256),
        transport_version=esc(composition.transport_version),
        transport_hash=esc(composition.transport_sha256),
        renderer=RENDERER,
    )


def render_pdf(document: str, stamp: str) -> bytes:
    settings = get_settings()
    executable, root = settings.demo_pdf_executable, settings.demo_document_workspace
    repo = Path(__file__).resolve().parents[5]
    if (
        executable is None
        or not executable.is_file()
        or root is None
        or not root.is_dir()
        or root.resolve().is_relative_to(repo)
    ):
        raise ValueError("explicit_external_document_renderer_required")
    with tempfile.TemporaryDirectory(prefix="adora-pack-", dir=root) as folder:
        temporary = Path(folder).resolve()
        if not temporary.is_relative_to(root.resolve()):
            raise ValueError("document_workspace_escape")
        source, output = temporary / "pack.html", temporary / "pack.pdf"
        source.write_text(document, encoding="utf-8")
        subprocess.run(
            [
                str(executable),
                "--headless=new",
                "--disable-gpu",
                "--disable-background-networking",
                "--no-first-run",
                "--no-pdf-header-footer",
                "--virtual-time-budget=500",
                "--user-data-dir=" + str(temporary / "profile"),
                "--print-to-pdf=" + str(output),
                source.as_uri(),
            ],
            timeout=25,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        raw = output.read_bytes()
        if not raw.startswith(b"%PDF-") or len(raw) > 2 * 1024**2:
            raise ValueError("invalid_document_output")
        # Chrome metadata is not financial evidence. Normalize fixed-length dates/IDs;
        # then store the completed PDF once so renderer changes cannot mutate history.
        stable = hashlib.sha256(stamp.encode()).hexdigest().encode()
        raw = re.sub(rb"D:\d{14}\+00'00'", b"D:20000101000000+00'00'", raw)
        raw = re.sub(rb"(?<=/ID \[<)[A-Fa-f0-9]{32}", stable[:32], raw)
        return raw


@router.get("/orders/{identifier}/travel-pack")
async def download(identifier: UUID, principal: Principal, db: Session) -> Response:
    async with db.begin():
        order = await owned_order(db, identifier, principal.user.id)
        snapshot = await db.get(ServiceOrderJourney, order.id)
        event = await db.scalar(
            select(ServicePaymentEvent).where(
                ServicePaymentEvent.order_id == order.id,
                ServicePaymentEvent.status == "succeeded_demo",
            )
        )
        if order.status != "paid_demo" or event is None or snapshot is None:
            raise HTTPException(409, "A successfully simulated composed journey order is required")
        if snapshot_hash(snapshot.snapshot) != snapshot.snapshot_sha256:
            raise HTTPException(409, "Purchased snapshot integrity unavailable")
        if snapshot.pdf_bytes is None:
            try:
                result = ReferenceResult.model_validate(snapshot.snapshot)
                document = pack_html(result, event.snapshot)
                async with _render_lock:
                    pdf = await asyncio.to_thread(render_pdf, document, str(event.id))
                snapshot.pdf_bytes = pdf
                snapshot.pdf_sha256 = hashlib.sha256(pdf).hexdigest()
                snapshot.renderer_version = RENDERER
                await db.flush()
            except (ValueError, OSError, subprocess.SubprocessError):
                raise HTTPException(
                    503, "Travel Pack renderer unavailable; snapshot remains preserved"
                ) from None
        if hashlib.sha256(snapshot.pdf_bytes).hexdigest() != snapshot.pdf_sha256:
            raise HTTPException(409, "Travel Pack integrity unavailable")
        return Response(
            snapshot.pdf_bytes,
            media_type="application/pdf",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": (
                    f'attachment; filename="ADORA-Travel-Pack-DEMO-{order.id}.pdf"'
                ),
            },
        )
