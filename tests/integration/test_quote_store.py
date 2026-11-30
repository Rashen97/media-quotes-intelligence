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
        read_quote_history,
        record_quote_check,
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
        quote_id = record_quote_check(engine, evidence, candidate)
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
    finally:
        engine.dispose()
