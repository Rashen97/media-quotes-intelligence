import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from media_quotes_intelligence.infrastructure.sources.bbc import parse_bbc_article


def test_persists_quote_and_reads_its_verification_history() -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    from sqlalchemy import create_engine, text

    from media_quotes_intelligence.infrastructure.quote_store import (
        ArticleEvidence,
        list_verified_quotes,
        read_quote_history,
        record_quote_check,
    )
    from media_quotes_intelligence.infrastructure.report_decision_store import (
        read_report_decision_history,
        record_report_decision,
    )

    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    parsed = parse_bbc_article(fixture.read_text(encoding="utf-8"))
    url = f"https://www.bbc.co.uk/news/articles/fixture-{uuid4().hex}"
    evidence = ArticleEvidence(
        source_slug="bbc",
        source_name="BBC",
        canonical_url=url,
        retrieved_url=url,
        retrieved_at=datetime.now(UTC),
        headline=parsed.headline,
        publication_name="BBC News",
        published_at=parsed.published_at,
        parser_version="bbc-fixture-v1",
        paragraphs=parsed.paragraphs,
    )
    engine = create_engine(database_url)
    try:
        candidate = "“We’ll continue.”"
        quote_id = record_quote_check(
            engine, evidence, candidate,
            relevance_reason="Fixture materiality check.", relevance_model="test-model",
        )
        assert quote_id is not None
        assert record_quote_check(engine, evidence, candidate) == quote_id
        assert record_quote_check(engine, evidence, "“We’ll stop.”") is None

        first, second = read_quote_history(engine, quote_id)
        assert first["run_id"] != second["run_id"]
        for check in (first, second):
            assert check["text"] == candidate
            assert check["source_name"] == "BBC"
            assert check["headline"] == parsed.headline
            assert check["publication_name"] == "BBC News"
            assert check["published_at"] == parsed.published_at
            assert check["canonical_url"] == url
            assert check["run_status"] == "succeeded"
            paragraph = parsed.paragraphs[check["paragraph_index"]]
            assert paragraph[check["start_offset"]:check["end_offset"]] == candidate
        with engine.connect() as connection:
            relevance = connection.execute(text("""
                SELECT outcome, details FROM processing_events
                WHERE run_id = :run_id AND stage = 'quote_relevance'
            """), {"run_id": first["run_id"]}).one()
            assert relevance == ("relevant", {
                "quote_id": quote_id, "reason": "Fixture materiality check.", "model": "test-model",
            })
            outcomes = connection.execute(text("""
                SELECT v.outcome, v.reason_code
                FROM quote_verifications v
                JOIN articles a ON a.id = v.article_id
                WHERE a.canonical_url = :url
                ORDER BY v.id
            """), {"url": url}).all()
        assert outcomes == [
            ("accepted", None),
            ("accepted", None),
            ("rejected", "no_exact_match"),
        ]

        first_decision = record_report_decision(
            engine, quote_id, category="International Support", superseded=False,
            reason="Matches the current assessment.", decided_by="fixture reviewer",
        )
        second_decision = record_report_decision(
            engine, quote_id, category="Peace Initiatives", superseded=True,
            reason="A later statement superseded the quote.", decided_by="fixture reviewer",
        )
        current, previous = read_report_decision_history(engine, quote_id)
        assert (current["id"], previous["id"]) == (second_decision, first_decision)
        assert current["category"] == "Peace Initiatives"
        assert current["superseded"] is True
        assert current["reason"] == "A later statement superseded the quote."
        assert current["decided_by"] == "fixture reviewer"
        assert current["decided_at"].utcoffset() is not None
        assert previous["category"] == "International Support"
        assert previous["superseded"] is False
        summary = next(
            row for row in list_verified_quotes(engine, limit=100, offset=0)
            if row["quote_id"] == quote_id
        )
        assert summary["text"] == candidate
        assert summary["category"] == "Peace Initiatives"
        assert summary["superseded"] is True
        with pytest.raises(ValueError, match="No verified quote"):
            record_report_decision(
                engine, 2**63 - 1, category="International Support", superseded=False,
                reason="Fixture.", decided_by="fixture reviewer",
            )
    finally:
        engine.dispose()
