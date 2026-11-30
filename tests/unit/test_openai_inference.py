import json

import httpx
import pytest

from media_quotes_intelligence.infrastructure.openai_inference import (
    InferenceError,
    OpenAISectionInference,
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
