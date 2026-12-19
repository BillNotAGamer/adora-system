"""Local target guards and static migration/metadata contract tests; no cloud requests."""

import re
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.domain.models import Base
from app.infrastructure.database_safety import attest_disposable, validate_local_target
from scripts.attest_ci_database import main as attest_ci


def test_ci_marker_cannot_be_issued_by_local_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(ValueError, match="hosted CI"):
        attest_ci()


@pytest.mark.parametrize(
    "value",
    [
        "postgresql+psycopg://user:example@db.example.supabase.co:5432/postgres",
        "postgresql+psycopg://user:example@127.0.0.1:5432/adora",
        "postgresql+psycopg://user:example@127.0.0.1/adora_pe01_test?host=remote.example",
        "postgresql+psycopg://user:example@localhost/adora_pe01_test",
        "postgresql://user:example@127.0.0.1/adora_pe01_test",
        "not a URL",
    ],
)
def test_migration_target_rejects_ambiguous_or_remote(value: str) -> None:
    with pytest.raises(ValueError) as error:
        validate_local_target(value)
    assert value not in str(error.value)


def test_explicit_loopback_target_and_attestation(monkeypatch: pytest.MonkeyPatch) -> None:
    validate_local_target("postgresql+psycopg://user:example@127.0.0.1:16549/adora_pe01_test")

    class ReadonlyProbe:
        def scalar(self, statement: object) -> str:
            return "an unmarked database"

    monkeypatch.setenv("ADORA_DISPOSABLE_TOKEN", "a" * 32)
    with pytest.raises(ValueError, match="attestation"):
        attest_disposable(ReadonlyProbe())  # type: ignore[arg-type]
    monkeypatch.delenv("ADORA_DISPOSABLE_TOKEN")
    with pytest.raises(ValueError, match="token"):
        attest_disposable(ReadonlyProbe())  # type: ignore[arg-type]


def test_single_additive_revision_and_static_ddl() -> None:
    service = Path(__file__).resolve().parents[1]
    configuration = Config(str(service / "alembic.ini"))
    configuration.set_main_option("script_location", str(service / "alembic"))
    scripts = ScriptDirectory.from_config(configuration)
    assert scripts.get_heads() == ["0013_commercial_payment"]
    sepay = scripts.get_revision("0012_sepay_demo")
    assert sepay is not None and sepay.down_revision == "0011_survey_discovery_ai"
    survey_ai = scripts.get_revision("0011_survey_discovery_ai")
    assert survey_ai is not None and survey_ai.down_revision == "0010_cloud_media_assets"
    cloud_media = scripts.get_revision("0010_cloud_media_assets")
    assert cloud_media is not None and cloud_media.down_revision == "0009_email_live_campaign_quota"
    campaign_ops = scripts.get_revision("0009_email_live_campaign_quota")
    assert campaign_ops is not None and campaign_ops.down_revision == "0008_transactional_email"
    email_ops = scripts.get_revision("0008_transactional_email")
    assert email_ops is not None and email_ops.down_revision == "0007_admin_operations"
    admin_ops = scripts.get_revision("0007_admin_operations")
    assert admin_ops is not None and admin_ops.down_revision == "0006_customer_account_lifecycle"
    account = scripts.get_revision("0006_customer_account_lifecycle")
    assert account is not None and account.down_revision == "0005_travel_pack"
    pack = scripts.get_revision("0005_travel_pack")
    assert pack is not None and pack.down_revision == "0004_demo_payments"
    payment = scripts.get_revision("0004_demo_payments")
    assert payment is not None and payment.down_revision == "0003_service_commerce"
    commerce = scripts.get_revision("0003_service_commerce")
    assert commerce is not None and commerce.down_revision == "0002_atelier"
    revision = scripts.get_revision("0002_atelier")
    assert revision is not None and revision.down_revision == "0001_adora"
    names = {
        "data_sources",
        "place_provenance",
        "pricing_profiles",
        "atelier_sessions",
        "atelier_messages",
        "itinerary_revisions",
    }
    for name in names:
        compiled = str(
            CreateTable(Base.metadata.tables[f"adora.{name}"]).compile(dialect=postgresql.dialect())
        )
        artifact = service.parents[1] / "infrastructure/db/sql/0002_atelier_and_provenance.sql"
        block = (
            artifact.read_text(encoding="utf-8")
            .split(f"CREATE TABLE adora.{name} (", 1)[1]
            .split(";", 1)[0]
        )
        assert set(
            re.findall(
                r"^\s+([a-z_]\w*)\s+(?:UUID|TEXT|INTEGER|BIGINT|TIMESTAMP|JSONB)",
                block,
                re.MULTILINE,
            )
        ) == set(Base.metadata.tables[f"adora.{name}"].columns.keys())
        normalized = " ".join(block.split())
        # Whitespace and constraint emission order are not schema semantics.
        for clause in compiled.splitlines():
            clause = clause.strip().rstrip(",")
            if clause and clause != ")" and not clause.startswith("CREATE TABLE"):
                assert " ".join(clause.split()) in normalized
    sql = artifact.read_text(encoding="utf-8")
    assert "BEFORE UPDATE OR DELETE" in sql
    for forbidden in ("adora.bookings", "adora.inventory_slots", "adora.payment_attempts"):
        assert f"ALTER TABLE {forbidden}" not in sql
