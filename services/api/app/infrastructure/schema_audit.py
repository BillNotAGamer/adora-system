"""Meaningful ORM-to-PostgreSQL compatibility checks for the ADORA baseline."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import CheckConstraint, Connection, UniqueConstraint, inspect, text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.domain.models import SCHEMA_NAME, Base

EXPECTED_REVISION = "0013_commercial_payment"
SEPAY_REVISIONS = {EXPECTED_REVISION, "0012_sepay_demo"}
PRE_SEPAY_REVISION = "0011_survey_discovery_ai"
EXPECTED_TABLE_COUNT = 56
SEPAY_ORDER_COLUMNS = {
    "payment_mode",
    "grand_total",
    "charge_amount",
    "received_amount",
    "payment_reference",
    "payment_terms",
    "payment_expires_at",
    "pricing_snapshot",
}

CRITICAL_FOREIGN_KEYS: dict[str, set[tuple[tuple[str, ...], str, tuple[str, ...]]]] = {
    "service_orders": {(("journey_id", "user_id"), "atelier_sessions", ("id", "user_id"))},
    "bookings": {
        (("quote_id", "user_id"), "booking_quotes", ("id", "user_id")),
    },
    "booking_items": {
        (("booking_id", "quote_id"), "bookings", ("id", "quote_id")),
        (
            ("quote_item_id", "quote_id", "inventory_slot_id"),
            "booking_quote_items",
            ("id", "quote_id", "inventory_slot_id"),
        ),
    },
    "inventory_holds": {
        (("booking_item_id", "inventory_slot_id"), "booking_items", ("id", "inventory_slot_id")),
    },
    "atelier_sessions": {
        (("active_itinerary_id", "user_id"), "itineraries", ("id", "user_id")),
    },
    "itinerary_revisions": {
        (("session_id", "owner_user_id"), "atelier_sessions", ("id", "user_id")),
        (("itinerary_id", "owner_user_id"), "itineraries", ("id", "user_id")),
    },
    "ai_generation_logs": {
        (("session_id", "user_id"), "atelier_sessions", ("id", "user_id")),
    },
}

V204_TABLES = {
    "admin_roles",
    "staff_role_assignments",
    "cms_catalog_publications",
    "cms_editorial_entries",
    "cms_media_assets",
    "cms_media_variants",
    "cms_media_revisions",
    "cms_source_governance",
    "cms_transport_templates",
    "cms_accommodation_areas",
    "admin_ai_configs",
    "admin_ai_telemetry",
    "admin_service_catalog_versions",
    "admin_system_settings",
}

POST_V204_TABLES = {
    "email_outbox_messages",
    "email_outbox_events",
    "email_otp_challenges",
    "email_live_quota_ledger",
    "discovery_surveys",
    "ai_operational_usage",
}

V206_ADDED_COLUMNS: dict[str, set[str]] = {
    "users": {
        "tokens_valid_after",
        "preferred_language",
        "travel_preferences",
        "ai_consent_default",
    },
    "refresh_sessions": {
        "last_used_at",
        "client_label",
        "session_scope",
    },
}

ADDITIVE_TABLES = {
    *V204_TABLES,
    "auth_action_tokens",
    "service_order_journeys",
    "service_payment_attempts",
    "service_payment_events",
    "service_orders",
    "data_sources",
    "place_provenance",
    "pricing_profiles",
    "atelier_sessions",
    "atelier_messages",
    "itinerary_revisions",
}

CRITICAL_PARTIAL_INDEXES = {
    "uq_staff_active_role",
    "ix_staff_role_user_active",
    "uq_cms_single_published",
    "ix_auth_action_tokens_user_active",
    "uq_service_payment_pending",
    "uq_service_payment_success",
    "uq_users_email_ci",
    "ix_refresh_sessions_user_active",
    "ix_places_destination_category",
    "ix_inventory_offer_date",
    "ix_bookings_status_expiry",
    "ix_holds_expiring",
    "ix_holds_slot_active",
    "uq_one_settled_payment_per_booking",
    "uq_gateway_transaction",
    "ix_outbox_pending",
}


class SchemaDriftError(RuntimeError):
    """Raised when reflected PostgreSQL structures diverge from ORM metadata."""

    def __init__(self, findings: Collection[str]) -> None:
        self.findings = tuple(findings)
        super().__init__("Schema drift detected:\n- " + "\n- ".join(self.findings))


@dataclass(frozen=True)
class SchemaAuditResult:
    table_count: int
    revision: str
    checked_columns: int
    checked_foreign_keys: int
    checked_partial_indexes: int


def _type_family(value: Any) -> type[Any]:
    return value._type_affinity  # type: ignore[no-any-return]


def _audit_sync(
    connection: Connection, expected_revision: str = "0002_atelier"
) -> SchemaAuditResult:
    inspector = inspect(connection)
    findings: list[str] = []
    model_tables = {table.name: table for table in Base.metadata.tables.values()}
    if expected_revision not in SEPAY_REVISIONS:
        model_tables.pop("service_bank_transfers", None)
    if expected_revision not in {*SEPAY_REVISIONS, PRE_SEPAY_REVISION}:
        for table_name in (*V204_TABLES, *POST_V204_TABLES):
            model_tables.pop(table_name, None)
    if expected_revision not in {
        *SEPAY_REVISIONS,
        PRE_SEPAY_REVISION,
        "0006_customer_account_lifecycle",
    }:
        model_tables.pop("auth_action_tokens", None)
    if expected_revision not in {
        *SEPAY_REVISIONS,
        PRE_SEPAY_REVISION,
        "0006_customer_account_lifecycle",
        "0005_travel_pack",
    }:
        model_tables.pop("service_order_journeys", None)
    if expected_revision in {"0002_atelier", "0003_service_commerce"}:
        model_tables.pop("service_payment_attempts", None)
        model_tables.pop("service_payment_events", None)
    if expected_revision == "0002_atelier":
        model_tables.pop("service_orders", None)
    elif expected_revision not in {
        *SEPAY_REVISIONS,
        PRE_SEPAY_REVISION,
        "0006_customer_account_lifecycle",
        "0005_travel_pack",
        "0003_service_commerce",
        "0004_demo_payments",
    }:
        raise SchemaDriftError(["Unsupported schema audit revision"])
    expected_count = {
        "0002_atelier": 30,
        "0003_service_commerce": 31,
        "0004_demo_payments": 33,
        "0005_travel_pack": 34,
        "0006_customer_account_lifecycle": 35,
        PRE_SEPAY_REVISION: 55,
    }.get(expected_revision, EXPECTED_TABLE_COUNT)
    database_tables = set(inspector.get_table_names(schema=SCHEMA_NAME))

    if database_tables != set(model_tables):
        missing_tables = sorted(set(model_tables) - database_tables)
        unexpected = sorted(database_tables - set(model_tables))
        findings.append(f"table set differs; missing={missing_tables}, unexpected={unexpected}")
    if len(model_tables) != expected_count:
        findings.append(f"metadata maps {len(model_tables)} tables, expected {expected_count}")

    checked_columns = 0
    for table_name, model_table in model_tables.items():
        if table_name not in database_tables:
            continue
        reflected_columns = {
            column["name"]: column
            for column in inspector.get_columns(table_name, schema=SCHEMA_NAME)
        }
        excluded_cols = (
            V206_ADDED_COLUMNS.get(table_name, set())
            if expected_revision
            not in {*SEPAY_REVISIONS, PRE_SEPAY_REVISION, "0006_customer_account_lifecycle"}
            else set()
        )
        if table_name == "service_orders" and expected_revision not in SEPAY_REVISIONS:
            excluded_cols = excluded_cols | SEPAY_ORDER_COLUMNS
        expected_model_cols = {
            c.name: c for c in model_table.columns if c.name not in excluded_cols
        }
        if set(reflected_columns) != set(expected_model_cols.keys()):
            findings.append(f"{table_name}: column names differ")
            continue
        for model_column in expected_model_cols.values():
            reflected = reflected_columns[model_column.name]
            checked_columns += 1
            # PostgreSQL reports generated columns as nullable even though their
            # expression is non-null for rows accepted by the baseline checks.
            if (
                bool(reflected["nullable"]) != bool(model_column.nullable)
                and model_column.name != "line_total_vnd"
            ):
                findings.append(f"{table_name}.{model_column.name}: nullability differs")
            if _type_family(reflected["type"]) is not _type_family(model_column.type):
                findings.append(
                    f"{table_name}.{model_column.name}: type differs "
                    f"({reflected['type']} vs {model_column.type})"
                )
            model_generated = model_column.server_default is not None
            reflected_generated = reflected.get("default") is not None or reflected.get("computed")
            if model_generated != bool(reflected_generated):
                findings.append(
                    f"{table_name}.{model_column.name}: generated/default state differs"
                )

        model_pk = tuple(column.name for column in model_table.primary_key.columns)
        reflected_pk = tuple(
            inspector.get_pk_constraint(table_name, schema=SCHEMA_NAME)["constrained_columns"]
        )
        if model_pk != reflected_pk:
            findings.append(f"{table_name}: primary key differs ({model_pk} vs {reflected_pk})")

    checked_foreign_keys = 0
    for table_name, expected_keys in CRITICAL_FOREIGN_KEYS.items():
        if expected_revision == "0002_atelier" and table_name == "service_orders":
            continue
        reflected_keys = {
            (
                tuple(item["constrained_columns"]),
                item["referred_table"],
                tuple(item["referred_columns"]),
            )
            for item in inspector.get_foreign_keys(table_name, schema=SCHEMA_NAME)
        }
        checked_foreign_keys += len(expected_keys)
        missing_keys = expected_keys - reflected_keys
        if missing_keys:
            findings.append(f"{table_name}: missing critical foreign keys {sorted(missing_keys)}")

    all_indexes: dict[str, Any] = {}
    for table_name in database_tables:
        for reflected_index in inspector.get_indexes(table_name, schema=SCHEMA_NAME):
            reflected_name = reflected_index["name"]
            if reflected_name is not None:
                all_indexes[reflected_name] = reflected_index
    critical_indexes = set(CRITICAL_PARTIAL_INDEXES)
    if expected_revision not in SEPAY_REVISIONS:
        critical_indexes.discard("uq_staff_active_role")
        critical_indexes.discard("ix_staff_role_user_active")
        critical_indexes.discard("uq_cms_single_published")
    if expected_revision not in {*SEPAY_REVISIONS, "0006_customer_account_lifecycle"}:
        critical_indexes.discard("ix_auth_action_tokens_user_active")
    if expected_revision not in {
        *SEPAY_REVISIONS,
        "0006_customer_account_lifecycle",
        "0005_travel_pack",
        "0004_demo_payments",
    }:
        critical_indexes.discard("uq_service_payment_pending")
        critical_indexes.discard("uq_service_payment_success")
    for index_name in critical_indexes:
        index_info: Any = all_indexes.get(index_name)
        if index_info is None:
            findings.append(f"missing critical index {index_name}")
            continue
        if index_name == "uq_users_email_ci":
            if not index_info.get("unique"):
                findings.append("uq_users_email_ci is not unique")
            continue
        predicate = index_info.get("dialect_options", {}).get("postgresql_where")
        if not predicate:
            findings.append(f"{index_name} is not reflected as a partial index")

    for table_name in ADDITIVE_TABLES & database_tables:
        model = model_tables[table_name]
        unique_columns = {
            tuple(item["column_names"])
            for item in inspector.get_unique_constraints(table_name, schema=SCHEMA_NAME)
        }
        for constraint in model.constraints:
            if (
                isinstance(constraint, UniqueConstraint)
                and tuple(column.name for column in constraint.columns) not in unique_columns
            ):
                findings.append(f"{table_name}: missing unique constraint {constraint.name}")
        reflected_checks = {
            item["name"] for item in inspector.get_check_constraints(table_name, schema=SCHEMA_NAME)
        }
        for constraint in model.constraints:
            if isinstance(constraint, CheckConstraint) and constraint.name not in reflected_checks:
                findings.append(f"{table_name}: missing check {constraint.name}")
        for index in model.indexes:
            if (
                index.name == "uq_service_order_commercial_journey_revision"
                and expected_revision != EXPECTED_REVISION
            ):
                continue
            additional_index: Any = all_indexes.get(str(index.name))
            expected_columns = [column.name for column in index.columns]
            if additional_index is None or additional_index["column_names"] != expected_columns:
                findings.append(f"{table_name}: index {index.name} differs")

    triggers = connection.execute(
        text(
            "SELECT c.relname, pg_get_triggerdef(t.oid) FROM pg_trigger t "
            "JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='adora' AND NOT t.tgisinternal AND t.tgenabled='O'"
        )
    ).all()
    if expected_revision == EXPECTED_REVISION:
        commercial_index = all_indexes.get("uq_service_order_commercial_journey_revision")
        if not commercial_index or not commercial_index.get("unique"):
            findings.append("service_orders: commercial order uniqueness index absent")
        if not any(
            name == "service_bank_transfers" and "guard_service_transfer_amount" in definition
            for name, definition in triggers
        ):
            findings.append("service_bank_transfers: confirmed amount trigger absent or disabled")
    for table_name in ("itinerary_revisions", "pricing_profiles"):
        if not any(
            name == table_name
            and "BEFORE" in definition
            and "DELETE" in definition
            and "UPDATE" in definition
            and "reject_versioned_mutation" in definition
            for name, definition in triggers
        ):
            findings.append(f"{table_name}: append-only trigger absent or disabled")
    if expected_revision in {
        *SEPAY_REVISIONS,
        "0006_customer_account_lifecycle",
        "0005_travel_pack",
    } and not any(
        name == "service_orders"
        and "BEFORE" in definition
        and "UPDATE" in definition
        and "guard_service_order" in definition
        for name, definition in triggers
    ):
        findings.append("service_orders: immutable state/snapshot trigger absent or disabled")

    if expected_revision in {
        *SEPAY_REVISIONS,
        "0006_customer_account_lifecycle",
        "0005_travel_pack",
    }:
        for table_name, function in (
            ("service_order_journeys", "guard_order_journey"),
            ("service_payment_attempts", "guard_service_payment_attempt"),
            ("service_payment_events", "guard_service_payment_event"),
        ):
            if not any(
                name == table_name and function in definition and "BEFORE" in definition
                for name, definition in triggers
            ):
                findings.append(f"{table_name}: simulation guard absent or disabled")
    for table_name, column_name in (("destinations", "center"), ("places", "location")):
        column = next(
            item
            for item in inspector.get_columns(table_name, schema=SCHEMA_NAME)
            if item["name"] == column_name
        )
        column_type = column["type"]
        if not isinstance(column_type, Geography):
            findings.append(f"{table_name}.{column_name} is not Geography")
        elif column_type.geometry_type != "POINT" or column_type.srid != 4326:
            findings.append(f"{table_name}.{column_name} geography attributes differ")

    for table_name in ("booking_quote_items", "booking_items"):
        line_total = next(
            item
            for item in inspector.get_columns(table_name, schema=SCHEMA_NAME)
            if item["name"] == "line_total_vnd"
        )
        computed: Any = line_total.get("computed") or {}
        expression = str(computed.get("sqltext", "")).replace(" ", "")
        if "quantity" not in expression or "unit_price_vnd" not in expression:
            findings.append(f"{table_name}.line_total_vnd computed expression differs")

    revision = connection.execute(
        text("SELECT version_num FROM public.alembic_version")
    ).scalar_one()
    if revision != expected_revision:
        findings.append(f"Alembic revision is {revision}, expected {expected_revision}")

    if findings:
        raise SchemaDriftError(findings)
    return SchemaAuditResult(
        table_count=len(database_tables),
        revision=revision,
        checked_columns=checked_columns,
        checked_foreign_keys=checked_foreign_keys,
        checked_partial_indexes=len(critical_indexes),
    )


async def audit_schema(connection: AsyncConnection) -> SchemaAuditResult:
    """Reflect PostgreSQL and fail on meaningful baseline incompatibilities."""

    return await connection.run_sync(_audit_sync, EXPECTED_REVISION)
