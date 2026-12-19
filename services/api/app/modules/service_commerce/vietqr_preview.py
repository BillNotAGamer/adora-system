"""A VietQR code that looks and is structured like the real one but that no bank can pay.

It follows the NAPAS/EMVCo field layout with the authentic amount. The beneficiary is a placeholder
and the checksum is deliberately wrong, so a banking app rejects the code even if it is scanned.
No ADORA account detail and no external image service is involved.
"""

from typing import Literal

from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel

from app.modules.demo_planning.schemas import DemoDTO

PREVIEW_BANK_BIN = "000000"
PREVIEW_ACCOUNT = "BANXEMTRUOC"
PREVIEW_MEMO = "BAN XEM TRUOC KHONG THANH TOAN"
QR_VERSION = 8


class VietQrPreview(DemoDTO):
    payable: Literal[False] = False
    amount_vnd: int
    size: int
    path: str
    notice_vi: str = "Bản xem trước: không thanh toán được, không phát sinh dịch vụ."


def _field(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def crc16(payload: str) -> int:
    """CRC-16/CCITT-FALSE, the checksum EMVCo merchant codes end with."""
    crc = 0xFFFF
    for byte in payload.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def preview_payload(amount_vnd: int) -> str:
    beneficiary = _field("00", PREVIEW_BANK_BIN) + _field("01", PREVIEW_ACCOUNT)
    unsigned = (
        _field("00", "01")
        + _field("01", "12")
        + _field(
            "38", _field("00", "A000000727") + _field("01", beneficiary) + _field("02", "QRIBFTTA")
        )
        + _field("53", "704")
        + _field("54", str(amount_vnd))
        + _field("58", "VN")
        + _field("62", _field("08", PREVIEW_MEMO))
        + "6304"
    )
    return unsigned + f"{crc16(unsigned) ^ 0xFFFF:04X}"


def vietqr_preview(amount_vnd: int) -> VietQrPreview:
    code = QRCode(QR_VERSION, QRErrorCorrectLevel.M)
    code.addData(preview_payload(amount_vnd))
    code.make()
    size = code.getModuleCount()
    path = ""
    for row in range(size):
        column = 0
        while column < size:
            run = 0
            while column + run < size and code.isDark(row, column + run):
                run += 1
            if run:
                path += f"M{column} {row}h{run}v1h-{run}z"
            column += run + 1
    return VietQrPreview(amount_vnd=amount_vnd, size=size, path=path)
