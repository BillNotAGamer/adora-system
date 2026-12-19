# ruff: noqa: E501
"""Premium ADORA branded Vietnamese transactional email templates (HTML + plain text).

Design tokens:
- Forest green: #17271E
- Warm ivory: #FAF8F1
- Restrained gold accent: #D7B679
- Email-client-compatible table layout, inline styles, safe serif/sans font fallbacks,
  zero JavaScript, zero fragile external asset dependencies, strict HTML escaping.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any, Literal

TEMPLATE_VERSION = "adora-email-v1.1.0"

EmailCategory = Literal[
    "account_verification_otp",
    "welcome_verified",
    "password_reset",
    "password_changed",
    "order_confirmation",
    "payment_fulfillment",
    "order_cancellation",
]

ALL_EMAIL_CATEGORIES: tuple[EmailCategory, ...] = (
    "account_verification_otp",
    "welcome_verified",
    "password_reset",
    "password_changed",
    "order_confirmation",
    "payment_fulfillment",
    "order_cancellation",
)


@dataclass(frozen=True)
class RenderedEmail:
    category: EmailCategory
    template_code: str
    template_version: str
    subject: str
    html_content: str
    text_content: str


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _format_vnd(amount: Any) -> str:
    try:
        return f"{int(amount):,} VND".replace(",", ".")
    except (TypeError, ValueError):
        return f"{_esc(amount)} VND"


def _wrap_shell(
    *,
    eyebrow: str,
    headline: str,
    preheader: str,
    body_html: str,
    footer_note: str,
) -> str:
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(headline)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F2EFE7;color:#17271E;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;font-size:1px;line-height:1px;color:#F2EFE7;">{_esc(preheader)}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F2EFE7;padding:28px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;background-color:#FAF8F1;border:1px solid #DDD6C7;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="background-color:#17271E;padding:26px 32px;border-bottom:2px solid #D7B679;">
              <p style="margin:0;font-family:Georgia,'Times New Roman',serif;font-size:22px;letter-spacing:0.24em;color:#FAF8F1;font-weight:700;">ADORA</p>
              <p style="margin:6px 0 0 0;font-size:11px;letter-spacing:0.16em;text-transform:uppercase;color:#D7B679;">{_esc(eyebrow)}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:32px 32px 24px 32px;">
              <h1 style="margin:0 0 16px 0;font-family:Georgia,'Times New Roman',serif;font-size:24px;line-height:1.3;color:#17271E;font-weight:600;">{_esc(headline)}</h1>
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding:20px 32px 26px 32px;background-color:#F4F0E6;border-top:1px solid #E3DCCD;">
              <p style="margin:0 0 6px 0;font-size:12px;line-height:1.6;color:#4B5951;">{_esc(footer_note)}</p>
              <p style="margin:0;font-size:11px;line-height:1.5;color:#6E7A73;">ADORA Travel Platform · Thư giao dịch tự động · Phiên bản mẫu {_esc(TEMPLATE_VERSION)}</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_email_template(
    category: EmailCategory,
    variables: dict[str, Any],
) -> RenderedEmail:
    """Render an HTML + plain-text email for one of the 7 canonical ADORA categories."""
    name = str(variables.get("recipient_name") or "Quý khách").strip()

    if category == "account_verification_otp":
        otp_code = str(variables.get("otp_code") or "").strip()
        expiry_minutes = int(variables.get("expiry_minutes") or 10)
        verify_url = str(variables.get("verify_url") or "").strip()
        spaced_otp = " ".join(list(otp_code))
        # Security: never place a live OTP code in the email Subject header (logged by MTAs/lockscreens/admin outbox).
        subject = "ADORA — Mã xác minh địa chỉ email của bạn"
        link_block = (
            f'<p style="margin:18px 0 0 0;font-size:13px;line-height:1.6;color:#4B5951;">'
            f'Hoặc mở trang xác minh tại: <a href="{_esc(verify_url)}" '
            f'style="color:#17271E;text-decoration:underline;">{_esc(verify_url)}</a></p>'
            if verify_url
            else ""
        )
        body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 18px 0;font-size:15px;line-height:1.65;color:#27352D;">Vui lòng nhập mã xác minh 6 chữ số dưới đây để hoàn tất kích hoạt địa chỉ email thành viên ADORA:</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:20px 0;">
  <tr>
    <td align="center" style="background-color:#17271E;border:1px solid #D7B679;border-radius:8px;padding:22px 16px;">
      <p style="margin:0 0 6px 0;font-size:11px;letter-spacing:0.18em;text-transform:uppercase;color:#D7B679;">MÃ XÁC MINH MỘT LẦN (OTP)</p>
      <p style="margin:0;font-family:'Courier New',Courier,monospace;font-size:34px;letter-spacing:0.28em;font-weight:700;color:#FAF8F1;">{_esc(spaced_otp)}</p>
    </td>
  </tr>
</table>
<p style="margin:0 0 12px 0;font-size:14px;line-height:1.6;color:#39473F;">• Mã có hiệu lực trong <strong>{expiry_minutes} phút</strong> và chỉ dùng một lần.<br />• Không chia sẻ mã này cho bất kỳ ai, kể cả nhân sự tự xưng là ADORA.<br />• Yêu cầu gửi lại mã mới sẽ tự động vô hiệu hóa mã cũ.</p>
{link_block}
"""
        text_content = (
            f"ADORA — Xác minh địa chỉ email thành viên\n\n"
            f"Xin chào {name},\n\n"
            f"Mã xác minh 6 chữ số (OTP) của bạn là: {otp_code}\n"
            f"Mã có hiệu lực trong {expiry_minutes} phút và chỉ sử dụng một lần.\n"
            + (f"Trang xác minh: {verify_url}\n" if verify_url else "")
            + "\nKhông chia sẻ mã này với bất kỳ ai. Nếu bạn không yêu cầu đăng ký ADORA, hãy bỏ qua thư này."
        )
        return RenderedEmail(
            category=category,
            template_code="account_verification_otp",
            template_version=TEMPLATE_VERSION,
            subject=subject,
            html_content=_wrap_shell(
                eyebrow="Xác minh tài khoản thành viên",
                headline="Mã xác minh email của bạn",
                preheader=f"Mã xác minh ADORA của bạn có hiệu lực trong {expiry_minutes} phút.",
                body_html=body_html,
                footer_note="Nếu bạn không tạo tài khoản ADORA, vui lòng bỏ qua thư này — địa chỉ email sẽ không bị kích hoạt.",
            ),
            text_content=text_content,
        )

    if category == "welcome_verified":
        account_url = str(variables.get("account_url") or "").strip()
        subject = "Chào mừng bạn đến với ADORA — Tài khoản đã xác minh"
        cta_html = (
            f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 8px 0;">'
            f'<tr><td style="background-color:#17271E;border-radius:6px;">'
            f'<a href="{_esc(account_url)}" style="display:inline-block;padding:13px 26px;font-size:14px;font-weight:600;color:#FAF8F1;text-decoration:none;letter-spacing:0.04em;">Mở Không gian Hành trình ADORA →</a>'
            f"</td></tr></table>"
            if account_url
            else ""
        )
        body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Địa chỉ email của bạn đã được xác minh thành công. Từ bây giờ bạn có thể lưu hành trình cá nhân, đồng bộ hội thoại cùng ADORA Travel Concierge và quản lý hồ sơ Travel Dossier trên tài khoản thành viên của mình.</p>
{cta_html}
"""
        text_content = (
            f"Chào mừng {name} đến với ADORA!\n\n"
            "Địa chỉ email thành viên của bạn đã được xác minh thành công.\n"
            + (f"Truy cập tài khoản: {account_url}\n" if account_url else "")
            + "\nChúc bạn có những hành trình sâu sắc cùng ADORA."
        )
        return RenderedEmail(
            category=category,
            template_code="welcome_verified",
            template_version=TEMPLATE_VERSION,
            subject=subject,
            html_content=_wrap_shell(
                eyebrow="Thành viên ADORA",
                headline="Chào mừng bạn đến với ADORA",
                preheader="Địa chỉ email của bạn đã được xác minh thành công.",
                body_html=body_html,
                footer_note="Bạn nhận được thư này vì vừa hoàn tất xác minh địa chỉ email thành viên ADORA.",
            ),
            text_content=text_content,
        )

    if category == "password_reset":
        reset_url = str(variables.get("reset_url") or "").strip()
        expiry_minutes = int(variables.get("expiry_minutes") or 30)
        subject = "ADORA — Yêu cầu đặt lại mật khẩu tài khoản"
        body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản ADORA của bạn. Nhấn nút bên dưới để mở trang thiết lập mật khẩu mới:</p>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0;">
  <tr>
    <td style="background-color:#17271E;border:1px solid #D7B679;border-radius:6px;">
      <a href="{_esc(reset_url)}" style="display:inline-block;padding:13px 28px;font-size:14px;font-weight:600;color:#FAF8F1;text-decoration:none;letter-spacing:0.04em;">Đặt lại mật khẩu →</a>
    </td>
  </tr>
</table>
<p style="margin:0 0 12px 0;font-size:13px;line-height:1.6;color:#4B5951;">• Liên kết chỉ dùng một lần và tự động hết hạn sau <strong>{expiry_minutes} phút</strong>.<br />• Việc mở liên kết không tự động thay đổi mật khẩu cho tới khi bạn xác nhận mật khẩu mới.<br />• Sau khi đổi mật khẩu thành công, toàn bộ phiên đăng nhập cũ sẽ bị thu hồi.</p>
<p style="margin:14px 0 0 0;font-size:12px;line-height:1.5;color:#6E7A73;word-break:break-all;">Nếu nút không hoạt động, hãy sao chép liên kết sau vào trình duyệt:<br />{_esc(reset_url)}</p>
"""
        text_content = (
            f"ADORA — Khôi phục mật khẩu tài khoản\n\n"
            f"Xin chào {name},\n\n"
            f"Mở liên kết một lần sau để đặt lại mật khẩu (hiệu lực {expiry_minutes} phút):\n{reset_url}\n\n"
            "Nếu bạn không yêu cầu khôi phục mật khẩu, tài khoản của bạn vẫn an toàn và bạn có thể bỏ qua thư này."
        )
        return RenderedEmail(
            category=category,
            template_code="password_reset",
            template_version=TEMPLATE_VERSION,
            subject=subject,
            html_content=_wrap_shell(
                eyebrow="Bảo mật & Khôi phục tài khoản",
                headline="Thiết lập mật khẩu mới",
                preheader=f"Liên kết đặt lại mật khẩu ADORA có hiệu lực trong {expiry_minutes} phút.",
                body_html=body_html,
                footer_note="Nếu bạn không gửi yêu cầu này, hãy bỏ qua thư — mật khẩu hiện tại của bạn không bị thay đổi.",
            ),
            text_content=text_content,
        )

    if category == "password_changed":
        changed_at = str(variables.get("changed_at_display") or "vừa xong")
        trigger_source = str(variables.get("trigger_source") or "Đổi mật khẩu tài khoản")
        subject = "ADORA — Thông báo bảo mật: Mật khẩu đã được thay đổi"
        body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Mật khẩu tài khoản ADORA của bạn vừa được cập nhật thành công và toàn bộ các phiên đăng nhập trước đây trên thiết bị khác đã được thu hồi.</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:16px 0;background-color:#F4F0E6;border:1px solid #DDD6C7;border-radius:6px;">
  <tr>
    <td style="padding:14px 18px;font-size:13px;line-height:1.65;color:#27352D;">
      <strong>Hình thức:</strong> {_esc(trigger_source)}<br />
      <strong>Thời điểm:</strong> {_esc(changed_at)}
    </td>
  </tr>
