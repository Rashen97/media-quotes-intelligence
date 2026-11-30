"""Create the quote persistence schema."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_quote_persistence"
down_revision = None
branch_labels = None
depends_on = None


def timestamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("slug", sa.Text, nullable=False, unique=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.CheckConstraint("btrim(slug) <> '' AND btrim(name) <> ''"),
    )
    op.create_table(
        "articles",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("source_id", sa.BigInteger, sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("canonical_url", sa.Text, nullable=False),
        sa.UniqueConstraint("source_id", "canonical_url"),
        sa.CheckConstraint("btrim(canonical_url) <> ''"),
    )
    op.create_table(
        "processing_runs",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        timestamp("started_at"),
        timestamp("finished_at", nullable=True),
        sa.Column("status", sa.Text, nullable=False),
        sa.CheckConstraint("status IN ('running', 'succeeded', 'partial', 'failed')"),
        sa.CheckConstraint(
            "(status = 'running' AND finished_at IS NULL) OR "
            "(status <> 'running' AND finished_at IS NOT NULL AND finished_at >= started_at)"
        ),
    )
    op.create_table(
        "article_retrievals",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("article_id", sa.BigInteger, sa.ForeignKey("articles.id"), nullable=False),
        sa.Column("run_id", sa.BigInteger, sa.ForeignKey("processing_runs.id"), nullable=False),
        timestamp("retrieved_at"),
        sa.Column("retrieved_url", sa.Text, nullable=False),
        sa.Column("headline", sa.Text, nullable=False),
        sa.Column("publication_name", sa.Text, nullable=False),
        timestamp("published_at"),
        sa.Column("parser_version", sa.Text, nullable=False),
        sa.Column("body_sha256", sa.LargeBinary, nullable=False),
        sa.UniqueConstraint("article_id", "id"),
        sa.CheckConstraint("octet_length(body_sha256) = 32"),
        sa.CheckConstraint(
            "btrim(retrieved_url) <> '' AND btrim(headline) <> '' AND "
            "btrim(publication_name) <> '' AND btrim(parser_version) <> ''"
        ),
    )
    op.create_table(
        "quotes",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("article_id", sa.BigInteger, sa.ForeignKey("articles.id"), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("text_sha256", sa.LargeBinary, nullable=False),
        timestamp("extracted_at"),
        sa.UniqueConstraint("article_id", "id"),
        sa.UniqueConstraint("article_id", "text_sha256"),
        sa.CheckConstraint("text ~ '[^[:space:]]'"),
        sa.CheckConstraint("octet_length(text_sha256) = 32"),
    )
    op.create_table(
        "quote_verifications",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("article_id", sa.BigInteger, nullable=False),
        sa.Column("quote_id", sa.BigInteger),
        sa.Column("retrieval_id", sa.BigInteger, nullable=False),
        timestamp("checked_at"),
        sa.Column("verifier_version", sa.Text, nullable=False),
        sa.Column("outcome", sa.Text, nullable=False),
        sa.Column("reason_code", sa.Text),
        sa.Column("candidate_sha256", sa.LargeBinary),
        sa.Column("paragraph_index", sa.Integer),
        sa.Column("start_offset", sa.Integer),
        sa.Column("end_offset", sa.Integer),
        sa.ForeignKeyConstraint(["article_id", "quote_id"], ["quotes.article_id", "quotes.id"]),
        sa.ForeignKeyConstraint(
            ["article_id", "retrieval_id"], ["article_retrievals.article_id", "article_retrievals.id"]
        ),
        sa.CheckConstraint("btrim(verifier_version) <> ''"),
        sa.CheckConstraint(
            "(outcome = 'accepted' AND quote_id IS NOT NULL AND reason_code IS NULL "
            "AND candidate_sha256 IS NULL AND paragraph_index IS NOT NULL "
            "AND start_offset IS NOT NULL AND end_offset IS NOT NULL "
            "AND paragraph_index >= 0 AND start_offset >= 0 AND end_offset > start_offset) OR "
            "(outcome = 'rejected' AND quote_id IS NULL AND reason_code IS NOT NULL "
            "AND btrim(reason_code) <> '' AND candidate_sha256 IS NOT NULL "
            "AND octet_length(candidate_sha256) = 32 AND paragraph_index IS NULL "
            "AND start_offset IS NULL AND end_offset IS NULL)",
            name="ck_quote_verifications_outcome_fields",
        ),
    )
    op.create_table(
        "processing_events",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("run_id", sa.BigInteger, sa.ForeignKey("processing_runs.id"), nullable=False),
        sa.Column("source_id", sa.BigInteger, sa.ForeignKey("sources.id")),
        sa.Column("article_id", sa.BigInteger, sa.ForeignKey("articles.id")),
        timestamp("occurred_at"),
        sa.Column("stage", sa.Text, nullable=False),
        sa.Column("outcome", sa.Text, nullable=False),
        sa.Column("details", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index("ix_article_retrievals_published_at", "article_retrievals", ["published_at"])
    op.create_index("ix_quote_verifications_quote_id", "quote_verifications", ["quote_id"])
    op.create_index("ix_processing_events_run_id", "processing_events", ["run_id"])


def downgrade() -> None:
    op.drop_table("processing_events")
    op.drop_table("quote_verifications")
    op.drop_table("quotes")
    op.drop_table("article_retrievals")
    op.drop_table("processing_runs")
    op.drop_table("articles")
    op.drop_table("sources")
