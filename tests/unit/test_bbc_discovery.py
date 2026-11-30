from pathlib import Path

import pytest

from media_quotes_intelligence.infrastructure.sources.bbc import (
    discover_bbc_article_urls,
)


def test_discovers_unique_bbc_articles_in_page_order() -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_topic.html"

    assert discover_bbc_article_urls(fixture.read_text(encoding="utf-8")) == [
        "https://www.bbc.co.uk/news/articles/c00000000001",
        "https://www.bbc.co.uk/news/articles/c00000000002",
        "https://www.bbc.co.uk/news/articles/c00000000006",
    ]


@pytest.mark.parametrize(
    "href",
    [
        "",
        "http://[bad/news/articles/c00000000001",
        "https://www.bbc.co.uk.example.org/news/articles/c00000000001",
        "https://www.bbc.co.uk@example.org/news/articles/c00000000001",
        "ftp://www.bbc.co.uk/news/articles/c00000000001",
    ],
)
def test_skips_unsupported_links(href: str) -> None:
    assert discover_bbc_article_urls(f'<a href="{href}">Link</a>') == []
