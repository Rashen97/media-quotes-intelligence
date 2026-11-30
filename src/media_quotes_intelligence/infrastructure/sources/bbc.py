import json
from dataclasses import dataclass
from datetime import datetime

from bs4 import BeautifulSoup


ARTICLE_METADATA_TYPES = ("NewsArticle", "ReportageNewsArticle")


class BBCArticleParseError(ValueError):
    """Required BBC article content could not be parsed."""


@dataclass(frozen=True)
class BBCArticle:
    headline: str
    published_at: datetime
    paragraphs: tuple[str, ...]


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
