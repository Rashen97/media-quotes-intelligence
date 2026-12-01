import re
from collections.abc import Iterable


UKRAINE_TERM = re.compile(r"\bukrain(?:e|ian|ians)\b", re.IGNORECASE)
WAR_TOPIC = re.compile(
    r"\b(?:war|invasion|strike[s]?|ceasefire|sanction[s]?|military|"
    r"peace talks|security guarantees|aid package|military aid|winter assistance)\b",
    re.IGNORECASE,
)


def select_article_reason(headline: str, paragraphs: Iterable[str]) -> str | None:
    """Select articles with Ukraine and a war-related cue in the same text block."""
    if UKRAINE_TERM.search(headline) and WAR_TOPIC.search(headline):
        return "headline_matches_topic"
    for paragraph in paragraphs:
        if UKRAINE_TERM.search(paragraph) and WAR_TOPIC.search(paragraph):
            return "body_matches_topic"
    return None
