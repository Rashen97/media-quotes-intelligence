from collections.abc import Callable, Sequence
from dataclasses import dataclass

from media_quotes_intelligence.domain.verification import is_verbatim_quote
from media_quotes_intelligence.pipeline.quotes import QuoteCandidate, detect_quote_candidates


RELEVANCE_STATUSES = ("relevant", "irrelevant", "uncertain")


@dataclass(frozen=True)
class RelevanceDecision:
    status: str
    reason: str


def assess_article_quotes(
    headline: str,
    paragraphs: Sequence[str],
    assess: Callable[[str, str, str], RelevanceDecision],
) -> list[tuple[QuoteCandidate, RelevanceDecision]]:
    """Assess candidates while keeping their exact source text and location."""
    decisions = []
    for candidate in detect_quote_candidates(paragraphs):
        paragraph = paragraphs[candidate.paragraph_index]
        if not is_verbatim_quote(candidate.text, paragraph):
            raise ValueError("Detected quote does not match the source paragraph.")
        decision = assess(headline, paragraph, candidate.text)
        if decision.status not in RELEVANCE_STATUSES or not decision.reason.strip():
            raise ValueError("Relevance assessment requires a supported status and a reason.")
        decisions.append((candidate, decision))
    return decisions
