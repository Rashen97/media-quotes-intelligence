from collections import Counter
from pathlib import Path

import pytest

from media_quotes_intelligence.infrastructure.sources.bbc import parse_bbc_article
from media_quotes_intelligence.infrastructure.sources.reuters import parse_reuters_article
from media_quotes_intelligence.pipeline.quotes import detect_quote_candidates


@pytest.mark.parametrize(
    ("source", "expected_quotes", "expected_misses", "expected_extras"),
    [
        (
            "bbc",
            ("“We’ll continue  deliveries through December.”",
             "“The minister called it “urgent” and requested a vote.”"),
            ("“The minister called it “urgent” and requested a vote.”",),
            ("“urgent”",),
        ),
        (
            "reuters",
            ('"A second shipment is due in December."',
             "“We labelled this ‘priority’ for winter.”",
             "‘The agreement will be reviewed next week.’"),
            ("‘The agreement will be reviewed next week.’",),
            (),
        ),
    ],
)
def test_labelled_quote_coverage_baseline(
    source: str, expected_quotes: tuple[str, ...], expected_misses: tuple[str, ...],
    expected_extras: tuple[str, ...],
) -> None:
    path = Path(__file__).resolve().parents[1] / "fixtures" / f"{source}_quote_coverage.html"
    html = path.read_text(encoding="utf-8")
    block = "<p>" if source == "bbc" else '<div data-testid="paragraph-background">'
    close = "</p>" if source == "bbc" else "</div>"
    background = "".join(
        f"{block}Unquoted fixture background paragraph {index}. "
        "It describes meeting attendance and routine administration. "
        f"It adds context without attributing quoted speech.{close}"
        for index in range(250)
    )
    parse_article = parse_bbc_article if source == "bbc" else parse_reuters_article
    article = parse_article(html.replace("<!-- LONG_BACKGROUND -->", background))
    detected = detect_quote_candidates(article.paragraphs)
    actual = Counter(candidate.text for candidate in detected)
    expected = Counter(expected_quotes)

    assert len(article.paragraphs) >= 250
    assert expected - actual == Counter(expected_misses)
    assert actual - expected == Counter(expected_extras)
    for candidate in detected:
        paragraph = article.paragraphs[candidate.paragraph_index]
        assert paragraph[candidate.start_offset:candidate.end_offset] == candidate.text
