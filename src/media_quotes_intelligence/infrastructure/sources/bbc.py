import json
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup


ARTICLE_METADATA_TYPES = ("NewsArticle", "ReportageNewsArticle")
BBC_NEWS_ORIGIN = "https://www.bbc.co.uk"
BBC_NEWS_HOSTS = {"www.bbc.co.uk", "bbc.co.uk", "www.bbc.com", "bbc.com"}
ARTICLE_PATH = re.compile(r"/news/articles/([a-z0-9]+)/?")


class BBCArticleParseError(ValueError):
    """Required BBC article content could not be parsed."""


class BBCArticleFetchError(RuntimeError):
    """The fetcher could not obtain BBC article HTML."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class BBCArticleFetchTimeout(BBCArticleFetchError):
    """The BBC request timed out."""


@dataclass(frozen=True)
class BBCArticle:
    headline: str
    published_at: datetime
    paragraphs: tuple[str, ...]


def discover_bbc_article_urls(html: str) -> list[str]:
    """Extract unique BBC News article URLs in page order."""
    document = BeautifulSoup(html, "html.parser")
    urls: dict[str, None] = {}
    for anchor in document.select("a[href]"):
        href = anchor.get("href")
        if not isinstance(href, str) or not href.strip():
            continue
        try:
            url = urlsplit(urljoin(f"{BBC_NEWS_ORIGIN}/", href))
        except ValueError:
            continue
        if url.scheme not in {"https", "http"} or url.netloc.lower() not in BBC_NEWS_HOSTS:
            continue
        match = ARTICLE_PATH.fullmatch(url.path)
        if match:
            urls[f"{BBC_NEWS_ORIGIN}/news/articles/{match[1]}"] = None
    return list(urls)


def fetch_bbc_article_html(client: httpx.Client, url: str) -> str:
    """Fetch a BBC UK article URL produced by discovery using a supplied client."""
    if not url.startswith(BBC_NEWS_ORIGIN) or not ARTICLE_PATH.fullmatch(
        url.removeprefix(BBC_NEWS_ORIGIN)
    ):
        raise BBCArticleFetchError("Expected a BBC UK article URL")

    try:
        response = client.get(url, timeout=10.0, follow_redirects=False)
        response.raise_for_status()
    except httpx.TimeoutException as error:
        raise BBCArticleFetchTimeout("BBC article request timed out") from error
    except httpx.HTTPStatusError as error:
        status_code = error.response.status_code
        raise BBCArticleFetchError(
            f"BBC article request returned HTTP {status_code}",
            status_code=status_code,
        ) from error
    except httpx.RequestError as error:
        raise BBCArticleFetchError("BBC article request failed") from error

    media_type = response.headers.get("content-type", "").partition(";")[0]
    if media_type.strip().lower() != "text/html" or not response.text.strip():
        raise BBCArticleFetchError("Expected a nonempty HTML response")
    return response.text


def parse_bbc_article(html: str) -> BBCArticle:
    """Extract metadata and paragraphs from BBC-style article HTML."""
    document = BeautifulSoup(html, "html.parser")
    for script in document.select('script[type="application/ld+json"]'):
        try:
            metadata = json.loads(script.get_text())
        except json.JSONDecodeError:
            continue
        if isinstance(metadata, dict) and metadata.get("@type") in ARTICLE_METADATA_TYPES:
            break
    else:
        raise BBCArticleParseError("Missing supported article JSON-LD metadata")

    headline = metadata.get("headline")
    if not isinstance(headline, str) or not headline.strip():
        raise BBCArticleParseError("Missing article headline")

    published = metadata.get("datePublished")
    if not isinstance(published, str):
        raise BBCArticleParseError("Missing article publication timestamp")
    try:
        published_at = datetime.fromisoformat(published)
    except ValueError as error:
        raise BBCArticleParseError("Invalid article publication timestamp") from error
    if published_at.utcoffset() is None:
        raise BBCArticleParseError("Article publication timestamp lacks a time zone")

    paragraphs = tuple(
        text
        for paragraph in document.select("article p")
        if (text := paragraph.get_text()).strip()
    )
    if not paragraphs:
        raise BBCArticleParseError("Missing article body paragraphs")

    return BBCArticle(headline, published_at, paragraphs)
