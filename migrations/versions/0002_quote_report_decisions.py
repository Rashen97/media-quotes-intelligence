"""Record category and superseded decisions for verified quotes."""

import sqlalchemy as sa
from alembic import op

revision = "0002_quote_report_decisions"
down_revision = "0001_quote_persistence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "quote_report_decisions",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column(
            "quote_id", sa.BigInteger, sa.ForeignKey("quotes.id"), nullable=False
        ),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("superseded", sa.Boolean, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("decided_by", sa.Text, nullable=False),
        sa.Column(
            "decided_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("btrim(category) <> ''"),
        sa.CheckConstraint("btrim(reason) <> ''"),
        sa.CheckConstraint("btrim(decided_by) <> ''"),
    )
    op.create_index(
        "ix_quote_report_decisions_history",
        "quote_report_decisions",
        ["quote_id", sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_table("quote_report_decisions")
