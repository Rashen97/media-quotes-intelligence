from pathlib import Path

from media_quotes_intelligence.pipeline.quotes import select_verbatim_quotes


def test_pipeline_selects_only_verbatim_quotes() -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "sample_article.txt"
    article_text = fixture.read_text(encoding="utf-8")
    candidates = ["Support will continue.", "Support might continue."]

    assert select_verbatim_quotes(article_text, candidates) == [
        "Support will continue."
    ]
