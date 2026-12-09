"""Owner-only, paid-demo-only documents from an immutable order journey snapshot."""

import asyncio
import hashlib
import html
import io
import json
import logging
import re
import subprocess
import tempfile
import textwrap
from collections import defaultdict
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app.core.config import get_settings
from app.domain.models import ServiceOrderJourney, ServicePaymentEvent
from app.modules.demo_planning.journeys import Principal, Session
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.media.storage import MediaStorageError, get_storage_backend
from app.modules.service_commerce.router import owned_order
from app.modules.service_commerce.simulation import enabled, receipt_pdf

logger = logging.getLogger("adora.service_commerce.travel_pack")

router = APIRouter(
    prefix="/service-commerce", tags=["travel-pack"], dependencies=[Depends(enabled)]
)
RENDERER = "demo05-chromium-v1"  # Immutable database-approved Chromium/cache contract.
TEMPLATE_VERSION = "adora-personal-dossier-v4"
_render_lock = asyncio.Semaphore(1)


def snapshot_hash(data: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def pack_html(result: ReferenceResult, receipt: dict[str, object]) -> str:
    from string import Template

    from app.modules.concierge.editorial_catalog import EDITORIAL_LABEL_REFINEMENTS
    from app.modules.concierge.trip_semantics import (
        compute_trip_span_semantics,
        customer_day_area_label,
        format_transport_hub_label,
    )

    composition = result.composition
    if composition is None:
        raise ValueError("composition_snapshot_required")
    trip_span = compute_trip_span_semantics(composition)

    def esc(value: object) -> str:
        return html.escape(str(value))

    def clock(value: int) -> str:
        return f"{value // 60:02d}:{value % 60:02d}"

    def display_date(value: str) -> str:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y")

    def local_time(value: str) -> str:
        return (
            datetime.fromisoformat(value)
            .astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
            .strftime("%d/%m/%Y · %H:%M")
            + " (UTC+7)"
        )

    area_names = {
        "hanoi": "Hà Nội",
        "dalat": "Đà Lạt",
        "danang": "Đà Nẵng",
        "hoian": "Hội An",
        "danang-hoian": "Đà Nẵng – Hội An",
    }
    mode_names = {"flight": "Chuyến bay mô phỏng", "coach": "Xe khách mô phỏng", "local": "Tại chỗ"}
    leg_names = {
        "arrival transfer": "Chặng từ điểm đến về khu vực lưu trú",
        "departure transfer": "Chặng ra điểm khởi hành",
        "inter-area transfer": "Chuyển giữa các khu vực",
        "accommodation-area to activity": "Từ khu lưu trú đến tham chiếu",
        "between activity references": "Giữa các tham chiếu hoạt động",
    }
    hub_lookup = {hub.id: (hub.name, hub.code) for hub in composition.hubs}
    places = {v.place.id: v.place for day in result.days for v in day.visits}

    def display_place_name(place_id: str, fallback: str) -> str:
        refined = EDITORIAL_LABEL_REFINEMENTS.get(place_id)
        return refined[0] if refined else fallback

    def human_ref_label(ref_id: str) -> str:
        if ref_id in places:
            p = places[ref_id]
            return f"{display_place_name(p.id, p.name)} ({ref_id})"
        if ref_id in hub_lookup:
            hub_name, hub_code = hub_lookup[ref_id]
            return f"{hub_name} ({hub_code} · {ref_id})"
        if ref_id == composition.accommodation.anchor_source_id:
            return f"{composition.accommodation.label} ({ref_id})"
        return ref_id

    is_half_day = (trip_span is not None and trip_span.duration_kind == "half_day") or (
        len(composition.days) == 1
        and (composition.days[0].free_until_minute - composition.days[0].free_from_minute) <= 270
    )
    sections = []
    sources = []
    for day in composition.days:
        day_heading = customer_day_area_label(day.area, day.day, bool(day.visits))
        eyebrow_day = (
            f"NỬA NGÀY / {esc(display_date(day.date))}"
            if is_half_day
            else f"NGÀY {day.day} / {esc(display_date(day.date))}"
        )
        window_note = (
            f"Khung nửa ngày: {clock(day.free_from_minute)}–{clock(day.free_until_minute)} "
            "(tối đa 4 giờ, bao gồm di chuyển và thời gian đệm)."
            if is_half_day
            else f"Khung tham quan: {clock(day.free_from_minute)}–{clock(day.free_until_minute)} "
            f"· dự trù nghỉ {day.rest_minutes} phút."
        )
        sections.append(
            f'<section class="journey-day"><p class="eyebrow">{eyebrow_day}</p>'
            f"<h2>{esc(day_heading)}</h2>"
            f'<p class="day-window">{window_note}</p>'
        )
        for stop in day.visits:
            place = places[stop.reference_id]
            refined_name = display_place_name(place.id, place.name)
            sections.append(
                f'<article class="timeline-stop"><span class="time">'
                f"{clock(stop.start_minute)} – {clock(stop.end_minute)}</span><div>"
                f"<h3>{esc(refined_name)}</h3>"
                "<p>Thời lượng dự kiến cho việc lên lịch; giờ mở cửa, giá vé và điều kiện tiếp "
                "cận thực tế cần kiểm tra trước khi khởi hành.</p>"
                "</div></article>"
            )
            sources.append(
                f'<article class="source-entry"><strong>{esc(refined_name)}</strong><br>'
                f"{esc(place.id)} · {esc(place.source_url)}<br>"
                f"{esc(', '.join(place.licenses))} · {esc(place.quality)} · "
                f"{esc(place.geometry_method)}</article>"
            )
        if not day.visits:
            empty_msg = (
                "Ngày đến — chưa bố trí hoạt động tham quan do giới hạn thời gian di chuyển."
                if day.day == 1
                else "Ngày để mở — chưa bố trí hoạt động để giữ nguyên đúng danh sách bạn đã chọn."
            )
            sections.append(f"<p>{empty_msg}</p>")
        if not is_half_day:
            sections.append(
                "<p>Dự trù nghỉ/ăn trưa: 60 phút; thời gian thực tế phụ thuộc "
                "giao thông và lịch mở cửa.</p></section>"
            )
        else:
            sections.append("<p>Hành trình nửa ngày không phát sinh lưu trú qua đêm.</p></section>")
    transport = []
    for label, option in [("LƯỢT ĐẾN", composition.inbound), ("LƯỢT VỀ", composition.outbound)]:
        if option:
            orig_label = format_transport_hub_label(
                option.origin_hub, option.mode, hub_lookup=hub_lookup
            )[0]
            dest_label = format_transport_hub_label(
                option.destination_hub, option.mode, hub_lookup=hub_lookup
            )[0]
            overnight_html = (
                f"<p><strong>Lưu ý di chuyển qua đêm:</strong> "
                f"{esc(trip_span.return_semantics_note_vi)}</p>"
                if label == "LƯỢT VỀ"
                and trip_span is not None
                and trip_span.has_overnight_return
                and trip_span.return_semantics_note_vi
                else ""
            )
            transport.append(
                f'<article><p class="eyebrow">{label} / DEMO - NOT VALID FOR TRAVEL</p>'
                f"<h3>{esc(option.carrier)} / "
                f"{esc(mode_names.get(option.mode, option.mode))}</h3>"
                f"<p>{esc(orig_label)} → {esc(dest_label)}</p>"
                f"<p>{esc(local_time(option.departure))} → {esc(local_time(option.arrival))}</p>"
                f"{overnight_html}"
                f"<p>{option.estimated_door_to_door_minutes} phút từ cửa đến cửa (ước tính); "
                f"{option.illustrative_fare_vnd:,} VND / người / chiều (minh hoạ).</p>"
                "<p>Không có vé, ghế, PNR, QR hay xác nhận nhà cung cấp.</p></article>"
            )
    grouped: dict[tuple[str, int, int], list[int]] = defaultdict(list)
    leg_references = []
    for leg in composition.local_legs:
        grouped[(leg.kind, leg.estimated_minutes, leg.illustrative_cost_vnd)].append(leg.day)
        from_lbl = esc(human_ref_label(leg.from_reference))
        to_lbl = esc(human_ref_label(leg.to_reference))
        leg_references.append(
            f"<li>Ngày {leg.day} · {esc(leg_names.get(leg.kind, leg.kind))}: "
            f"{from_lbl} → {to_lbl} · "
            f"{leg.estimated_minutes} phút · {leg.illustrative_cost_vnd:,} VND.</li>"
        )
    legs = "".join(
        f"<tr><td>{esc(leg_names.get(kind, kind))}<br>Ngày "
        + ", ".join(str(d) for d in sorted(set(days)))
        + f"</td><td>{len(days)} × {minutes} phút</td>"
        + f"<td>{len(days)} × {amount:,}<br>= {len(days) * amount:,} VND</td></tr>"
        for (kind, minutes, amount), days in grouped.items()
    )
    warnings = (
        "<li>Khung giờ và thời lượng là giả định biên tập; cần xác nhận giờ mở cửa, "
        "quyền tiếp cận, giao thông và tình trạng hoạt động trước khi đi.</li>"
        "<li>Không có phòng, ghế hay nhà cung cấp được xác nhận. Khoảng cách đường thẳng "
        "không phải thời gian di chuyển đường bộ.</li>"
        "<li>Tham chiếu nội bộ; không nâng hạng dữ liệu R3 hay cấp quyền xuất bản.</li>"
    )
    if composition.status != "complete":
        warnings += (
            "<li>Bản phác thảo một phần: chưa đáp ứng đầy đủ khung thời gian "
            "hoặc số điểm yêu cầu. Không thêm địa điểm giả.</li>"
        )
    template = Template(
        Path(__file__).with_name("travel_pack_template.html").read_text(encoding="utf-8")
    )
    effective_days = (
        1 if is_half_day else (1 if len(composition.days) == 1 else composition.request.days)
    )
    duration_vi_summary = (
        "Nửa ngày (tối đa 4 giờ)"
        if is_half_day
        else (
            "1 ngày (trong ngày)"
            if effective_days == 1
            else f"{effective_days} ngày / {effective_days - 1} đêm"
        )
    )
    duration_en_ref = (
        "half-day (240 min budget)"
        if is_half_day
        else (
            "1 day / 0 nights"
            if effective_days == 1
            else f"{effective_days} days / {effective_days - 1} nights"
        )
    )
    return template.substitute(
        trip_summary=esc(
            f"{area_names.get(result.request.cluster, result.request.cluster)} · "
            f"{display_date(composition.request.start_date)} · {duration_vi_summary} · "
            f"{composition.request.travelers} người"
        ),
        trip_reference=esc(
            f"{composition.request.start_date} / {duration_en_ref} / "
            f"{composition.request.travelers} people"
        ),
        journey_id=esc(receipt["journey_id"]),
        journey_revision=esc(receipt["journey_revision"]),
        transport="".join(transport),
        accommodation=esc(composition.accommodation.label),
        anchor=esc(composition.accommodation.anchor_source_id),
        legs=legs,
        sources="".join(sources),
        leg_references="".join(leg_references),
        original_assumptions="".join(f"<li>{esc(w)}</li>" for w in composition.warnings),
        days="".join(sections),
        transport_total=f"{composition.estimated_transport_subtotal_vnd:,}",
        warnings=warnings,
        order_id=esc(receipt["order_id"]),
        transaction_id=esc(receipt["transaction_id"]),
        timestamp=esc(local_time(str(receipt["timestamp"]))),
        original_timestamp=esc(receipt["timestamp"]),
        service_amount=f"{receipt['amount_vnd']:,}",
        receipt_hash=hashlib.sha256(receipt_pdf(receipt)).hexdigest(),
        source_snapshot=esc(result.manifest_sha256),
        discovery_version=esc(composition.discovery_version),
        discovery_hash=esc(composition.discovery_sha256),
        transport_version=esc(composition.transport_version),
        transport_hash=esc(composition.transport_sha256),
        renderer=f"{RENDERER} / template {TEMPLATE_VERSION}",
    )


class _HtmlTextExtractor(HTMLParser):
    """Extract clean Vietnamese editorial lines from pack_html for lightweight cloud PDFs."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"style", "script", "head"}:
            self._skip_depth += 1
        elif tag in {"h1", "h2", "h3", "p", "li", "tr", "section", "article", "br", "div"}:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"style", "script", "head"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in {"h1", "h2", "h3", "p", "li", "tr", "section", "article"}:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = re.sub(r"\s+", " ", data).strip()
            if cleaned:
                self._chunks.append(cleaned + " ")

    def lines(self) -> list[str]:
        raw = "".join(self._chunks)
        return [line.strip() for line in raw.splitlines() if line.strip()]


def _load_unicode_font(
    size: int, *, bold: bool = False
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def render_pdf_lightweight(document: str, stamp: str) -> bytes:
    """Memory-safe (<25 MB RSS) Vietnamese-Unicode PDF renderer for 512 MB cloud containers."""
    extractor = _HtmlTextExtractor()
    extractor.feed(document)
    lines = extractor.lines()

    page_w, page_h = 1240, 1754  # A4 @ 150 DPI
    margin_x, margin_y = 84, 84
    header_font = _load_unicode_font(28, bold=True)
    body_font = _load_unicode_font(20, bold=False)
    small_font = _load_unicode_font(16, bold=False)

    wrapped_lines: list[str] = []
    for line in lines:
        wrapped_lines.extend(textwrap.wrap(line, width=76) or [""])

    pages: list[Image.Image] = []
    idx = 0
    page_no = 1
    while idx < len(wrapped_lines) or not pages:
        img = Image.new("RGB", (page_w, page_h), color=(252, 250, 245))
        draw = ImageDraw.Draw(img)
        # Editorial header bar
        draw.rectangle([0, 0, page_w, 128], fill=(24, 34, 46))
        draw.text(
            (margin_x, 34), "ADORA · TRAVEL DOSSIER (DEMO)", fill=(247, 236, 206), font=header_font
        )
        draw.text(
            (margin_x, 78),
            f"Tài liệu tham khảo hành trình · Không phải vé hoặc hóa đơn thuế · Trang {page_no}",
            fill=(212, 207, 194),
            font=small_font,
        )
        y = 158
        while idx < len(wrapped_lines) and y < page_h - margin_y - 40:
            text_line = wrapped_lines[idx]
            draw.text((margin_x, y), text_line, fill=(32, 36, 42), font=body_font)
            y += 30
            idx += 1
        draw.line(
            [(margin_x, page_h - 68), (page_w - margin_x, page_h - 68)],
            fill=(210, 202, 188),
            width=2,
        )
        stamp_short = hashlib.sha256(stamp.encode()).hexdigest()[:16]
        draw.text(
            (margin_x, page_h - 52),
            f"ADORA V2 · Stamp {stamp_short} · DEMO - NOT VALID FOR TRAVEL",
            fill=(110, 108, 102),
            font=small_font,
        )
        pages.append(img)
        page_no += 1
        if page_no > 12:
            break

    buffer = io.BytesIO()
    pages[0].save(
        buffer,
        format="PDF",
        resolution=150.0,
        save_all=True,
        append_images=pages[1:],
        title="ADORA Travel Dossier (Demo)",
        author="ADORA",
    )
    raw = buffer.getvalue()
    if not raw.startswith(b"%PDF-") or len(raw) > 2 * 1024**2:
        raise ValueError("invalid_document_output")
    return raw


def travel_pack_r2_key(order_id: UUID, pdf_sha256: str) -> str:
    """Return collision-resistant private R2 object key for a paid order Travel Dossier."""
    settings = get_settings()
    return (
        f"{settings.r2_private_prefix}documents/orders/{order_id}/travel-pack-{pdf_sha256[:16]}.pdf"
    )


def render_pdf(document: str, stamp: str) -> bytes:
    settings = get_settings()
    executable, root = settings.demo_pdf_executable, settings.demo_document_workspace
    repo = Path(__file__).resolve().parents[5]
    if (
        settings.cloud_runtime_enabled
        and settings.environment in {"staging", "production"}
        and executable is None
    ):
        return render_pdf_lightweight(document, stamp)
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
                settings = get_settings()
                if settings.document_storage_provider == "r2" and settings.r2_enabled:
                    try:
                        storage = get_storage_backend("r2", settings=settings)
                        await storage.put_object(
                            key=travel_pack_r2_key(order.id, snapshot.pdf_sha256),
                            data=pdf,
                            content_type="application/pdf",
                            sha256=snapshot.pdf_sha256,
                            metadata={
                                "order_id": str(order.id),
                                "template_version": TEMPLATE_VERSION,
                            },
                        )
                    except MediaStorageError as exc:
                        logger.warning(
                            "R2 private archival copy failed for order %s: %s",
                            order.id,
                            exc.code,
                        )
                        raise HTTPException(
                            503,
                            "Cloud document storage unavailable; snapshot remains preserved",
                        ) from None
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
