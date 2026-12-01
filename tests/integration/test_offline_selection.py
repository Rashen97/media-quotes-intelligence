import json
from pathlib import Path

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
