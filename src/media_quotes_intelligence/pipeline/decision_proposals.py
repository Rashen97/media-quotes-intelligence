from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

REPORT_CATEGORIES = (
    "War Intensity",
    "International Support",
    "Peace Initiatives",
    "Sanctions",
    "Resources and Capabilities",
)


@dataclass(frozen=True)
class VerifiedQuoteEvidence:
    quote_id: int
    text: str
    published_at: datetime


@dataclass(frozen=True)
class ReportDecisionProposal:
    category: str
    rationale: str
    superseding_quote_id: int | None = None


DecisionReviewer = Callable[
    [VerifiedQuoteEvidence, tuple[VerifiedQuoteEvidence, ...], tuple[str, ...]],
    ReportDecisionProposal,
]


def propose_report_decision(
    target: VerifiedQuoteEvidence,
    evidence: Iterable[VerifiedQuoteEvidence],
    categories: tuple[str, ...],
    review: DecisionReviewer,
) -> ReportDecisionProposal:
    """Request a draft category and check its reference to newer evidence."""
    newer = tuple(
        sorted(
            (
                item
                for item in evidence
                if item.quote_id != target.quote_id and item.published_at > target.published_at
            ),
            key=lambda item: (item.published_at, item.quote_id),
        )
    )
    proposal = review(target, newer, categories)
    if proposal.category not in categories:
        raise ValueError("Proposed category is outside the allowed categories.")
    if not proposal.rationale.strip():
        raise ValueError("A decision proposal requires a rationale.")
    reference = proposal.superseding_quote_id
    if reference is not None and (
        type(reference) is not int or reference not in {item.quote_id for item in newer}
    ):
        raise ValueError("A superseded proposal must cite supplied newer verified evidence.")
    return proposal
