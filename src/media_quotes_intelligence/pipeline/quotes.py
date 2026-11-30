from collections.abc import Iterable

from media_quotes_intelligence.domain.verification import is_verbatim_quote


def select_verbatim_quotes(
    article_text: str, candidates: Iterable[str]
) -> list[str]:
    """Return exact quote matches in candidate order."""
    return [
        candidate
        for candidate in candidates
        if is_verbatim_quote(candidate, article_text)
    ]
