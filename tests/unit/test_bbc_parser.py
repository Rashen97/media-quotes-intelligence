from datetime import UTC, datetime
from pathlib import Path

import pytest

from media_quotes_intelligence.infrastructure.sources.bbc import (
    BBCArticleParseError,
    parse_bbc_article,
)


@pytest.fixture
def bbc_html() -> str:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    return fixture.read_text(encoding="utf-8")


@pytest.mark.parametrize("article_type", ["NewsArticle", "ReportageNewsArticle"])
def test_parse_bbc_article(bbc_html: str, article_type: str) -> None:
    article = parse_bbc_article(bbc_html.replace('"NewsArticle"', f'"{article_type}"'))

    assert article.headline == "Fictional press briefing"
    assert article.published_at == datetime(2026, 11, 2, 9, 30, tzinfo=UTC)
    assert article.paragraphs == (
        "The spokesperson said, “We’ll continue.”",
        "The fictional briefing ended at noon.",
    )


@pytest.mark.parametrize(
    ("original", "replacement", "error"),
    [
        ('"NewsArticle"', '"WebPage"', "Missing supported article JSON-LD metadata"),
        ('"headline":', '"other":', "Missing article headline"),
        ('"datePublished":', '"other":', "Missing article publication timestamp"),
        ("2026-11-02T09:30:00Z", "invalid", "Invalid article publication timestamp"),
        ("2026-11-02T09:30:00Z", "2026-11-02T09:30:00", "lacks a time zone"),
        ("<article>", "<section>", "Missing article body paragraphs"),
    ],
)
def test_rejects_incomplete_article(
    bbc_html: str, original: str, replacement: str, error: str
) -> None:
    with pytest.raises(BBCArticleParseError, match=error):
        parse_bbc_article(bbc_html.replace(original, replacement))
