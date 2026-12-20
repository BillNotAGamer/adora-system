"""The paid ADORA Journey Dossier.

Built only for confirmed `sepay_commercial` orders, from the order's immutable journey snapshot.
Simulated and retired trial orders keep their own template in `travel_pack.py`.
"""

from datetime import datetime
from html import escape
from typing import Any
from zoneinfo import ZoneInfo

from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.modules.demo_planning.regions import PLACE_LABELS
from app.modules.demo_planning.schemas import ReferencePlace, ReferenceResult
from app.modules.demo_planning.smart_schemas import TransportOption
from app.modules.service_commerce.document_pdf import branded_pdf

VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
INK, FOREST, SAGE, GOLD, LINE, PAPER = (
    HexColor(value) for value in ("#28332D", "#182D26", "#5C6D62", "#8A6D2F", "#D8D0BD", "#F6F1E4")
)
AREAS = PLACE_LABELS
AIRPORTS = {
    "SGN": "Sân bay Tân Sơn Nhất (SGN)",
    "HAN": "Sân bay Nội Bài (HAN)",
    "DAD": "Sân bay Đà Nẵng (DAD)",
    "DLI": "Sân bay Liên Khương (DLI)",
}
MODES = {"flight": "Máy bay", "coach": "Xe khách", "local": "Di chuyển tại chỗ"}
LEGS = {
    "arrival transfer": "Từ điểm đến về khu lưu trú",
    "departure transfer": "Ra điểm khởi hành",
    "inter-area transfer": "Chuyển giữa các khu vực",
    "accommodation-area to activity": "Từ khu lưu trú đến điểm tham quan",
    "between activity references": "Giữa các điểm tham quan",
}
WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")
BODY_WIDTH = 483  # A4 less the page margins and the frame's own padding


def vnd(value: int) -> str:
    return f"{value:,}\u00a0₫".replace(",", ".")


def clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _date(value: str) -> str:
    day = datetime.fromisoformat(value)
    return f"{WEEKDAYS[day.weekday()]}, {day:%d/%m/%Y}"


def _moment(value: str) -> str:
    return f"{datetime.fromisoformat(value).astimezone(VIETNAM):%H:%M ngày %d/%m/%Y}"


def _styles() -> dict[str, ParagraphStyle]:
    body = ParagraphStyle(
        "dossier-body", fontName="AdoraSans", fontSize=9.5, leading=14.5, textColor=INK
    )
    return {
        "body": body,
        "muted": ParagraphStyle(
            "dossier-muted", parent=body, fontSize=8.5, leading=12.5, textColor=SAGE
        ),
        "small": ParagraphStyle(
            "dossier-small", parent=body, fontSize=7.5, leading=10.5, textColor=SAGE
        ),
        "eyebrow": ParagraphStyle(
            "dossier-eyebrow",
            parent=body,
            fontName="AdoraSansBold",
            fontSize=8,
            leading=12,
            textColor=GOLD,
            spaceAfter=3,
            keepWithNext=True,
        ),
        "cover": ParagraphStyle(
            "dossier-cover",
            parent=body,
            fontName="AdoraSansBold",
            fontSize=30,
            leading=37,
            textColor=FOREST,
            spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "dossier-h2",
            parent=body,
            fontName="AdoraSansBold",
            fontSize=16,
            leading=21,
            textColor=FOREST,
            spaceAfter=7,
            keepWithNext=True,
        ),
        "h3": ParagraphStyle(
            "dossier-h3",
            parent=body,
            fontName="AdoraSansBold",
            fontSize=11,
            leading=15,
            textColor=FOREST,
        ),
        "time": ParagraphStyle(
            "dossier-time",
            parent=body,
            fontName="AdoraSansBold",
            fontSize=9,
            leading=14,
            textColor=GOLD,
        ),
    }


