from datetime import UTC, datetime
from pathlib import Path

import pytest

from media_quotes_intelligence.infrastructure.sources.reuters import (
    ReutersArticleParseError,
    parse_reuters_article,
)


@pytest.fixture
def reuters_html() -> str:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "reuters_article.html"
    return fixture.read_text(encoding="utf-8")


def test_parse_reuters_article(reuters_html: str) -> None:
    article = parse_reuters_article(reuters_html)

    assert article.headline == "Fictional Reuters-style briefing"
    assert article.published_at == datetime(2026, 11, 3, 8, 15, tzinfo=UTC)
    assert article.paragraphs == (
        "The spokesperson said, “We’ll continue.”",
        "The fictional briefing ended at noon.",
    )


@pytest.mark.parametrize(
    ("original", "replacement", "error"),
    [
        ("og:title", "og:other", "Missing article headline"),
        ("article:published_time", "article:other", "Missing article publication"),
        ("2026-11-03T10:15:00+02:00", "invalid", "Invalid article publication"),
        ("+02:00", "", "lacks a time zone"),
        ("data-testid", "data-other", "Missing article body paragraphs"),
    ],
)
def test_rejects_incomplete_article(
    reuters_html: str, original: str, replacement: str, error: str
) -> None:
    with pytest.raises(ReutersArticleParseError, match=error):
        parse_reuters_article(reuters_html.replace(original, replacement))
