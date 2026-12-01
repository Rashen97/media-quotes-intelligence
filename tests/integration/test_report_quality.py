import hashlib
import json
import os
from pathlib import Path

import pytest


def test_offline_report_keeps_relevant_current_quotes_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    from sqlalchemy import create_engine, text

    from media_quotes_intelligence.__main__ import run_offline_batch

    current = "“The Monday talks were cancelled.”"
    superseded = "“The Monday talks will go ahead.”"
    generic = "“Thank you for coming.”"
    uncertain = "“It changed yesterday.”"
    decisions = {
        current: {"status": "relevant", "category": "Peace Initiatives",
                  "reason": "Direct update about the status of the same talks."},
        superseded: {"status": "relevant", "category": "Peace Initiatives", "superseded": True,
                     "reason": "The cancellation replaces the earlier schedule."},
        generic: {"status": "irrelevant", "reason": "Generic courtesy."},
        uncertain: {"status": "uncertain", "reason": "The subject is missing."},
    }
    source = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    html = source.read_text(encoding="utf-8")
    start, end = html.index("<article>") + len("<article>"), html.index("</article>")
    paragraphs = "".join(f"<p>A fictional delegate said, {quote}</p>" for quote in decisions)
    fixture = tmp_path / "quality.html"
    fixture.write_text(html[:start] + paragraphs + html[end:], encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([
        {"source": "bbc", "path": fixture.name, "decisions": decisions}
    ]), encoding="utf-8")
    output = tmp_path / "report.md"
    monkeypatch.setenv("DATABASE_URL", database_url)

    assert run_offline_batch([
        "--manifest", str(manifest), "--date", "2026-11-16", "--output", str(output),
    ]) == 0
    report = output.read_text(encoding="utf-8")
    assert "## Peace Initiatives" in report
    assert report.count(current) == 1
    assert all(quote not in report for quote in (superseded, generic, uncertain))

    uri = f"urn:mqi:fixture:sha256:{hashlib.sha256(fixture.read_bytes()).hexdigest()}"
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            stored = connection.execute(text("""
                SELECT q.text, decision.superseded
                FROM quotes q
                JOIN articles a ON a.id = q.article_id
                JOIN LATERAL (
                    SELECT superseded FROM quote_report_decisions WHERE quote_id = q.id
                    ORDER BY id DESC LIMIT 1
                ) decision ON true
                WHERE a.canonical_url = :uri
            """), {"uri": uri}).all()
        assert set(stored) == {(current, False), (superseded, True)}
    finally:
        engine.dispose()
