from pathlib import Path

import httpx

from media_quotes_intelligence.infrastructure.sources.bbc import (
    discover_bbc_article_urls,
    fetch_bbc_article_html,
    parse_bbc_article,
)
from media_quotes_intelligence.pipeline.quotes import (
    select_verbatim_quotes_from_paragraphs,
)


def test_discovers_fetches_and_verifies_bbc_article() -> None:
    fixtures = Path(__file__).resolve().parents[1] / "fixtures"
    topic_html = (fixtures / "bbc_topic.html").read_text(encoding="utf-8")
    article_html = (fixtures / "bbc_article.html").read_text(encoding="utf-8")

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://www.bbc.co.uk/news/articles/c00000000001"
        return httpx.Response(
            200,
            text=article_html,
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    article_url = discover_bbc_article_urls(topic_html)[0]
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        article = parse_bbc_article(fetch_bbc_article_html(client, article_url))

    candidates = ["“We’ll continue.”", "“We’ll stop.”"]
    assert select_verbatim_quotes_from_paragraphs(article.paragraphs, candidates) == [
        "“We’ll continue.”"
    ]
