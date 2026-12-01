import pytest


def test_quote_endpoints_preserve_text_and_expose_history(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("sqlalchemy")
    from fastapi.testclient import TestClient

    from media_quotes_intelligence import dashboard_api

    quote = {"quote_id": 1, "text": "Exact  wording."}
    monkeypatch.setattr(
        dashboard_api, "list_verified_quotes",
        lambda engine, **kwargs: [quote, {"quote_id": 2}],
    )
    monkeypatch.setattr(
        dashboard_api, "read_quote_history",
        lambda engine, quote_id: [dict(quote, body_sha256=b"\x01")] if quote_id == 1 else [],
    )
    with TestClient(dashboard_api.create_app(object())) as client:
        response = client.get("/api/quotes", params={"limit": 1})
        assert response.json() == {"items": [quote], "next_offset": 1}
        assert client.get("/api/quotes?limit=101").status_code == 422
        assert client.get("/api/quotes/1/history").json() == {
            "items": [dict(quote, body_sha256="01")],
        }
        assert client.get("/api/quotes/2/history").status_code == 404
