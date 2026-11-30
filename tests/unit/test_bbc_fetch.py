import httpx
import pytest

from media_quotes_intelligence.infrastructure.sources.bbc import (
    BBCArticleFetchError,
    BBCArticleFetchTimeout,
    fetch_bbc_article_html,
)


ARTICLE_URL = "https://www.bbc.co.uk/news/articles/c00000000001"


def test_fetch_returns_article_html() -> None:
    html = "<article><p>Curly punctuation: “We’ll continue.”</p></article>"

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == ARTICLE_URL
        return httpx.Response(
            200, text=html, headers={"Content-Type": "text/html; charset=utf-8"}
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert fetch_bbc_article_html(client, ARTICLE_URL) == html


def test_fetch_reports_timeout() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Test timeout", request=request)

    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        with pytest.raises(BBCArticleFetchTimeout):
            fetch_bbc_article_html(client, ARTICLE_URL)


@pytest.mark.parametrize("status_code", [302, 404])
def test_fetch_reports_http_status_without_following_redirects(status_code: int) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == ARTICLE_URL
        return httpx.Response(status_code, headers={"Location": "https://example.org/"})

    with httpx.Client(
        transport=httpx.MockTransport(respond), follow_redirects=True
    ) as client:
        with pytest.raises(BBCArticleFetchError) as error:
            fetch_bbc_article_html(client, ARTICLE_URL)
    assert error.value.status_code == status_code


def test_fetch_rejects_external_url_before_sending_request() -> None:
    def unexpected_request(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected request to {request.url}")

    with httpx.Client(transport=httpx.MockTransport(unexpected_request)) as client:
        with pytest.raises(BBCArticleFetchError, match="Expected a BBC UK article URL"):
            fetch_bbc_article_html(client, "https://example.org/news/articles/example")


@pytest.mark.parametrize(
    ("media_type", "body"),
    [("application/json", "{}"), ("text/html", " ")],
)
def test_fetch_rejects_invalid_html_response(media_type: str, body: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body, headers={"Content-Type": media_type})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(BBCArticleFetchError, match="Expected a nonempty HTML response"):
            fetch_bbc_article_html(client, ARTICLE_URL)
