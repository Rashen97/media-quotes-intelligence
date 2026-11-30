import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from media_quotes_intelligence.domain.verification import is_verbatim_quote


QUOTED_PASSAGE = re.compile(r'“[^“”]*”|"[^"]*"')


@dataclass(frozen=True)
class QuoteCandidate:
    text: str
    paragraph_index: int
    start_offset: int
    end_offset: int


def detect_quote_candidates(paragraphs: Iterable[str]) -> list[QuoteCandidate]:
    """Find explicitly double-quoted passages with paragraph-relative offsets."""
    candidates = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        for match in QUOTED_PASSAGE.finditer(paragraph):
            text = match.group()
            if text[1:-1].strip():
                candidates.append(
                    QuoteCandidate(text, paragraph_index, match.start(), match.end())
                )
    return candidates


def select_verbatim_quotes(
    article_text: str, candidates: Iterable[str]
) -> list[str]:
    """Return exact quote matches in candidate order."""
    return select_verbatim_quotes_from_paragraphs((article_text,), candidates)


def select_verbatim_quotes_from_paragraphs(
    paragraphs: Sequence[str], candidates: Iterable[str]
) -> list[str]:
    """Return candidates that match entirely within a single paragraph."""
    return [
        candidate
        for candidate in candidates
        if any(is_verbatim_quote(candidate, paragraph) for paragraph in paragraphs)
    ]