</table>
<p style="margin:0;font-size:14px;line-height:1.6;color:#39473F;">Nếu bạn không thực hiện thao tác này, hãy sử dụng tính năng <strong>Quên mật khẩu</strong> ngay lập tức để bảo vệ tài khoản.</p>
"""
        text_content = (
            f"ADORA — Thông báo bảo mật\n\n"
            f"Xin chào {name},\n\n"
            f"Mật khẩu tài khoản ADORA của bạn đã được cập nhật ({trigger_source}) vào lúc {changed_at}. "
            "Toàn bộ phiên đăng nhập trước đây đã bị thu hồi.\n"
            "Nếu bạn không thực hiện thay đổi này, vui lòng đặt lại mật khẩu ngay lập tức."
        )
        return RenderedEmail(
            category=category,
            template_code="password_changed",
            template_version=TEMPLATE_VERSION,
            subject=subject,
            html_content=_wrap_shell(
                eyebrow="Cảnh báo bảo mật tài khoản",
                headline="Mật khẩu tài khoản đã được cập nhật",
                preheader="Mật khẩu ADORA vừa được thay đổi và các phiên cũ đã bị thu hồi.",
                body_html=body_html,
                footer_note="Đây là thư thông báo bảo mật bắt buộc nhằm bảo vệ tài khoản thành viên ADORA.",
            ),
            text_content=text_content,
        )

    if category in {"order_confirmation", "payment_fulfillment"} and variables.get(
        "payment_mode"
    ) in {"sepay_demo", "sepay_commercial"}:
        commercial = variables.get("payment_mode") == "sepay_commercial"
        paid = category == "payment_fulfillment"
        order_id = str(variables["order_id"])
        amount = _format_vnd(variables["amount_vnd"])
        service = str(variables["service_name"])
        headline = "Đã nhận chuyển khoản VietQR" if paid else "Đã tiếp nhận đơn trình diễn VietQR"
        amount_label = "Số tiền thực nhận" if paid else "Số tiền chuyển khoản trình diễn"
        notice = (
            "Giao dịch trình diễn bằng tiền thật. Chứng từ xác nhận nhận tiền, "
            "không phải hóa đơn thuế hay xác nhận đặt chỗ."
        )
        if commercial:
            headline = "Đã nhận chuyển khoản VietQR" if paid else "Đã tiếp nhận đơn dịch vụ ADORA"
            amount_label = "Số tiền thực nhận" if paid else "Phí dịch vụ phải trả"
            notice = "Phí dịch vụ ADORA không bao gồm chi phí đặt chỗ hoặc chi phí của bên thứ ba."
        details = [
            f"Mã đơn · {order_id}",
            f"Dịch vụ · {service}",
            f"{amount_label} · {amount}",
        ]
        if paid:
            details.extend(
                [
                    f"Mã giao dịch SePay · {variables['transaction_id']}",
                    f"Thời điểm ngân hàng · {variables['paid_at_display']}",
                    "Biên nhận và hồ sơ có trong mục Tài liệu của tài khoản.",
                ]
            )
        return RenderedEmail(
            category=category,
            template_code=category,
            template_version=TEMPLATE_VERSION,
            subject=f"ADORA — {headline} #{order_id[:8].upper()}",
            html_content=_wrap_shell(
                eyebrow="Thanh toán VietQR · ADORA" if commercial else "Trình diễn VietQR · ADORA",
                headline=headline,
                preheader=f"{amount_label} · {amount}",
                body_html="".join(f"<p>{_esc(detail)}</p>" for detail in details),
                footer_note=notice,
            ),
            text_content="\n".join([headline, *details, "", notice]),
        )

    if category == "order_confirmation":
        order_id = str(variables.get("order_id") or "")
        service_name = str(variables.get("service_name") or "Dịch vụ lập kế hoạch ADORA (Demo)")
        amount_display = _format_vnd(variables.get("amount_vnd", 100000))
        journey_title = str(variables.get("journey_title") or "Hành trình cá nhân ADORA")
        subject = f"ADORA — Xác nhận đơn dịch vụ mô phỏng #{order_id[:8].upper()}"
        body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Đơn dịch vụ mô phỏng của bạn đã được tạo thành công và đang chờ hoàn tất bước thanh toán mô phỏng.</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0;background-color:#F4F0E6;border:1px solid #DDD6C7;border-radius:8px;">
  <tr>
    <td style="padding:18px 20px;font-size:14px;line-height:1.75;color:#17271E;">
      <strong>Mã đơn hàng:</strong> <code>{_esc(order_id)}</code><br />
      <strong>Hành trình:</strong> {_esc(journey_title)}<br />
      <strong>Dịch vụ:</strong> {_esc(service_name)}<br />
      <strong>Phí dịch vụ (mô phỏng):</strong> <strong>{_esc(amount_display)}</strong><br />
      <strong>Trạng thái:</strong> Chờ thanh toán mô phỏng (<code>pending_payment</code>)
    </td>
  </tr>
</table>
<p style="margin:0;font-size:13px;line-height:1.6;color:#5A665F;"><strong>Lưu ý minh bạch:</strong> Đây là giao dịch mô phỏng nội bộ (<code>isolated-demo-payment-v1</code>), không thu tiền thật, không phải hóa đơn thuế VAT và không tạo đặt chỗ thực tế với nhà cung cấp.</p>
"""
        text_content = (
            f"ADORA — Xác nhận đơn dịch vụ mô phỏng\n\n"
            f"Xin chào {name},\n"
            f"Mã đơn hàng: {order_id}\n"
            f"Hành trình: {journey_title}\n"
            f"Dịch vụ: {service_name}\n"
            f"Số tiền mô phỏng: {amount_display}\n"
            "Trạng thái: pending_payment (chờ thanh toán mô phỏng).\n\n"
            "Lưu ý: Giao dịch mô phỏng nội bộ — không thu tiền thật, không phải hóa đơn thuế."
        )
        return RenderedEmail(
            category=category,
            template_code="order_confirmation",
            template_version=TEMPLATE_VERSION,
            subject=subject,
            html_content=_wrap_shell(
                eyebrow="Đơn dịch vụ mô phỏng · ADORA",
                headline="Đã tiếp nhận đơn dịch vụ của bạn",
                preheader=f"Đơn mô phỏng {order_id[:8].upper()} ({amount_display}) đã được khởi tạo.",
                body_html=body_html,
                footer_note="Giao dịch mô phỏng nội bộ ADORA — không phải hóa đơn thuế hay xác nhận đặt chỗ thật.",
            ),
            text_content=text_content,
        )

    if category == "payment_fulfillment":
        order_id = str(variables.get("order_id") or "")
        tx_id = str(variables.get("transaction_id") or "")
        service_name = str(variables.get("service_name") or "Dịch vụ lập kế hoạch ADORA (Demo)")
        amount_display = _format_vnd(variables.get("amount_vnd", 100000))
        paid_at = str(variables.get("paid_at_display") or "")
        included_docs = list(variables.get("included_documents") or [])
        docs_html = (
            "".join(f'<li style="margin:4px 0;">{_esc(doc)}</li>' for doc in included_docs)
            or "<li>Biên nhận giao dịch mô phỏng (PDF)</li>"
        )
        subject = (
            f"ADORA — Xác nhận thanh toán mô phỏng & Hồ sơ Travel Dossier #{order_id[:8].upper()}"
        )
        body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Giao dịch mô phỏng cho đơn dịch vụ lập kế hoạch ADORA của bạn đã hoàn tất thành công. Các tài liệu bất biến của đơn hàng được đính kèm trực tiếp trong thư này.</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0;background-color:#F4F0E6;border:1px solid #D7B679;border-radius:8px;">
  <tr>
    <td style="padding:18px 20px;font-size:14px;line-height:1.75;color:#17271E;">
      <strong>Trạng thái giao dịch:</strong> <span style="color:#1B5E20;font-weight:700;">Đã thanh toán mô phỏng (paid_demo)</span><br />
      <strong>Mã đơn hàng:</strong> <code>{_esc(order_id)}</code><br />
      <strong>Mã giao dịch mô phỏng:</strong> <code>{_esc(tx_id)}</code><br />
      <strong>Dịch vụ:</strong> {_esc(service_name)}<br />
      <strong>Số tiền (mô phỏng):</strong> <strong>{_esc(amount_display)}</strong><br />
      <strong>Thời điểm ghi nhận:</strong> {_esc(paid_at)}
    </td>
  </tr>