class _Dossier:
    def __init__(self, result: ReferenceResult, receipt: dict[str, Any]) -> None:
        if result.composition is None:
            raise ValueError("composition_snapshot_required")
        self.result = result
        self.composition = result.composition
        self.receipt = receipt
        self.places = {visit.place.id: visit.place for day in result.days for visit in day.visits}
        self.hubs = {hub.id: hub.name for hub in self.composition.hubs}
        # Orders placed before ticket data existed have none and keep their original wording.
        self.tickets = self.composition.tickets
        self.entries = (
            {(s.day, s.reference_id): s for s in self.tickets.stops} if self.tickets else {}
        )
        self.styles = _styles()
        self.flow: list[Flowable] = []

    def text(self, value: object, style: str = "body") -> Paragraph:
        return Paragraph(escape(str(value)), self.styles[style])

    def add(self, value: object, style: str = "body", after: float = 5) -> None:
        self.flow += [self.text(value, style), Spacer(1, after)]

    def section(self, eyebrow: str, title: str) -> None:
        self.flow += [Spacer(1, 12), self.text(eyebrow, "eyebrow"), self.text(title, "h2")]

    def notice(self, value: str) -> None:
        box = Table([[self.text(value, "body")]], colWidths=[BODY_WIDTH])
        box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), PAPER),
                    ("LINEBEFORE", (0, 0), (0, -1), 2, GOLD),
                    ("LEFTPADDING", (0, 0), (-1, -1), 11),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        self.flow += [box, Spacer(1, 9)]

    def rows(self, rows: list[tuple[str, str]], widths: tuple[int, int] = (155, 328)) -> None:
        table = Table(
            [[self.text(label, "muted"), self.text(value)] for label, value in rows],
            colWidths=list(widths),
        )
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        self.flow += [table, Spacer(1, 9)]

    def place_name(self, place: ReferencePlace) -> str:
        from app.modules.concierge.editorial_catalog import EDITORIAL_LABEL_REFINEMENTS

        refined = EDITORIAL_LABEL_REFINEMENTS.get(place.id)
        return refined[0] if refined else place.name

    def duration(self) -> str:
        days = self.composition.days
        if len(days) == 1:
            window = days[0].free_until_minute - days[0].free_from_minute
            return "Nửa ngày" if window <= 270 else "Một ngày"
        count = self.composition.request.days
        return f"{count} ngày {count - 1} đêm"

    def cover(self) -> None:
        request = self.composition.request
        destination = AREAS.get(self.result.request.cluster, "Việt Nam")
        self.flow.append(Spacer(1, 118))
        self.add("HỒ SƠ HÀNH TRÌNH", "eyebrow", 8)
        self.add(destination, "cover", 2)
        self.add(f"{self.duration()} · {request.travelers} khách", "h2", 4)
        self.add(f"Khởi hành {_date(request.start_date)}", "body", 22)
        self.flow.append(HRFlowable(width="100%", thickness=1, color=GOLD, spaceAfter=16))
        self.add(
            "Hồ sơ này sắp xếp các điểm bạn đã chọn thành lịch từng ngày, kèm giờ dự kiến, "
            "chi phí di chuyển ước tính và những việc cần xác nhận trước khi đi.",
            after=12,
        )
        self.notice(
            "Đây là kế hoạch, không phải đặt chỗ. ADORA không giữ vé, phòng hay dịch vụ nào cho "
            "bạn. Giờ giấc và chi phí là ước tính; hãy xác nhận với nơi cung cấp trước khi đi."
        )
        self.add(f"Đơn hàng {self.receipt['order_id']}", "muted", 0)
        self.flow.append(PageBreak())

    def overview(self) -> None:
        composition = self.composition
        visits = sum(len(day.visits) for day in composition.days)
        self.section("TỔNG QUAN", "Chuyến đi của bạn")
        self.rows(
            [
                ("Điểm đến", AREAS.get(self.result.request.cluster, "Việt Nam")),
                (
                    "Thời gian",
                    f"{self.duration()}, từ {_date(composition.request.start_date)}",
                ),
                ("Số khách", f"{composition.request.travelers} người"),
                ("Điểm tham quan", f"{visits} điểm"),
                ("Khu lưu trú gợi ý", composition.accommodation.label.split(" — ")[0]),
            ]
        )
        self.add(
            "Khu lưu trú là gợi ý vị trí để bạn tự tìm chỗ ở. ADORA không đánh giá hay kiểm tra "
            "phòng trống của khách sạn nào.",
            "muted",
        )

    def transport(self) -> None:
        self.section("DI CHUYỂN", "Đến và về")
        options = [
            ("Lượt đi", self.composition.inbound),
            ("Lượt về", self.composition.outbound),
        ]
        shown = [
            (label, option)
            for label, option in options
            if option is not None and option.mode != "local"
        ]
        if not shown:
            self.add("Hành trình này không gồm chặng liên tỉnh.")
            return
        for label, option in shown:
            self.leg(label, option)
        self.add(
            "Giờ chạy và giá là giả định để chia thời gian, không phải một chuyến cụ thể. Hãy đặt "
            "vé theo lịch chính thức của hãng, rồi điều chỉnh ngày đi và ngày về nếu giờ khác.",
            "muted",
        )

    def leg(self, label: str, option: TransportOption) -> None:
        from app.modules.concierge.trip_semantics import format_transport_hub_label

        lookup = {hub.id: (hub.name, hub.code) for hub in self.composition.hubs}
        origin, destination = (
            AIRPORTS.get(lookup.get(hub, ("", ""))[1])
            or format_transport_hub_label(hub, option.mode, hub_lookup=lookup)[0].replace(
                " (mô phỏng)", ""
            )
            for hub in (option.origin_hub, option.destination_hub)
        )
        hours, minutes = divmod(option.estimated_door_to_door_minutes, 60)
        self.flow.append(self.text(f"{label} · {MODES[option.mode]}", "h3"))
        self.rows(
            [
                ("Chặng", f"{origin} → {destination}"),
                ("Giờ dự kiến", f"{_moment(option.departure)} → {_moment(option.arrival)}"),
                ("Tổng thời gian", f"Khoảng {hours} giờ {minutes:02d} phút, tính cả chờ và đón"),
                ("Chi phí ước tính", f"{vnd(option.illustrative_fare_vnd)} mỗi người"),
            ]
        )

    def days(self) -> None:
        self.flow.append(PageBreak())
        self.section("LỊCH TỪNG NGÀY", "Mỗi ngày của bạn")
        self.flow.append(Spacer(1, 8))
        for day in self.composition.days:
            area = AREAS.get(day.area)
            heading = [
                self.text(f"Ngày {day.day}{f' · {area}' if area else ''}", "h2"),
                self.text(_date(day.date), "muted"),
                Spacer(1, 6),
            ]
            if not day.visits:
                self.flow += [
                    KeepTogether(
                        [
                            *heading,
                            self.text(
                                "Chưa xếp điểm tham quan. Dành ngày này để di chuyển, nghỉ ngơi "
                                "hoặc tự khám phá."
                            ),
                        ]
                    ),
                    Spacer(1, 16),
                ]
                continue
            blocks = [self.stop(stop, day.day) for stop in day.visits]
            self.flow.append(KeepTogether([*heading, blocks[0]]))
            self.flow += blocks[1:]
            if day.rest_minutes:
                self.flow += [
                    Spacer(1, 5),
                    self.text(
                        f"Lịch có chừa khoảng {day.rest_minutes} phút để nghỉ và ăn uống.", "muted"
                    ),
                ]
            self.flow.append(Spacer(1, 16))

    def stop(self, stop: Any, day: int) -> Table:
        place = self.places[stop.reference_id]
        detail: list[Flowable] = [self.text(self.place_name(place), "h3")]
        if place.category_label:
            detail.append(self.text(place.category_label, "muted"))
        if place.summary:
            detail.append(self.text(place.summary))
        detail.append(self.text(f"Dự kiến {stop.end_minute - stop.start_minute} phút", "muted"))
        entry = self.entries.get((day, stop.reference_id))
        if entry is not None:
            source = " (tham khảo)" if entry.basis == "reported" else ""
            detail.append(self.text(f"Vé: {entry.price_vi}{source}"))
            detail.append(self.text(f"Giờ mở cửa: {entry.hours_vi}"))
            for note in (entry.hours_warning_vi, entry.note_vi):
                if note:
                    detail.append(self.text(note, "muted"))
        table = Table(
            [
                [
                    self.text(f"{clock(stop.start_minute)} – {clock(stop.end_minute)}", "time"),
                    detail,
                ]
            ],
            colWidths=[88, BODY_WIDTH - 88],
        )
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBEFORE", (1, 0), (1, -1), 1, GOLD),
                    ("LEFTPADDING", (0, 0), (0, -1), 0),
                    ("LEFTPADDING", (1, 0), (1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
                ]
            )
        )
        return table

    def costs(self) -> None:
        composition = self.composition
        travelers = composition.request.travelers
        long_distance = sum(
            option.illustrative_fare_vnd * travelers
            for option in (composition.inbound, composition.outbound)
            if option is not None
        )
        local: dict[str, int] = {}
        for leg in composition.local_legs:
            label = LEGS.get(leg.kind, "Di chuyển tại chỗ")
            local[label] = local.get(label, 0) + leg.illustrative_cost_vnd
        self.section("CHI PHÍ", "Dự trù cho chuyến đi")
        rows = []
        if long_distance:
            rows.append(
                ("Đi và về liên tỉnh", f"Khoảng {vnd(long_distance)} cho {travelers} người")
            )
        rows += [(label, f"Khoảng {vnd(amount)}") for label, amount in local.items()]
        rows += [
            (
                "Cộng chi phí di chuyển",
                f"Khoảng {vnd(composition.estimated_transport_subtotal_vnd)}",
            ),
            *self.ticket_rows(),
        ]
        self.rows(rows, (205, 278))
        self.add(
            "Đây là khoản bạn tự chi trong chuyến đi, không nằm trong phí dịch vụ đã trả cho "
            "ADORA.",
            "muted",
        )

    def ticket_rows(self) -> list[tuple[str, str]]:
        """Entry tickets stay apart from the transport estimate and from the ADORA service fee."""
        tickets = self.tickets
        if tickets is None:
            return [
                ("Lưu trú, ăn uống, vé tham quan", "Chưa tính. Hãy hỏi giá trực tiếp nơi cung cấp.")
            ]
        party = f"{tickets.adults} người lớn" + (
            f", {len(tickets.child_ages)} trẻ em" if tickets.child_ages else ""
        )
        rows = []
        for basis, amount, label in (
            ("official", tickets.official_vnd, "Vé tham quan đã xác nhận"),
            ("reported", tickets.reported_vnd, "Vé tham quan tham khảo"),
        ):
            stops = [s for s in tickets.stops if s.basis == basis and s.total_vnd is not None]
            if stops:
                rows.append((label, f"{vnd(amount)} cho {party}, {len(stops)} điểm"))
        gaps = [s.name for s in tickets.stops if s.status in {"unknown", "partly"}]
        if gaps:
            rows.append(("Vé chưa đủ giá", f"Chưa tính hoặc mới tính một phần: {', '.join(gaps)}"))
        rows.append(("Lưu trú, ăn uống", "Chưa tính. Hãy hỏi giá trực tiếp nơi cung cấp."))
        return rows

    def checklist(self) -> None:
        self.section("TRƯỚC KHI ĐI", "Những việc cần xác nhận")
        self.rows(
            [
                (
                    "Càng sớm càng tốt",
                    "Đặt vé đi và về, đặt chỗ ở trong khu vực gợi ý.",
                ),
                (
                    "Vài ngày trước khi đi",
                    "Kiểm tra giờ mở cửa, ngày nghỉ và giá vé của từng điểm tham quan.",
                ),
                (
                    "Hôm trước ngày đi",
                    "Xem dự báo thời tiết và thời gian di chuyển thực tế trên bản đồ.",
                ),
            ]
        )
        if self.composition.status != "complete":
            self.notice(
                "Lịch này chưa kín. Một số yêu cầu không xếp được trong khung thời gian đã chọn, "
                "nên các ngày có thể còn trống."
            )

    def payment(self) -> None:
        self.section("THANH TOÁN", "Phí dịch vụ ADORA")
        self.rows(
            [
                ("Dịch vụ", str(self.receipt["service_name"])),
                ("Số tiền đã nhận", vnd(int(str(self.receipt["amount_vnd"])))),
                ("Thời điểm ngân hàng", str(self.receipt["timestamp_display"])),
                ("Nội dung đối chiếu", str(self.receipt["payment_reference"])),
                ("Mã giao dịch SePay", str(self.receipt["transaction_id"])),
            ]
        )
        self.add(
            "Biên nhận riêng có trong mục Tài liệu & biên nhận. Biên nhận và hồ sơ này không phải "
            "hóa đơn thuế.",
            "muted",
        )

    def sources(self) -> None:
        self.flow.append(PageBreak())
        self.section("NGUỒN DỮ LIỆU", "Thông tin địa điểm")
        self.add(
            "Tên và vị trí lấy từ các nguồn mở dưới đây. Vị trí là điểm đại diện, có thể không "
            "trùng cổng vào.",
            "muted",
        )
        for place in self.places.values():
            checked = f" · kiểm tra {place.verified_on}" if place.verified_on else ""
            self.add(
                f"{self.place_name(place)} · {', '.join(place.licenses)}{checked} · "
                f"{place.source_url}",
                "small",
                2,
            )
        if self.tickets is not None:
            checked = "/".join(reversed(self.tickets.checked_on.split("-")))
            self.add(
                f"Giá vé và giờ mở cửa tra cứu ngày {checked} từ nguồn công bố, giữ nguyên theo "
                "thời điểm bạn lưu hành trình. Nơi quản lý có thể đã thay đổi; hãy hỏi lại trước "
                "khi đi.",
                "small",
            )
        self.add(
            f"Hành trình {self.receipt['journey_id']} · phiên bản "
            f"{self.receipt['journey_revision']}",
            "small",
            0,
        )

    def build(self) -> bytes:
        for part in (
            self.cover,
            self.overview,
            self.transport,
            self.days,
            self.costs,
            self.checklist,
            self.payment,
            self.sources,
        ):
            part()
        return branded_pdf(
            "ADORA · Hồ sơ hành trình", self.flow, str(self.receipt["transaction_id"])
        )


def commercial_dossier_pdf(result: ReferenceResult, receipt: dict[str, Any]) -> bytes:
    from app.modules.service_commerce.document_pdf import register_fonts

    register_fonts()
    return _Dossier(result, receipt).build()
