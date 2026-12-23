"""Searchable, paginated Vietnamese PDFs for ADORA documents."""

import hashlib
import io
import threading
import unicodedata
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate

_pdf_lock = threading.Lock()


@lru_cache(maxsize=1)
def _register_fonts() -> None:
    roots = (
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        (Path("C:/Windows/Fonts"), "arial.ttf", "arialbd.ttf"),
    )
    for root, regular, bold in roots:
        if (root / regular).is_file() and (root / bold).is_file():
            pdfmetrics.registerFont(TTFont("AdoraSans", str(root / regular)))
            pdfmetrics.registerFont(TTFont("AdoraSansBold", str(root / bold)))
            return
    raise ValueError("Vietnamese document fonts unavailable")


def register_fonts() -> None:
    with _pdf_lock:
        _register_fonts()


def branded_pdf(title: str, flow: list[Flowable], stamp: str) -> bytes:
    """Lay out prepared content on ADORA pages. Identical input always gives identical bytes."""
    buffer = io.BytesIO()
    stamp_short = hashlib.sha256(stamp.encode()).hexdigest()[:16]

    def page_frame(canvas: Any, doc: Any) -> None:
        width, height = A4
        canvas.saveState()
        canvas.setFillColor(HexColor("#182D26"))
        canvas.rect(0, height - 61, width, 61, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#F9E9C3"))
        canvas.setFont("AdoraSansBold", 15)
        canvas.drawString(50, height - 39, "ADORA")
        canvas.setStrokeColor(HexColor("#CCC3AC"))
        canvas.line(50, 48, width - 50, 48)
        canvas.setFillColor(HexColor("#46564C"))
        canvas.setFont("AdoraSans", 8)
        canvas.drawString(50, 33, f"ADORA · {stamp_short}")
        canvas.drawRightString(width - 50, 33, f"Trang {doc.page}")
        canvas.restoreState()

    with _pdf_lock:
        _register_fonts()
        page = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            title=title,
            author="ADORA",
            invariant=1,
            leftMargin=50,
            rightMargin=50,
            topMargin=83,
            bottomMargin=66,
        )
        page.build(flow, onFirstPage=page_frame, onLaterPages=page_frame)
    raw = buffer.getvalue()
    if not raw.startswith(b"%PDF-") or len(raw) > 2 * 1024**2:
        raise ValueError("Invalid PDF output")
    return raw


def searchable_pdf(title: str, blocks: list[tuple[str, str]], stamp: str) -> bytes:
    register_fonts()
    body = ParagraphStyle(
        "body",
        fontName="AdoraSans",
        fontSize=9.5,
        leading=15,
        textColor=HexColor("#28332D"),
        spaceAfter=6,
        splitLongWords=True,
    )
    heading = ParagraphStyle(
        "section",
        parent=body,
        fontName="AdoraSansBold",
        fontSize=12,
        leading=17,
        spaceBefore=12,
        spaceAfter=5,
        keepWithNext=True,
    )
    title_style = ParagraphStyle(
        "title",
        parent=heading,
        fontSize=19,
        leading=25,
        spaceBefore=0,
        spaceAfter=16,
    )
    styles = {"title": title_style, "heading": heading, "body": body}
    flow: list[Flowable] = [
        Paragraph(escape(unicodedata.normalize("NFC", string)), styles[kind])
        for kind, string in blocks
    ]
    return branded_pdf(title, flow, stamp)
