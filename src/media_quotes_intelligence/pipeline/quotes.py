import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from media_quotes_intelligence.domain.verification import is_verbatim_quote


DOUBLE_CURLY_MARK = re.compile(r"[“”]")
OTHER_QUOTED_PASSAGE = re.compile(r'''"[^"]*"|‘(?:[^‘’]|’(?=\w))*’(?!\w)''')


@dataclass(frozen=True)
class QuoteCandidate:
    text: str
    paragraph_index: int
    start_offset: int
    end_offset: int


def _quote_spans(paragraph: str) -> Iterable[tuple[int, int]]:
    curly = []
    depth = 0
    start = 0
    for mark in DOUBLE_CURLY_MARK.finditer(paragraph):
        if mark[0] == "“":
            if depth == 0:
                start = mark.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                curly.append((start, mark.end()))

    spans = curly + [match.span() for match in OTHER_QUOTED_PASSAGE.finditer(paragraph)]
    previous_end = 0
    for start, end in sorted(spans):
        if start >= previous_end:
            yield start, end
            previous_end = end


def detect_quote_candidates(paragraphs: Iterable[str]) -> list[QuoteCandidate]:
    """Find marked passages with their exact text and paragraph-relative offsets."""
    candidates = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        for start, end in _quote_spans(paragraph):
            text = paragraph[start:end]
            if text[1:-1].strip():
                candidates.append(
                    QuoteCandidate(text, paragraph_index, start, end)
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
