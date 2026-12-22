from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_create_invoices_and_idempotency_records"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("freelancer_id", sa.String(length=255), nullable=False),
        sa.Column("invoice_number", sa.String(length=255), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("client_name", sa.String(length=255), nullable=False),
        sa.Column("client_email", sa.String(length=320), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("freelancer_id", "invoice_number", name="uq_invoices_freelancer_invoice_number"),
    )
    op.create_index("ix_invoices_freelancer_id", "invoices", ["freelancer_id"])
    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("freelancer_id", sa.String(length=255), nullable=False),
        sa.Column("operation", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("request_fingerprint", sa.Text(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("freelancer_id", "operation", "idempotency_key", name="uq_idempotency_records_freelancer_operation_key"),
    )
    op.create_index("ix_idempotency_records_invoice_id", "idempotency_records", ["invoice_id"])


def downgrade() -> None:
    op.drop_index("ix_idempotency_records_invoice_id", table_name="idempotency_records")
    op.drop_table("idempotency_records")
    op.drop_index("ix_invoices_freelancer_id", table_name="invoices")
    op.drop_table("invoices")
