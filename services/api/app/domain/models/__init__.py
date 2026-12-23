"""Import every ORM mapping into one schema-qualified metadata registry."""

from app.domain.models.admin_ops import (
    AdminAiConfig,
    AdminAiTelemetry,
    AdminRole,
    AdminServiceCatalogVersion,
    AdminSystemSetting,
    CmsAccommodationArea,
    CmsCatalogPublication,
    CmsEditorialEntry,
    CmsMediaAsset,
    CmsMediaRevision,
    CmsMediaVariant,
    CmsSourceGovernance,
    CmsTransportTemplate,
    StaffRoleAssignment,
)
from app.domain.models.atelier import (
    AtelierMessage,
    AtelierSession,
    DataSource,
    ItineraryRevision,
    PlaceProvenance,
    PricingProfile,
)
from app.domain.models.base import SCHEMA_NAME, Base
from app.domain.models.booking import (
    Booking,
    BookingItem,
    BookingQuote,
    BookingQuoteItem,
    InventoryHold,
)
from app.domain.models.catalog import Destination, Place, PlaceMedia, ServiceOffer
from app.domain.models.discovery_survey import AiOperationalUsage, DiscoverySurvey
from app.domain.models.email_ops import (
    EmailLiveQuotaLedger,
    EmailOtpChallenge,
    EmailOutboxEvent,
    EmailOutboxMessage,
)
from app.domain.models.governance import AuditLog, IdempotencyRequest, OutboxEvent
from app.domain.models.identity import AuthActionToken, RefreshSession, User, UserRole
from app.domain.models.inventory import InventorySlot
from app.domain.models.itinerary import AIGenerationLog, Itinerary, ItineraryItem
from app.domain.models.order_journey import ServiceOrderJourney
from app.domain.models.partner import Partner, PartnerMembership
from app.domain.models.payment import PaymentAttempt, PaymentEvent, Voucher
from app.domain.models.service_order import ServiceOrder
from app.domain.models.service_payment import (
    ServiceBankTransfer,
    ServicePaymentAttempt,
    ServicePaymentEvent,
)

__all__ = [
    "AdminAiConfig",
    "AdminAiTelemetry",
    "AdminRole",
    "AdminServiceCatalogVersion",
    "AdminSystemSetting",
    "AiOperationalUsage",
    "CmsAccommodationArea",
    "CmsCatalogPublication",
    "CmsEditorialEntry",
    "CmsMediaAsset",
    "CmsMediaRevision",
    "CmsMediaVariant",
    "CmsSourceGovernance",
    "CmsTransportTemplate",
    "StaffRoleAssignment",
    "ServiceOrder",
    "ServiceOrderJourney",
    "ServiceBankTransfer",
    "ServicePaymentAttempt",
    "ServicePaymentEvent",
    "AtelierMessage",
    "AtelierSession",
    "DataSource",
    "ItineraryRevision",
    "PlaceProvenance",
    "PricingProfile",
    "AIGenerationLog",
    "AuditLog",
    "AuthActionToken",
    "Base",
    "Booking",
    "BookingItem",
    "BookingQuote",
    "BookingQuoteItem",
    "Destination",
    "DiscoverySurvey",
    "EmailLiveQuotaLedger",
    "EmailOtpChallenge",
    "EmailOutboxEvent",
    "EmailOutboxMessage",
    "IdempotencyRequest",
    "InventoryHold",
    "InventorySlot",
    "Itinerary",
    "ItineraryItem",
    "OutboxEvent",
    "Partner",
    "PartnerMembership",
    "PaymentAttempt",
    "PaymentEvent",
    "Place",
    "PlaceMedia",
    "RefreshSession",
    "SCHEMA_NAME",
    "ServiceOffer",
    "User",
    "UserRole",
    "Voucher",
]
