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


def test_report_endpoints_read_only_markdown_in_report_directory(tmp_path) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("sqlalchemy")
    from fastapi.testclient import TestClient

    from media_quotes_intelligence.dashboard_api import create_app

    reports = tmp_path / "reports"
    reports.mkdir()
    name = "2026-11-16-offline.md"
    markdown = "# Rolling report\r\n\r\nExact  wording.\r\n"
    (reports / name).write_bytes(markdown.encode("utf-8"))
    (reports / "notes.txt").write_text("Other file", encoding="utf-8")

    with TestClient(create_app(object(), reports)) as client:
        assert client.get("/api/reports").json() == {"items": [name]}
        assert client.get(f"/api/reports/{name}").json() == {
            "name": name, "markdown": markdown,
        }
        assert client.get("/api/reports/notes.txt").status_code == 404
