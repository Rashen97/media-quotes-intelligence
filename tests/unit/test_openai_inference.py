import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from media_quotes_intelligence.infrastructure.openai_inference import (
    InferenceError,
    OpenAIDecisionReviewer,
    OpenAISectionInference,
)
from media_quotes_intelligence.pipeline.decision_proposals import (
    ReportDecisionProposal,
    VerifiedQuoteEvidence,
    propose_report_decision,
)


def test_requests_section_inference_with_only_category_and_quotes() -> None:
    quotes = ("We’ll  continue.",)

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["Authorization"] == "Bearer test-key"
        payload = json.loads(request.content)
        assert payload["model"] == "test-model"
        assert payload["store"] is False
        assert "one or two" in payload["instructions"]
        assert json.loads(payload["input"]) == {
            "category": "International Support",
            "quotes": list(quotes),
        }
        return httpx.Response(200, json={
            "status": "completed",
            "output": [
                {"type": "reasoning"},
                {"type": "message", "content": [
                    {"type": "output_text", "text": "The commitment appears to continue."}
                ]},
            ],
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        infer = OpenAISectionInference(client, "test-key", "test-model")
        assert infer("International Support", quotes) == "The commitment appears to continue."


@pytest.mark.parametrize(
    ("status", "payload", "message"),
    [
        (429, {}, "HTTP 429"),
        (
            400,
            {"error": {"code": "unsupported_parameter", "param": "text.format",
                       "message": "Sensitive response details"}},
            r"HTTP 400 \(code=unsupported_parameter, param=text\.format\)\.$",
        ),
        (200, {"status": "incomplete"}, "did not complete"),
        (200, {"status": "completed", "output": None}, "invalid inference response"),
        (200, {"status": "completed", "output": []}, "no inference text"),
    ],
)
def test_rejects_unusable_provider_responses(
    status: int, payload: dict, message: str
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        infer = OpenAISectionInference(client, "test-key", "test-model")
        with pytest.raises(InferenceError, match=message):
            infer("International Support", ("Example quote.",))


@pytest.mark.parametrize("reference", [2, None, True])
def test_openai_decision_reviewer_parses_structured_proposal(reference: int | None) -> None:
    published_at = datetime(2026, 11, 20, 10, tzinfo=UTC)
    target = VerifiedQuoteEvidence(1, "Talks are scheduled.", published_at)
    newer = VerifiedQuoteEvidence(2, "Talks were cancelled.", published_at + timedelta(hours=1))
    older = VerifiedQuoteEvidence(3, "Talks were proposed.", published_at - timedelta(hours=1))

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        data = json.loads(payload["input"])
        assert data["target"]["quote_id"] == 1
        assert data["target"]["published_at"] == published_at.isoformat()
        assert [item["quote_id"] for item in data["evidence"]] == [2]
        assert payload["store"] is False
        output_format = payload["text"]["format"]
        assert output_format["strict"] is True
        assert output_format["schema"]["properties"]["category"]["enum"] == [
            "Peace Initiatives"
        ]
        proposal = json.dumps({
            "category": "Peace Initiatives",
            "rationale": "Review the evidence.",
            "superseding_quote_id": reference,
        })
        return httpx.Response(200, json={
            "status": "completed",
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": proposal}]}
            ],
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        review = OpenAIDecisionReviewer(client, "test-key", "test-model")
        if reference is True:
            with pytest.raises(InferenceError, match="invalid decision proposal"):
                propose_report_decision(target, [older, newer], ("Peace Initiatives",), review)
        else:
            assert propose_report_decision(target, [older, newer], ("Peace Initiatives",), review) == (
                ReportDecisionProposal("Peace Initiatives", "Review the evidence.", reference)
            )
