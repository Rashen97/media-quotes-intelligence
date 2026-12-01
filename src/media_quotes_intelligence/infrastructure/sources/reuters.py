import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

REUTERS_ORIGIN = "https://www.reuters.com"
REUTERS_ARTICLE_PATH = re.compile(r"/(?:[a-z0-9-]+/)+[a-z0-9-]+-\d{4}-\d{2}-\d{2}/?")


def discover_reuters_article_urls(html: str) -> list[str]:
    """Find dated Reuters-style article links in saved listing HTML."""
    urls: dict[str, None] = {}
    for anchor in BeautifulSoup(html, "html.parser").select("a[href]"):
        href = anchor.get("href")
        if not isinstance(href, str):
            continue
        try:
            link = urlsplit(urljoin(f"{REUTERS_ORIGIN}/", href))
        except ValueError:
            continue
        if (
            link.scheme in {"http", "https"}
            and link.netloc.lower() in {"reuters.com", "www.reuters.com"}
            and REUTERS_ARTICLE_PATH.fullmatch(link.path)
        ):
            urls[f"{REUTERS_ORIGIN}{link.path.rstrip('/')}/"] = None
    return list(urls)


class ReutersArticleParseError(ValueError):
    """Required Reuters article content could not be parsed."""


@dataclass(frozen=True)
class ReutersArticle:
    headline: str
    published_at: datetime
    paragraphs: tuple[str, ...]


def parse_reuters_article(html: str) -> ReutersArticle:
    """Extract article metadata and paragraphs from Reuters-style HTML."""
    document = BeautifulSoup(html, "html.parser")
    title = document.select_one('meta[property="og:title"]')
    headline = title.get("content") if title else None
    if not isinstance(headline, str) or not headline.strip():
        raise ReutersArticleParseError("Missing article headline")

    publication = document.select_one('meta[property="article:published_time"]')
    timestamp = publication.get("content") if publication else None
    if not isinstance(timestamp, str) or not timestamp.strip():
        raise ReutersArticleParseError("Missing article publication timestamp")
    try:
        published_at = datetime.fromisoformat(timestamp)
    except ValueError as error:
        raise ReutersArticleParseError("Invalid article publication timestamp") from error
    if published_at.utcoffset() is None:
        raise ReutersArticleParseError("Article publication timestamp lacks a time zone")

    paragraphs = tuple(
        text
        for block in document.select('article [data-testid^="paragraph-"]')
        if (text := block.get_text()).strip()
    )
    if not paragraphs:
        raise ReutersArticleParseError("Missing article body paragraphs")

    return ReutersArticle(headline, published_at, paragraphs)
