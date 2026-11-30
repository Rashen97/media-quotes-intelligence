import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("source_args", "filename", "headline", "published_at"),
    [
        ((), "bbc_article.html", "Fictional press briefing", "2026-11-02T09:30:00+00:00"),
        (
            ("--source", "reuters"),
            "reuters_article.html",
            "Fictional Reuters-style briefing",
            "2026-11-03T10:15:00+02:00",
        ),
    ],
)
@pytest.mark.parametrize(
    ("candidate", "status", "message"),
    [
        ("“We’ll continue.”", 0, "Quote: exact match"),
        ("“We’ll stop.”", 1, "Quote: no exact match"),
    ],
)
def test_cli_reports_quote_result(
    source_args: tuple[str, ...],
    filename: str,
    headline: str,
    published_at: str,
    candidate: str,
    status: int,
    message: str,
) -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / filename
    result = subprocess.run(
        [
            sys.executable, "-m", "media_quotes_intelligence",
            *source_args, str(fixture), candidate,
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == status, result.stderr
    assert result.stdout.splitlines() == [
        f"Headline: {headline}",
        f"Published: {published_at}",
        message,
    ]
