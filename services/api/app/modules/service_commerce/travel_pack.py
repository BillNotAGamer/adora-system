"""Owner-only documents from an immutable paid service order snapshot."""

import asyncio
import hashlib
import html
import json
import re
import subprocess
import tempfile
from collections import defaultdict
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from starlette.background import BackgroundTask

from app.core.config import get_settings
from app.domain.models import ServiceOrder, ServiceOrderJourney
from app.modules.demo_planning.journeys import Principal, Session
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.media.storage import MediaStorageError
from app.modules.service_commerce.commercial_dossier import commercial_dossier_pdf
from app.modules.service_commerce.document_pdf import searchable_pdf
from app.modules.service_commerce.paid_documents import archive_document, paid_evidence
from app.modules.service_commerce.simulation import receipt_pdf

router = APIRouter(
    prefix="/service-commerce", tags=["travel-pack"], dependencies=[Depends(local_customer_target)]
)
RENDERER = "demo05-chromium-v1"  # Immutable database-approved Chromium/cache contract.
TEMPLATE_VERSION = "adora-personal-dossier-v4"
_render_lock = asyncio.Semaphore(1)


def snapshot_hash(data: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def pack_html(
    result: ReferenceResult, receipt: dict[str, object], receipt_bytes: bytes | None = None
) -> str:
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

    def vnd(value: int) -> str:
        return f"{value:,}\u00a0₫".replace(",", ".")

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
        "accommodation-area to activity": "Từ khu lưu trú đến điểm tham quan",
        "between activity references": "Giữa các điểm tham quan",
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
            rest = (
                f"Khoảng nghỉ giữa các điểm: {day.rest_minutes} phút. " if day.rest_minutes else ""
            )
            sections.append(
                f"<p>{rest}Thời gian thực tế phụ thuộc giao thông và lịch mở cửa.</p></section>"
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
                f"<p>Tổng thời gian di chuyển khoảng {option.estimated_door_to_door_minutes} phút; "
                f"{vnd(option.illustrative_fare_vnd)} / người / chiều (ước tính).</p>"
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
            f"{leg.estimated_minutes} phút · {vnd(leg.illustrative_cost_vnd)}.</li>"
        )
    legs = "".join(
        f"<tr><td>{esc(leg_names.get(kind, kind))}<br>Ngày "
        + ", ".join(str(d) for d in sorted(set(days)))
        + f"</td><td>{len(days)} × {minutes} phút</td>"
        + f"<td>{len(days)} × {vnd(amount)}<br>= {vnd(len(days) * amount)}</td></tr>"
        for (kind, minutes, amount), days in grouped.items()
    )
    warnings = (
        "<li>Khung giờ và thời lượng là giả định biên tập; cần xác nhận giờ mở cửa, "
        "quyền tiếp cận, giao thông và tình trạng hoạt động trước khi đi.</li>"
        "<li>Không có phòng, ghế hay nhà cung cấp được xác nhận. Khoảng cách đường thẳng "
        "không phải thời gian di chuyển đường bộ.</li>"
        "<li>Tài liệu chỉ để tham khảo, không dùng để xuất bản.</li>"
    )
    if composition.status != "complete":
        warnings += (
            "<li>Bản phác thảo một phần: chưa đáp ứng đầy đủ khung thời gian "
            "hoặc số điểm yêu cầu.</li>"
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
    if receipt.get("mode") == "sepay_commercial":
        raise ValueError("Commercial orders use the commercial dossier")
    real = receipt.get("mode") == "sepay_demo"
    if real and receipt_bytes is None:
        raise ValueError("Missing immutable VietQR receipt")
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
        transport_total=vnd(composition.estimated_transport_subtotal_vnd),
        warnings=warnings,
        order_id=esc(receipt["order_id"]),
        transaction_id=esc(receipt["transaction_id"]),
        timestamp=esc(local_time(str(receipt["timestamp"]))),
        original_timestamp=esc(receipt["timestamp"]),
        service_amount=vnd(int(str(receipt["amount_vnd"]))),
        receipt_title="BIÊN NHẬN CHUYỂN KHOẢN VIETQR" if real else "BIÊN NHẬN GIAO DỊCH DEMO",
        receipt_notice=(
            "Chuyển khoản trình diễn bằng tiền thật · Chứng từ không có giá trị hóa đơn thuế"
            if real
            else "DEMO / TEST TRANSACTION — NOT A TAX INVOICE — NO REAL PAYMENT COLLECTED"
        ),
        receipt_mode="VietQR · Trình diễn" if real else "SIMULATED / isolated-demo-payment-v1",
        amount_label="Số tiền thực nhận" if real else "Phí ADORA minh họa",
        cover_notice=(
            "Phí dịch vụ được chuyển khoản thử nghiệm qua VietQR bằng tiền thật."
            if real
            else "Không thu tiền thật."
        ),
        receipt_hash=hashlib.sha256(receipt_bytes or receipt_pdf(receipt)).hexdigest(),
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
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"style", "script", "head"}:
            self._skip_depth += 1
        elif tag in {"h1", "h2", "h3"}:
            self.chunks.append("\n" + ("# " if tag == "h1" else "## "))
        elif tag in {"p", "li", "tr", "section", "article", "br", "div"}:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"style", "script", "head"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in {"h1", "h2", "h3", "p", "li", "tr", "section", "article"}:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = re.sub(r"\s+", " ", data).strip()
            if cleaned:
                self.chunks.append(cleaned + " ")


def render_pdf_lightweight(document: str, stamp: str) -> bytes:
    extractor = _HtmlTextExtractor()
    extractor.feed(document)
    blocks: list[tuple[str, str]] = []
    for line in "".join(extractor.chunks).splitlines():
        if line.startswith("## "):
            blocks.append(("heading", line[3:].strip()))
        elif line.startswith("# "):
            blocks.append(("title", line[2:].strip()))
        elif line.strip():
            blocks.append(("body", line.strip()))
    return searchable_pdf("ADORA · Hồ sơ hành trình", blocks, stamp)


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


async def ensure_dossier(
    db: Session, order: ServiceOrder, receipt: dict[str, object], receipt_bytes: bytes
) -> bytes | None:
    snapshot = await db.get(ServiceOrderJourney, order.id, with_for_update=True)
    if snapshot is None:
        return None
    if snapshot_hash(snapshot.snapshot) != snapshot.snapshot_sha256:
        raise ValueError("Purchased snapshot integrity unavailable")
    if snapshot.pdf_bytes is None:
        result = ReferenceResult.model_validate(snapshot.snapshot)
        async with _render_lock:
            if order.payment_mode == "sepay_commercial":
                pdf = await asyncio.to_thread(commercial_dossier_pdf, result, receipt)
            else:
                document = pack_html(result, receipt, receipt_bytes)
                renderer = (
                    render_pdf_lightweight if order.payment_mode != "simulated" else render_pdf
                )
                pdf = await asyncio.to_thread(renderer, document, str(receipt["transaction_id"]))
        snapshot.pdf_bytes = pdf
        snapshot.pdf_sha256 = hashlib.sha256(pdf).hexdigest()
        snapshot.renderer_version = (
            "adora-unicode-v1" if order.payment_mode != "simulated" else RENDERER
        )
    if hashlib.sha256(snapshot.pdf_bytes).hexdigest() != snapshot.pdf_sha256:
        raise ValueError("Travel pack integrity verification failed")
    return snapshot.pdf_bytes


@router.get("/orders/{identifier}/travel-pack")
async def download(identifier: UUID, principal: Principal, db: Session) -> Response:
    async with db.begin():
        order = await db.scalar(
            select(ServiceOrder).where(
                ServiceOrder.id == identifier, ServiceOrder.user_id == principal.user.id
            )
        )
        if order is None:
            raise HTTPException(404, "Order unavailable")
        try:
            evidence = await paid_evidence(db, order)
            pdf = await ensure_dossier(db, order, *evidence) if evidence else None
        except (ValueError, OSError, subprocess.SubprocessError, MediaStorageError):
            raise HTTPException(503, "Travel Pack temporarily unavailable") from None
        if pdf is None:
            raise HTTPException(409, "A paid composed journey order is required")
    name = (
        "ADORA-Travel-Pack"
        if order.payment_mode == "sepay_commercial"
        else "ADORA-Travel-Pack-DEMO"
    )
    return Response(
        pdf,
        media_type="application/pdf",
        background=BackgroundTask(archive_document, identifier, "travel-pack", pdf),
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": (f'attachment; filename="{name}-{identifier}.pdf"'),
        },
    )
