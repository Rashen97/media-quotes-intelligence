import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("candidate", "status", "message"),
    [
        ("“We’ll continue.”", 0, "Quote: exact match"),
        ("“We’ll stop.”", 1, "Quote: no exact match"),
    ],
)
def test_bbc_cli_reports_quote_result(
    candidate: str, status: int, message: str
) -> None:
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    result = subprocess.run(
        [sys.executable, "-m", "media_quotes_intelligence", str(fixture), candidate],
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == status, result.stderr
    assert result.stdout.splitlines() == [
        "Headline: Fictional press briefing",
        "Published: 2026-11-02T09:30:00+00:00",
        message,
    ]