</table>
<p style="margin:0 0 8px 0;font-size:14px;font-weight:600;color:#17271E;">Tài liệu đi kèm:</p>
<ul style="margin:0 0 16px 0;padding-left:20px;font-size:14px;line-height:1.6;color:#27352D;">{docs_html}</ul>
<p style="margin:0;font-size:13px;line-height:1.6;color:#5A665F;"><strong>Công bố bắt buộc:</strong> Biên nhận đính kèm là <strong>chứng từ giao dịch mô phỏng nội bộ</strong>, <strong>không phải hóa đơn thuế VAT hợp pháp</strong>, không phát sinh thu tiền thật và không đại diện cho vé máy bay/xe khách hay đặt phòng khách sạn thực tế.</p>
"""
        text_content = (
            f"ADORA — Xác nhận thanh toán mô phỏng & Bàn giao tài liệu\n\n"
            f"Xin chào {name},\n"
            f"Trạng thái: Đã thanh toán mô phỏng (paid_demo)\n"
            f"Mã đơn hàng: {order_id}\n"
            f"Mã giao dịch mô phỏng: {tx_id}\n"
            f"Dịch vụ: {service_name}\n"
            f"Số tiền mô phỏng: {amount_display}\n"
            f"Thời điểm: {paid_at}\n"
            "Tài liệu đi kèm: " + ", ".join(str(d) for d in included_docs) + "\n\n"
            "Công bố: Giao dịch mô phỏng nội bộ — KHÔNG phải hóa đơn thuế hợp pháp, không thu tiền thật."
        )
        return RenderedEmail(
            category=category,
            template_code="payment_fulfillment",
            template_version=TEMPLATE_VERSION,
            subject=subject,
            html_content=_wrap_shell(
                eyebrow="Hoàn tất thanh toán mô phỏng & Tài liệu",
                headline="Hồ sơ Travel Dossier của bạn đã sẵn sàng",
                preheader=f"Đơn mô phỏng {order_id[:8].upper()} ({amount_display}) đã hoàn tất kèm tài liệu PDF.",
                body_html=body_html,
                footer_note="Biên nhận mô phỏng ADORA không phải hóa đơn thuế VAT và không đại diện cho giao dịch tiền thật.",
            ),
            text_content=text_content,
        )

    # order_cancellation
    order_id = str(variables.get("order_id") or "")
    service_name = str(variables.get("service_name") or "Dịch vụ lập kế hoạch ADORA (Demo)")
    amount_display = _format_vnd(variables.get("amount_vnd", 100000))
    reason = str(
        variables.get("reason") or "Hủy theo yêu cầu trước khi hoàn tất thanh toán mô phỏng"
    )
    subject = f"ADORA — Xác nhận hủy đơn dịch vụ mô phỏng #{order_id[:8].upper()}"
    body_html = f"""
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Xin chào <strong>{_esc(name)}</strong>,</p>
<p style="margin:0 0 16px 0;font-size:15px;line-height:1.65;color:#27352D;">Đơn dịch vụ mô phỏng dưới đây đã được chuyển sang trạng thái <strong>Đã hủy (cancelled)</strong>.</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0;background-color:#F4F0E6;border:1px solid #DDD6C7;border-radius:8px;">
  <tr>
    <td style="padding:18px 20px;font-size:14px;line-height:1.75;color:#17271E;">
      <strong>Mã đơn hàng:</strong> <code>{_esc(order_id)}</code><br />
      <strong>Dịch vụ:</strong> {_esc(service_name)}<br />
      <strong>Giá trị tham chiếu:</strong> {_esc(amount_display)}<br />
      <strong>Lý do:</strong> {_esc(reason)}
    </td>
  </tr>
