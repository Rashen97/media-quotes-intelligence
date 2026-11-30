from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from media_quotes_intelligence.pipeline.reporting import (
    ReportQuote,
    generate_report_with_inferences,
    render_rolling_report,
)


def test_rolling_report_matches_expected_markdown() -> None:
    oldest = ReportQuote(
        quote_id=1,
        text="  First line.\n```\nLast line.",
        category="Peace Initiatives",
        source_name="Reuters",
        publication_name="Reuters",
        published_on=date(2026, 11, 16),
        article_title="Fictional interview",
        article_url="https://example.org/article/1",
    )
    newest = ReportQuote(
        quote_id=2,
        text="We’ll  continue.",
        category="International Support",
        source_name="BBC",
        publication_name="BBC News",
        published_on=date(2026, 11, 29),
        article_title="Fictional briefing",
        article_url="https://example.org/article/2",
    )
    quotes = [
        oldest,
        replace(oldest, quote_id=3, published_on=date(2026, 11, 15)),
        replace(newest, quote_id=4, published_on=date(2026, 11, 30)),
        replace(newest, quote_id=5, superseded=True),
        newest,
    ]
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "rolling_report.md"
    expected = fixture.read_text(encoding="utf-8")

    assert render_rolling_report(quotes, date(2026, 11, 30)) == expected
    assert render_rolling_report(reversed(quotes), date(2026, 11, 30)) == expected


def test_rolling_report_displays_empty_period() -> None:
    report = render_rolling_report([], date(2026, 11, 30))

    assert "2026-11-16 to 2026-11-29" in report
    assert "No eligible verified quotes for this period." in report


def test_inferences_receive_only_selected_quotes_for_each_section() -> None:
    first = ReportQuote(
        quote_id=1,
        text="We’ll  continue.",
        category="International Support",
        source_name="BBC",
        publication_name="BBC News",
        published_on=date(2026, 11, 29),
        article_title="Fictional briefing",
        article_url="https://example.org/article/1",
    )
    second = replace(first, quote_id=2, category="Peace Initiatives", text="Talks will resume.")
    outdated = replace(first, quote_id=3, text="Superseded quote.", superseded=True)
    outside = replace(first, quote_id=4, text="Outside window.", published_on=date(2026, 11, 15))
    calls = []

    def infer_section(category: str, quotes: tuple[str, ...]) -> str:
        calls.append((category, quotes))
        return f"Fictional assessment for {category}."

    report = generate_report_with_inferences(
        [outside, second, outdated, first], date(2026, 11, 30), infer_section
    )

    assert calls == [
        ("International Support", ("We’ll  continue.",)),
        ("Peace Initiatives", ("Talks will resume.",)),
    ]
    for item in (first, second):
        assert (
            f"## {item.category}\n\n"
            f"**Inference** Fictional assessment for {item.category}\\.\n\n"
            f"```\n{item.text}\n```"
        ) in report

    with pytest.raises(ValueError, match="Missing inference"):
        generate_report_with_inferences([first], date(2026, 11, 30), lambda *_: " ")
