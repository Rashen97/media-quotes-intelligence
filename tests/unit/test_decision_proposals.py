from datetime import UTC, datetime, timedelta

import pytest

from media_quotes_intelligence.pipeline.decision_proposals import (
    ReportDecisionProposal,
    VerifiedQuoteEvidence,
    propose_report_decision,
)


PUBLISHED_AT = datetime(2026, 11, 20, 10, tzinfo=UTC)
TARGET = VerifiedQuoteEvidence(1, "The fictional talks are scheduled for Monday.", PUBLISHED_AT)
OLDER = VerifiedQuoteEvidence(2, "The talks were announced.", PUBLISHED_AT - timedelta(days=1))
CATEGORIES = ("International Support", "Peace Initiatives")


@pytest.mark.parametrize(
    ("newer_text", "superseding_id", "rationale"),
    [
        ("The Monday talks have been cancelled.", 3, "The scheduled meeting was cancelled."),
        ("A delegation arrived ahead of the talks.", None, "The schedule is still unchallenged."),
    ],
)
def test_proposes_category_and_checks_newer_evidence(
    newer_text: str, superseding_id: int | None, rationale: str
) -> None:
    newer = VerifiedQuoteEvidence(3, newer_text, PUBLISHED_AT + timedelta(hours=1))

    def review(
        target: VerifiedQuoteEvidence,
        evidence: tuple[VerifiedQuoteEvidence, ...],
        categories: tuple[str, ...],
    ) -> ReportDecisionProposal:
        assert target == TARGET
        assert evidence == (newer,)
        assert categories == CATEGORIES
        return ReportDecisionProposal("Peace Initiatives", rationale, superseding_id)

    assert propose_report_decision(TARGET, [OLDER, newer, TARGET], CATEGORIES, review) == (
        ReportDecisionProposal("Peace Initiatives", rationale, superseding_id)
    )


@pytest.mark.parametrize(
    ("proposal", "error"),
    [
        (ReportDecisionProposal("Unknown", "A reason."), "outside the allowed categories"),
        (ReportDecisionProposal("Peace Initiatives", " "), "requires a rationale"),
        (ReportDecisionProposal("Peace Initiatives", "Older quote.", 2), "newer verified evidence"),
        (ReportDecisionProposal("Peace Initiatives", "Unknown quote.", 99), "newer verified evidence"),
    ],
)
def test_rejects_invalid_proposals(proposal: ReportDecisionProposal, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        propose_report_decision(TARGET, [OLDER], CATEGORIES, lambda *_: proposal)
