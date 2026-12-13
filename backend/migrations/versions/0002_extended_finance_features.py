"""Add recurring movements, splits, attachments, contributions and AI history."""
import sqlalchemy as sa
from alembic import op
from app.db import Base
from app import models  # noqa: F401

revision = "0002_extended_finance_features"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def _add_column_if_missing(table: str, column: sa.Column) -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {item["name"] for item in inspector.get_columns(table)}
    if column.name not in existing:
        op.add_column(table, column)

def upgrade() -> None:
    _add_column_if_missing("users", sa.Column("profile_photo_url", sa.String(500), nullable=True))
    _add_column_if_missing("users", sa.Column("google_subject", sa.String(255), nullable=True))
    _add_column_if_missing("receipts", sa.Column("storage_key", sa.String(500), nullable=True))
    _add_column_if_missing("transactions", sa.Column("recurring_id", sa.Uuid(), nullable=True))
    _add_column_if_missing("savings_goals", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    Base.metadata.create_all(bind=op.get_bind())

def downgrade() -> None:
    # New tables are removed only when explicitly downgrading this feature revision.
    inspector = sa.inspect(op.get_bind())
    for table in ("ai_messages", "ai_conversations", "transaction_splits", "transaction_attachments", "budget_categories", "savings_contributions", "recurring_transactions"):
        if inspector.has_table(table):
            op.drop_table(table)
