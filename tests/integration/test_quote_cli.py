import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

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


def test_cli_save_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    result = subprocess.run(
        [
            sys.executable, "-m", "media_quotes_intelligence",
            "--save-fixture", str(fixture), "The fictional briefing ended at noon.",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "Set DATABASE_URL" in result.stderr


def test_cli_persists_fixture_history(tmp_path: Path) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    source = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    fixture = tmp_path / "bbc_fixture.html"
    fixture.write_text(
        source.read_text(encoding="utf-8") + f"\n<!-- {uuid4().hex} -->",
        encoding="utf-8",
    )
    command = [sys.executable, "-m", "media_quotes_intelligence"]
    environment = {**os.environ, "DATABASE_URL": database_url}
    candidate = "The fictional briefing ended at noon."
    quote_ids = []
    for _ in range(2):
        result = subprocess.run(
            [*command, "--save-fixture", str(fixture), candidate],
            env=environment,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0, result.stderr
        quote_ids.append(int(result.stdout.splitlines()[-1].removeprefix("Quote ID: ")))
    assert quote_ids[0] == quote_ids[1]

    result = subprocess.run(
        [*command, "quote-history", str(quote_ids[0])],
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    first, second = json.loads(result.stdout)
    assert first["run_id"] != second["run_id"]
    for check in (first, second):
        assert check["text"] == candidate
        assert check["source_name"] == "BBC demo fixture"
        assert check["canonical_url"].startswith("urn:mqi:fixture:sha256:")


def test_cli_writes_rolling_report_from_postgresql(tmp_path: Path) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    command = [sys.executable, "-m", "media_quotes_intelligence"]
    environment = {**os.environ, "DATABASE_URL": database_url}
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    candidate = "The fictional briefing ended at noon."
    for _ in range(2):
        saved = subprocess.run(
            [*command, "--save-fixture", str(fixture), candidate],
            env=environment, capture_output=True, text=True, timeout=10,
        )
        assert saved.returncode == 0, saved.stderr
    quote_id = saved.stdout.splitlines()[-1].removeprefix("Quote ID: ")
    decisions = tmp_path / "decisions.json"
    decisions.write_text(
        json.dumps({quote_id: {"category": "International Support", "superseded": False}}),
        encoding="utf-8",
    )
    output = tmp_path / "report.md"
    result = subprocess.run(
        [
            *command, "quote-report", "--date", "2026-11-16", "--decisions",
            str(decisions), "--output", str(output),
        ],
        env=environment, capture_output=True, text=True, timeout=10,
    )

    assert result.returncode == 0, result.stderr
    markdown = output.read_text(encoding="utf-8")
    assert "2026-11-02 to 2026-11-15" in markdown
    assert "## International Support" in markdown
    assert "- **Publication** BBC demo fixture" in markdown
    assert markdown.count(candidate) == 1

    for status in ("current", "superseded"):
        decision = subprocess.run(
            [
                *command, "quote-decision", quote_id, "--category", "Peace Initiatives",
                "--status", status, "--reason", "Fixture review", "--decided-by", "tester",
            ],
            env=environment, capture_output=True, text=True, timeout=15,
        )
        assert decision.returncode == 0, decision.stderr

        output = tmp_path / f"{status}.md"
        report = subprocess.run(
            [*command, "quote-report", "--date", "2026-11-16", "--output", str(output)],
            env=environment, capture_output=True, text=True, timeout=15,
        )
        assert report.returncode == 0, report.stderr
        markdown = output.read_text(encoding="utf-8")
        if status == "current":
            assert "## Peace Initiatives" in markdown
            assert markdown.count(candidate) == 1
        else:
            assert candidate not in markdown


def test_cli_opt_in_inference_requires_an_api_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    output = tmp_path / "report.md"
    result = subprocess.run(
        [
            sys.executable, "-m", "media_quotes_intelligence", "quote-report",
            "--date", "2026-11-16", "--decisions", str(tmp_path / "decisions.json"),
            "--output", str(output), "--openai-model", "test-model",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 2
    assert "OPENAI_API_KEY" in result.stderr
    assert not output.exists()


def test_scan_persists_only_relevant_fixture_quotes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    from media_quotes_intelligence.__main__ import scan_article_quotes
    from media_quotes_intelligence.infrastructure.openai_inference import OpenAIQuoteRelevance
    from media_quotes_intelligence.pipeline.relevance import RelevanceDecision

    source = Path(__file__).resolve().parents[1] / "fixtures" / "bbc_article.html"
    fixture = tmp_path / "bbc_scan.html"
    fixture.write_text(
        source.read_text(encoding="utf-8").replace(
            "</article>", f"<p>“Thanks for coming.”</p><!-- {uuid4().hex} --></article>"
        ),
        encoding="utf-8",
    )

    def assess(
        self: OpenAIQuoteRelevance, headline: str, paragraph: str, candidate: str
    ) -> RelevanceDecision:
        if candidate == "“Thanks for coming.”":
            return RelevanceDecision("irrelevant", "Generic courtesy.")
        return RelevanceDecision("relevant", "Fixture relevance decision.")

    monkeypatch.setattr(OpenAIQuoteRelevance, "__call__", assess)
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    assert scan_article_quotes([
        str(fixture), "--openai-model", "test-model", "--save-fixture",
    ]) == 0
    relevant, irrelevant = json.loads(capsys.readouterr().out)
    assert relevant["text"] == "“We’ll continue.”"
    assert isinstance(relevant["quote_id"], int)
    assert irrelevant["relevance"]["status"] == "irrelevant"
    assert irrelevant["quote_id"] is None


def test_offline_run_writes_report_for_selected_fixture_quotes(tmp_path: Path) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    manifest = Path(__file__).resolve().parents[1] / "fixtures" / "offline_manifest.json"
    output = tmp_path / "offline-report.md"
    result = subprocess.run(
        [
            sys.executable, "-m", "media_quotes_intelligence", "offline-run",
            "--manifest", str(manifest), "--date", "2026-11-16", "--output", str(output),
        ],
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert result.returncode == 0, result.stderr
    assert "Processed 2 fixture articles" in result.stdout
    report = output.read_text(encoding="utf-8")
    assert "2026-11-02 to 2026-11-15" in report
    assert "## International Support" in report
    assert "“We’ll continue.”" in report
    assert "BBC demo fixture" in report
    assert "Reuters demo fixture" not in report


def test_offline_run_reuses_quote_after_report_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_url = os.environ.get("MQI_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set MQI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database")

    from sqlalchemy import create_engine, text

    from media_quotes_intelligence.__main__ import run_offline_batch
    from media_quotes_intelligence.pipeline import fixture_batch

    manifest = Path(__file__).resolve().parents[1] / "fixtures" / "offline_manifest.json"
    output = tmp_path / "report.md"
    args = ["--manifest", str(manifest), "--date", "2026-11-16", "--output", str(output)]
    monkeypatch.setenv("DATABASE_URL", database_url)

    def fail_write(*_args) -> None:
        raise OSError("Simulated write failure")

    with monkeypatch.context() as context:
        context.setattr(fixture_batch, "write_batch_report", fail_write)
        with pytest.raises(SystemExit) as error:
            run_offline_batch(args)
        assert error.value.code == 2
    assert "failed at write_report" in capsys.readouterr().err
    assert not output.exists()
    assert run_offline_batch(args) == 0
    assert output.is_file()

    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("""
                SELECT run.id, run.status, qv.quote_id, event.outcome
                FROM processing_events event
                JOIN processing_runs run ON run.id = event.run_id
                JOIN article_retrievals r ON r.run_id = run.id
                JOIN quote_verifications qv ON qv.retrieval_id = r.id
                WHERE event.stage = 'write_report'
                ORDER BY run.id DESC LIMIT 2
            """)).all()
        success, failure = rows
        assert success.id != failure.id
        assert success.quote_id == failure.quote_id
        assert (success.status, success.outcome) == ("succeeded", "succeeded")
        assert (failure.status, failure.outcome) == ("failed", "failed")
    finally:
        engine.dispose()


def test_daily_run_uses_utc_filename_and_preserves_existing_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from media_quotes_intelligence import __main__ as cli

    reports = tmp_path / "reports"
    monkeypatch.setenv("MQI_REPORT_DIR", str(reports))
    calls = []

    def run_batch(args: list[str]) -> int:
        calls.append(args)
        Path(args[-1]).write_text("Complete report", encoding="utf-8")
        return 0

    monkeypatch.setattr(cli, "run_offline_batch", run_batch)
    utc_date = datetime.now(UTC).date().isoformat()
    args = ["--manifest", "fixture.json"]
    assert cli.run_offline_daily(args) == 0
    output = reports / f"{utc_date}-offline.md"
    assert calls == [["--manifest", "fixture.json", "--date", utc_date, "--output", str(output)]]
    assert cli.run_offline_daily(args) == 0
    assert len(calls) == 1
    assert output.read_text(encoding="utf-8") == "Complete report"
    assert "Daily report already exists" in capsys.readouterr().out
