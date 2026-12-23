"""Configuration and reference policy for VietQR payments."""

import hashlib
import re
import secrets
from dataclasses import asdict, dataclass
from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

from app.core.config import Settings

WEBHOOK_PATH = "/service-commerce/webhooks/sepay"
DEMO_AMOUNT: Literal[2000] = 2_000
TTL_MINUTES = 15
REFERENCE = re.compile(r"(?<![A-Za-z0-9])ADORA[A-Z0-9]{16}(?![A-Za-z0-9])", re.IGNORECASE)
# Some banking/wallet rails (e.g. Sacombank via NAPAS/MoMo) insert a single space inside the memo.
SPACED_REFERENCE = re.compile(
    r"(?<![A-Za-z0-9])ADORA(?: ?[A-Z0-9]){16}(?![A-Za-z0-9])", re.IGNORECASE
)
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
COMMERCIAL_BANK_CODES = frozenset({"ICB", "STB"})
# VietQR codes and BINs for the banks documented by SePay's webhook product.
BANKS = (
    ("ACB", "970416", "ACB"),
    ("BIDV", "970418", "BIDV"),
    ("KLB", "970452", "KienLongBank"),
    ("MB", "970422", "MBBank"),
    ("MSB", "970426", "MSB"),
    ("OCB", "970448", "OCB"),
    ("STB", "970403", "Sacombank"),
    ("SHBVN", "970424", "ShinhanBank"),
    ("TPB", "970423", "TPBank"),
    ("VCB", "970436", "Vietcombank"),
    ("ICB", "970415", "VietinBank"),
    ("VPB", "970432", "VPBank"),
)


def bank_identifier(value: str) -> str:
    return re.sub(r"[ -]", "", value.casefold())


@dataclass(frozen=True)
class ReceivingAccount:
    bank: str
    gateway: str
    number: str
    name: str

    def snapshot(self) -> dict[str, str]:
        return asdict(self)

    def transfer_description(self, reference: str) -> str:
        if not REFERENCE.fullmatch(reference) or reference != reference.upper():
            raise ValueError("Expected a canonical ADORA payment reference")
        return f"SEVQR {reference}" if self.bank == "ICB" else reference

    def qr_url(self, reference: str, amount: int) -> str:
        return "https://vietqr.app/img?" + urlencode(
            dict(
                acc=self.number,
                bank=self.bank,
                amount=amount,
                des=self.transfer_description(reference),
                template="qronly",
            )
        )


def account(settings: Settings) -> ReceivingAccount | None:
    configured_bank = bank_identifier(settings.sepay_bank_code)
    matched = next(
        (bank for bank in BANKS if configured_bank in {bank_identifier(alias) for alias in bank}),
        None,
    )
    if matched is None:
        return None
    bank, _, gateway = matched
    if settings.sepay_gateway and bank_identifier(settings.sepay_gateway) != bank_identifier(
        gateway
    ):
        return None
    number = settings.sepay_account_number
    name = settings.sepay_account_name
    key = settings.sepay_webhook_api_key.get_secret_value()
    if not (
        re.fullmatch(r"[A-Za-z0-9]{4,34}", number)
        and 2 <= len(name) <= 100
        and name.isprintable()
        and name == name.strip()
        and re.fullmatch(r"[!-~]{16,256}", key)
        and key
        not in (
            settings.jwt_signing_key.get_secret_value(),
            settings.origin_auth_secret.get_secret_value() if settings.origin_auth_secret else "",
        )
        and settings.sepay_payment_prefix == "ADORA"
    ):
        return None
    return ReceivingAccount(bank, gateway, number, name)


def quote_key(settings: Settings) -> bytes | None:
    value = settings.quote_signing_secret.get_secret_value()
    if (
        not re.fullmatch(r"[!-~]{43,256}", value)
        or value
        in {
            settings.sepay_webhook_api_key.get_secret_value(),
            settings.jwt_signing_key.get_secret_value(),
            settings.origin_auth_secret.get_secret_value() if settings.origin_auth_secret else "",
        }
        or settings.quote_ttl_minutes != str(TTL_MINUTES)
    ):
        return None
    return value.encode()


def demo_account(settings: Settings, owner: UUID) -> ReceivingAccount | None:
    if (
        settings.environment != "production"
        and settings.sepay_demo_enabled
        and settings.payment_demo_fixed_amount == str(DEMO_AMOUNT)
        and settings.sepay_webhook_enabled
        and owner in settings.sepay_demo_customer_ids
        and quote_key(settings) is not None
    ):
        return account(settings)
    return None


def commercial_account(settings: Settings) -> ReceivingAccount | None:
    if not (
        settings.commercial_payment_enabled
        and settings.sepay_webhook_enabled
        and quote_key(settings) is not None
    ):
        return None
    receiver = account(settings)
    if receiver is not None and receiver.bank in COMMERCIAL_BANK_CODES:
        return receiver
    return None


def new_reference() -> str:
    return "ADORA" + "".join(secrets.choice(ALPHABET) for _ in range(16))


def account_fingerprint(gateway: str, number: str) -> str:
    return hashlib.sha256(f"{bank_identifier(gateway)}:{number}".encode()).hexdigest()