</table>
<p style="margin:0;font-size:13px;line-height:1.6;color:#5A665F;">Bản nháp hành trình của bạn vẫn được giữ nguyên trong Tài khoản cá nhân để bạn tiếp tục chỉnh sửa bất cứ lúc nào.</p>
"""
    text_content = (
        f"ADORA — Xác nhận hủy đơn dịch vụ mô phỏng\n\n"
        f"Xin chào {name},\n"
        f"Mã đơn hàng: {order_id}\n"
        f"Dịch vụ: {service_name}\n"
        f"Trạng thái: cancelled\n"
        f"Lý do: {reason}\n"
    )
    return RenderedEmail(
        category="order_cancellation",
        template_code="order_cancellation",
        template_version=TEMPLATE_VERSION,
        subject=subject,
        html_content=_wrap_shell(
            eyebrow="Thông báo hủy đơn mô phỏng",
            headline="Đơn dịch vụ mô phỏng đã được hủy",
            preheader=f"Đơn mô phỏng {order_id[:8].upper()} đã chuyển sang trạng thái đã hủy.",
            body_html=body_html,
            footer_note="Không phát sinh khoản thu thực tế nào đối với đơn dịch vụ mô phỏng đã hủy.",
        ),
        text_content=text_content,
    )


def render_synthetic_preview(category: EmailCategory) -> RenderedEmail:
    """Render a strictly synthetic preview for authorized Operations Studio staff."""
    samples: dict[EmailCategory, dict[str, Any]] = {
        "account_verification_otp": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "otp_code": "482916",
            "expiry_minutes": 10,
            "verify_url": "http://127.0.0.1:3141/verify-email",
        },
        "welcome_verified": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "account_url": "http://127.0.0.1:3141/account",
        },
        "password_reset": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "reset_url": "http://127.0.0.1:3141/reset-password?token=SYNTHETIC_PREVIEW_ONLY",
            "expiry_minutes": 30,
        },
        "password_changed": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "trigger_source": "Đặt lại mật khẩu qua liên kết khôi phục",
            "changed_at_display": "06/12/2026 · 09:30 (UTC+7)",
        },
        "order_confirmation": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "order_id": "00000000-0000-4000-8000-000000000101",
            "journey_title": "Đà Lạt 3 ngày nhịp chậm giữa rừng thông",
            "service_name": "Dịch vụ lập kế hoạch hành trình ADORA (Demo)",
            "amount_vnd": 100000,
        },
        "payment_fulfillment": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "order_id": "00000000-0000-4000-8000-000000000101",
            "transaction_id": "00000000-0000-4000-8000-000000000202",
            "service_name": "Dịch vụ lập kế hoạch hành trình ADORA (Demo)",
            "amount_vnd": 100000,
            "paid_at_display": "06/12/2026 · 09:35 (UTC+7)",
            "included_documents": [
                "ADORA-Travel-Pack-DEMO-00000000.pdf (Hồ sơ Travel Dossier bất biến)",
                "adora-demo-receipt-00000000.pdf (Biên nhận giao dịch mô phỏng — không phải hóa đơn thuế)",
            ],
        },
        "order_cancellation": {
            "recipient_name": "Nguyễn Minh Thư (Mẫu kiểm thử)",
            "order_id": "00000000-0000-4000-8000-000000000101",
            "service_name": "Dịch vụ lập kế hoạch hành trình ADORA (Demo)",
            "amount_vnd": 100000,
            "reason": "Khách hàng hủy trước khi thanh toán mô phỏng",
        },
    }
    return render_email_template(category, samples[category])
