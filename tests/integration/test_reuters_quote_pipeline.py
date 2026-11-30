from pathlib import Path

from media_quotes_intelligence.infrastructure.sources.reuters import (
    parse_reuters_article,
)
from media_quotes_intelligence.pipeline.quotes import (
    select_verbatim_quotes_from_paragraphs,
)


def test_verifies_quotes_from_reuters_fixture() -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "reuters_article.html"
    article = parse_reuters_article(fixture.read_text(encoding="utf-8"))
    candidates = [
        "“We’ll continue.”",
        "“We’ll stop.”",
        "continue.” The fictional briefing",
    ]

    assert select_verbatim_quotes_from_paragraphs(article.paragraphs, candidates) == [
        "“We’ll continue.”"
    ]
