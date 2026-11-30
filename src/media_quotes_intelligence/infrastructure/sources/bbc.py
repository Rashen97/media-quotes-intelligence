import json
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


ARTICLE_METADATA_TYPES = ("NewsArticle", "ReportageNewsArticle")
BBC_NEWS_ORIGIN = "https://www.bbc.co.uk"
BBC_NEWS_HOSTS = {"www.bbc.co.uk", "bbc.co.uk", "www.bbc.com", "bbc.com"}
ARTICLE_PATH = re.compile(r"/news/articles/([a-z0-9]+)/?")


class BBCArticleParseError(ValueError):
    """Required BBC article content could not be parsed."""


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
