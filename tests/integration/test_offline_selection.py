import json
import os
from pathlib import Path

import pytest

from media_quotes_intelligence.__main__ import select_offline_articles
from media_quotes_intelligence.pipeline.article_selection import select_article_reason


def test_saved_listings_select_articles_and_scan_only_matches(capsys) -> None:
    manifest = Path(__file__).resolve().parents[1] / "fixtures" / "offline_selection_manifest.json"

    assert select_offline_articles(["--manifest", str(manifest)]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [(row["source"], row["status"], len(row["quotes"])) for row in rows] == [
        ("bbc", "selected", 2),
        ("bbc", "excluded", 0),
        ("reuters", "selected", 3),
        ("reuters", "excluded", 0),
    ]
    assert rows[0]["quotes"][0]["text"] == "“We’ll continue  deliveries through December.”"
    assert rows[2]["quotes"][0]["text"] == '"A second shipment is due in December."'


def test_body_filter_requires_ukraine_and_war_cue_in_the_same_block() -> None:
    assert select_article_reason("A briefing", ["Ukraine announced a new aid package."]) == (
        "body_matches_topic"
    )
    assert select_article_reason("Sports fixtures in Ukraine", ["A strike affected transport."]) is None


def test_selection_assesses_and_stores_only_relevant_quotes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path,
) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    from sqlalchemy import create_engine, text

    from media_quotes_intelligence.infrastructure.openai_inference import (
        OpenAIDecisionReviewer,
        OpenAIQuoteRelevance,
        OpenAISectionInference,
    )
    from media_quotes_intelligence.infrastructure.quote_store import read_quote_history
    from media_quotes_intelligence.pipeline.decision_proposals import ReportDecisionProposal
    from media_quotes_intelligence.pipeline.relevance import RelevanceDecision

    manifest = Path(__file__).resolve().parents[1] / "fixtures" / "offline_selection_manifest.json"
    relevant = "“We’ll continue  deliveries through December.”"
    later = '"A second shipment is due in December."'
    considered = []

    def assess(self, headline, paragraph, candidate):
        considered.append(candidate)
        assert candidate in paragraph
        if candidate in {relevant, later}:
            return RelevanceDecision("relevant", "The passage gives a delivery timeframe.")
        return RelevanceDecision("uncertain", "Additional evidence is needed.")

    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setattr(OpenAIQuoteRelevance, "__call__", assess)

    def review(self, target, evidence, categories):
        assert "International Support" in categories
        return ReportDecisionProposal(
            "International Support", "Synthetic proposal for review.",
            evidence[0].quote_id if target.text == relevant else None,
        )

    def infer(self, category, selected):
        assert category == "International Support"
        assert set(selected) == {relevant, later}
        return "The passages describe planned deliveries in December."

    monkeypatch.setattr(OpenAIDecisionReviewer, "__call__", review)
    monkeypatch.setattr(OpenAISectionInference, "__call__", infer)
    output = tmp_path / "draft.md"
    assert select_offline_articles([
        "--manifest", str(manifest), "--openai-model", "fixture-model", "--save-fixture",
        "--draft-report", str(output), "--report-date", "2026-11-30",
    ]) == 0
    rows = json.loads(capsys.readouterr().out)
    assessments = [quote for row in rows for quote in row["quotes"]]
    assert len(considered) == len(assessments) == 5
    stored, newer = [quote for quote in assessments if quote["quote_id"] is not None]
    assert (stored["text"], newer["text"]) == (relevant, later)
    assert all(quote["relevance"]["status"] == "uncertain" for quote in assessments if quote["quote_id"] is None)
    assert stored["proposal"]["superseding_quote_id"] == newer["quote_id"]
    draft = output.read_text(encoding="utf-8")
    assert "Draft for review" in draft
    assert "## International Support" in draft
    assert "**Inference** The passages describe planned deliveries in December" in draft
    assert all(value in draft for value in (relevant, later, rows[0]["url"], rows[2]["url"]))

    engine = create_engine(database_url)
    try:
        history = read_quote_history(engine, stored["quote_id"])
        assert history[-1]["canonical_url"] == rows[0]["url"]
        assert history[-1]["retrieved_url"].startswith("urn:mqi:fixture:sha256:")
        assert history[-1]["text"] == relevant
        with engine.connect() as connection:
            decision_count = connection.execute(text("""
                SELECT count(*) FROM quote_report_decisions WHERE quote_id = :quote_id
            """), {"quote_id": stored["quote_id"]}).scalar_one()
            assert decision_count == 0
            details = connection.execute(text("""
                SELECT details FROM processing_events
                WHERE run_id = :run_id AND stage = 'quote_relevance'
            """), {"run_id": history[-1]["run_id"]}).scalar_one()
        assert details["model"] == "fixture-model"
        assert details["reason"] == "The passage gives a delivery timeframe."
    finally:
        engine.dispose()
