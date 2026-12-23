"""Local demo ADORA-service order storage. Revision: 0003_service_commerce."""
from pathlib import Path
from alembic import op

revision = "0003_service_commerce"
down_revision = "0002_atelier"
branch_labels = None
depends_on = None


def upgrade():
    artifact = Path(__file__).resolve().parents[4] / "infrastructure/db/sql/0003_service_commerce.sql"
    op.execute(artifact.read_text(encoding="utf-8"))


def downgrade():
    op.execute("DROP TABLE adora.service_orders")
    op.execute("DROP FUNCTION adora.guard_service_order()")
