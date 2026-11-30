from collections.abc import Iterable, Sequence

from media_quotes_intelligence.domain.verification import is_verbatim_quote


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
