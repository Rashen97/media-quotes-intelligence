from dataclasses import dataclass
from datetime import datetime

from bs4 import BeautifulSoup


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
