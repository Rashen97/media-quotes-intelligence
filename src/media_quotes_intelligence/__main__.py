import argparse
import hashlib
import json
import os
import sys
from dataclasses import asdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from media_quotes_intelligence.infrastructure.sources.bbc import (
    BBCArticle,
    BBCArticleParseError,
    parse_bbc_article,
)
from media_quotes_intelligence.infrastructure.sources.reuters import (
    ReutersArticle,
    ReutersArticleParseError,
    parse_reuters_article,
)
from media_quotes_intelligence.pipeline.quotes import (
    select_verbatim_quotes_from_paragraphs,
)

if TYPE_CHECKING:
    from sqlalchemy import Engine

    from media_quotes_intelligence.infrastructure.quote_store import ArticleEvidence


@contextmanager
def database_engine(parser: argparse.ArgumentParser) -> Iterator["Engine"]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL to a migrated PostgreSQL database.")
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.exc import SQLAlchemyError
    except ImportError:
        parser.error('Install database support with python -m pip install -e ".[database]".')

    try:
        engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 5})
    except ImportError:
        parser.error('Install database support with python -m pip install -e ".[database]".')
    except (SQLAlchemyError, ValueError):
        parser.error("DATABASE_URL is invalid.")
    if engine.dialect.name != "postgresql":
        engine.dispose()
        parser.error("DATABASE_URL must point to PostgreSQL.")
    try:
        yield engine
    except SQLAlchemyError:
        parser.error("Database operation failed. Check the connection and migration.")
    finally:
        engine.dispose()


def quote_history(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence quote-history",
        description="Read accepted verification history for a stored quote ID.",
    )
    parser.add_argument("quote_id", type=int)
    args = parser.parse_args(argv)
    if args.quote_id <= 0:
        parser.error("Quote ID must be positive.")

    with database_engine(parser) as engine:
        from media_quotes_intelligence.infrastructure.quote_store import read_quote_history

        history = read_quote_history(engine, args.quote_id)
    if not history:
        print(f"No verification history for quote ID {args.quote_id}.", file=sys.stderr)
        return 1
    records = [
        dict(check, body_sha256=bytes(check["body_sha256"]).hex()) for check in history
    ]
    print(json.dumps(records, indent=2, default=str))
    return 0


def _read_report_decisions(path: Path) -> dict[int, tuple[str, bool]]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("Expected a JSON object keyed by quote ID.")

    decisions = {}
    for key, decision in raw.items():
        if not key.isascii() or not key.isdecimal() or len(key) > 19:
            raise ValueError(f"Invalid quote ID: {key!r}")
        quote_id = int(key)
        if not 0 < quote_id < 2**63 or quote_id in decisions:
            raise ValueError(f"Invalid or duplicate quote ID: {key!r}")
        if not isinstance(decision, dict):
            raise ValueError(f"Expected a decision object for quote {quote_id}.")
        category, superseded = decision.get("category"), decision.get("superseded")
        if not isinstance(category, str) or not category.strip():
            raise ValueError(f"Quote {quote_id} requires a nonblank category.")
        if not isinstance(superseded, bool):
            raise ValueError(f"Quote {quote_id} requires a boolean superseded decision.")
        decisions[quote_id] = (category.strip(), superseded)
    return decisions


def record_quote_decision(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence quote-decision",
        description="Record a category and superseded decision for a verified quote.",
    )
    parser.add_argument("quote_id", type=int)
    parser.add_argument("--category", required=True)
    parser.add_argument("--status", choices=("current", "superseded"), required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--decided-by", required=True)
    args = parser.parse_args(argv)
    if not 0 < args.quote_id < 2**63:
        parser.error("Quote ID must be a positive PostgreSQL bigint.")
    with database_engine(parser) as engine:
        from media_quotes_intelligence.infrastructure.report_decision_store import (
            record_report_decision,
        )

        try:
            decision_id = record_report_decision(
                engine,
                args.quote_id,
                category=args.category,
                superseded=args.status == "superseded",
                reason=args.reason,
                decided_by=args.decided_by,
            )
        except ValueError as error:
            parser.error(str(error))
    print(f"Decision ID: {decision_id}")
    return 0


def propose_quote_decision(argv: list[str]) -> int:
    import httpx

    from media_quotes_intelligence.infrastructure.openai_inference import (
        InferenceError,
        OpenAIDecisionReviewer,
    )
    from media_quotes_intelligence.pipeline.decision_proposals import (
        REPORT_CATEGORIES,
        VerifiedQuoteEvidence,
        propose_report_decision,
    )

    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence quote-propose",
        description="Draft a report decision for a verified quote using OpenAI.",
    )
    parser.add_argument("quote_id", type=int)
    parser.add_argument("--evidence", type=int, action="append", default=[], help="Evidence quote ID")
    parser.add_argument("--openai-model", required=True)
    args = parser.parse_args(argv)
    quote_ids = list(dict.fromkeys([args.quote_id, *args.evidence]))
    if any(not 0 < quote_id < 2**63 for quote_id in quote_ids):
        parser.error("Quote IDs must be positive PostgreSQL bigints.")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = args.openai_model.strip()
    if not api_key or not model:
        parser.error("Provide a model name and set OPENAI_API_KEY to propose a decision.")

    with database_engine(parser) as engine:
        from media_quotes_intelligence.infrastructure.quote_store import read_report_quotes

        quotes = {
            row["quote_id"]: VerifiedQuoteEvidence(
                row["quote_id"], row["text"], row["published_at"]
            )
            for row in read_report_quotes(engine, quote_ids)
        }
    missing = set(quote_ids) - quotes.keys()
    if missing:
        parser.error(f"No verified quote found for IDs: {', '.join(map(str, sorted(missing)))}")

    try:
        with httpx.Client() as client:
            proposal = propose_report_decision(
                quotes[args.quote_id],
                quotes.values(),
                REPORT_CATEGORIES,
                OpenAIDecisionReviewer(client, api_key, model),
            )
    except (InferenceError, ValueError) as error:
        parser.error(f"Could not propose a quote decision: {error}")
    print(json.dumps(asdict(proposal), indent=2))
    return 0


def quote_report(argv: list[str]) -> int:
    import httpx

    from media_quotes_intelligence.infrastructure.openai_inference import (
        InferenceError,
        OpenAISectionInference,
    )
    from media_quotes_intelligence.pipeline.reporting import (
        ReportQuote,
        generate_report_with_inferences,
        render_rolling_report,
    )

    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence quote-report",
        description="Write a rolling 14-day report using stored quote decisions.",
    )
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Report date")
    parser.add_argument("--decisions", type=Path, help="Override stored decisions with JSON")
    parser.add_argument("--output", type=Path, required=True, help="New Markdown output file")
    parser.add_argument("--openai-model", help="Enable section inferences using this OpenAI model")
    args = parser.parse_args(argv)
    if args.date < date.min + timedelta(days=14):
        parser.error("Report date must allow a full 14-day window.")
    if args.output.exists():
        parser.error(f"Report output already exists: {args.output}")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if args.openai_model is not None and (not args.openai_model.strip() or not api_key):
        parser.error("Provide a model name and set OPENAI_API_KEY to enable inference.")
    decisions = None
    if args.decisions is not None:
        try:
            decisions = _read_report_decisions(args.decisions)
        except (OSError, ValueError) as error:
            parser.error(f"Could not read report decisions: {error}")

    with database_engine(parser) as engine:
        from media_quotes_intelligence.infrastructure.quote_store import read_report_quotes

        rows = read_report_quotes(engine, list(decisions) if decisions is not None else None)
    if decisions is not None:
        missing = decisions.keys() - {row["quote_id"] for row in rows}
        if missing:
            parser.error(f"No verified quote found for IDs: {', '.join(map(str, sorted(missing)))}")

    quotes = [
        ReportQuote(
            quote_id=row["quote_id"],
            text=row["text"],
            category=row["category"] if decisions is None else decisions[row["quote_id"]][0],
            superseded=row["superseded"] if decisions is None else decisions[row["quote_id"]][1],
            source_name=row["source_name"],
            publication_name=row["publication_name"],
            published_on=row["published_at"].astimezone(UTC).date(),
            article_title=row["headline"],
            article_url=row["canonical_url"],
        )
        for row in rows
    ]
    if args.openai_model is not None:
        try:
            with httpx.Client() as client:
                infer_section = OpenAISectionInference(client, api_key, args.openai_model.strip())
                report = generate_report_with_inferences(quotes, args.date, infer_section)
        except (InferenceError, ValueError) as error:
            parser.error(f"Could not generate report inferences: {error}")
    else:
        report = render_rolling_report(quotes, args.date)
    try:
        with args.output.open("x", encoding="utf-8", newline="") as output:
            output.write(report)
    except OSError as error:
        parser.error(f"Could not write report: {error}")
    print(f"Report written to {args.output}")
    return 0


def _read_local_article(
    parser: argparse.ArgumentParser, path: Path, source: str
) -> tuple[bytes, datetime, BBCArticle | ReutersArticle]:
    parse_article = parse_reuters_article if source == "reuters" else parse_bbc_article
    try:
        raw_html = path.read_bytes()
        retrieved_at = datetime.now(UTC)
        return raw_html, retrieved_at, parse_article(raw_html.decode("utf-8-sig"))
    except (OSError, UnicodeError, BBCArticleParseError, ReutersArticleParseError) as error:
        parser.error(f"{path}: {error}")


def _fixture_evidence(
    source: str,
    raw_html: bytes,
    retrieved_at: datetime,
    article: BBCArticle | ReutersArticle,
    *,
    canonical_url: str | None = None,
) -> "ArticleEvidence":
    from media_quotes_intelligence.infrastructure.quote_store import ArticleEvidence

    source_name = "BBC" if source == "bbc" else "Reuters"
    fixture_uri = f"urn:mqi:fixture:sha256:{hashlib.sha256(raw_html).hexdigest()}"
    return ArticleEvidence(
        source_slug=f"fixture-{source}",
        source_name=f"{source_name} demo fixture",
        canonical_url=canonical_url or fixture_uri,
        retrieved_url=fixture_uri,
        retrieved_at=retrieved_at,
        headline=article.headline,
        publication_name=f"{source_name} demo fixture",
        published_at=article.published_at,
        parser_version=f"{source}-html-v1",
        paragraphs=article.paragraphs,
    )


def scan_article_quotes(argv: list[str]) -> int:
    import httpx

    from media_quotes_intelligence.infrastructure.openai_inference import (
        InferenceError,
        OpenAIQuoteRelevance,
    )
    from media_quotes_intelligence.pipeline.quotes import detect_quote_candidates
    from media_quotes_intelligence.pipeline.relevance import assess_article_quotes

    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence quote-scan",
        description="Detect and optionally assess quotes in a local article fixture.",
    )
    parser.add_argument("article", type=Path)
    parser.add_argument("--source", choices=("bbc", "reuters"), default="bbc")
    parser.add_argument("--openai-model", help="Enable relevance assessment with this model")
    parser.add_argument("--save-fixture", action="store_true", help="Save relevant fixture quotes")
    args = parser.parse_args(argv)
    model = args.openai_model.strip() if args.openai_model is not None else ""
    if args.save_fixture and not model:
        parser.error("--save-fixture requires relevance assessment with --openai-model.")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if args.openai_model is not None and (not model or not api_key):
        parser.error("Provide a model name and set OPENAI_API_KEY to assess relevance.")

    raw_html, retrieved_at, article = _read_local_article(parser, args.article, args.source)
    if not model:
        print(json.dumps([asdict(item) for item in detect_quote_candidates(article.paragraphs)], indent=2))
        return 0

    try:
        with httpx.Client() as client:
            assessor = OpenAIQuoteRelevance(client, api_key, model)
            decisions = assess_article_quotes(article.headline, article.paragraphs, assessor)
    except (InferenceError, ValueError) as error:
        parser.error(f"Could not assess quote relevance: {error}")

    quote_ids = {}
    if args.save_fixture:
        with database_engine(parser) as engine:
            from media_quotes_intelligence.infrastructure.quote_store import record_quote_check

            evidence = _fixture_evidence(args.source, raw_html, retrieved_at, article)
            for candidate, decision in decisions:
                if decision.status == "relevant" and candidate.text not in quote_ids:
                    quote_ids[candidate.text] = record_quote_check(
                        engine, evidence, candidate.text, relevance_reason=decision.reason,
                        relevance_model=model,
                    )
    print(json.dumps([
        {**asdict(candidate), "relevance": asdict(decision),
         "quote_id": quote_ids.get(candidate.text) if decision.status == "relevant" else None}
        for candidate, decision in decisions
    ], indent=2))
    return 0


def run_offline_batch(argv: list[str]) -> int:
    from media_quotes_intelligence.pipeline.fixture_batch import (
        parse_fixture_manifest,
        write_batch_report,
    )
    from media_quotes_intelligence.pipeline.relevance import RelevanceDecision, assess_article_quotes
    from media_quotes_intelligence.pipeline.reporting import ReportQuote, render_rolling_report

    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence offline-run",
        description="Run local BBC and Reuters fixtures with labelled relevance decisions.",
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.date < date.min + timedelta(days=14):
        parser.error("Report date must allow a full 14-day window.")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Choose a new report path in an existing directory.")

    try:
        fixtures = parse_fixture_manifest(
            json.loads(args.manifest.read_text(encoding="utf-8-sig")), args.manifest.parent
        )
        work = []
        for fixture in fixtures:
            raw_html, retrieved_at, article = _read_local_article(
                parser, fixture.path, fixture.source
            )
            def assess(_headline: str, _paragraph: str, text: str) -> RelevanceDecision:
                decision = fixture.decisions.get(text)
                if decision is None:
                    raise ValueError(f"{fixture.path}: missing decision for a detected quote.")
                return RelevanceDecision(decision.status, decision.reason)

            selected = assess_article_quotes(article.headline, article.paragraphs, assess)
            if {candidate.text for candidate, _ in selected} != fixture.decisions.keys():
                raise ValueError(f"{fixture.path}: decision references an undetected quote.")
            work.append((fixture, raw_html, retrieved_at, article, selected))
    except (OSError, ValueError) as error:
        parser.error(f"Could not prepare fixture batch: {error}")

    quote_ids = set()
    with database_engine(parser) as engine:
        from sqlalchemy.exc import SQLAlchemyError

        from media_quotes_intelligence.infrastructure.quote_store import (
            finish_batch_run,
            read_report_quotes,
            record_quote_check,
            start_batch_run,
        )
        from media_quotes_intelligence.infrastructure.report_decision_store import (
            record_report_decision,
        )

        run_id = start_batch_run(engine)
        stage = "store_quotes"
        try:
            for fixture, raw_html, retrieved_at, article, selected in work:
                evidence = _fixture_evidence(fixture.source, raw_html, retrieved_at, article)
                for text in dict.fromkeys(candidate.text for candidate, _ in selected):
                    decision = fixture.decisions[text]
                    if decision.status != "relevant" or decision.category is None:
                        continue
                    quote_id = record_quote_check(
                        engine, evidence, text, relevance_reason=decision.reason,
                        batch_run_id=run_id,
                    )
                    if quote_id is None:
                        raise ValueError("A fixture quote failed verification during storage.")
                    record_report_decision(
                        engine, quote_id, category=decision.category,
                        superseded=decision.superseded, reason=decision.reason,
                        decided_by="fixture manifest",
                    )
                    quote_ids.add(quote_id)
            stage = "write_report"
            report_quotes = [
                ReportQuote(
                    quote_id=row["quote_id"],
                    text=row["text"],
                    category=row["category"],
                    source_name=row["source_name"],
                    publication_name=row["publication_name"],
                    published_on=row["published_at"].astimezone(UTC).date(),
                    article_title=row["headline"],
                    article_url=row["canonical_url"],
                    superseded=row["superseded"],
                )
                for row in read_report_quotes(engine, sorted(quote_ids))
            ]
            write_batch_report(args.output, render_rolling_report(report_quotes, args.date))
        except (OSError, ValueError, SQLAlchemyError, KeyboardInterrupt) as error:
            finish_batch_run(
                engine, run_id, stage=stage, status="failed",
                details={"error": type(error).__name__, "quote_count": len(quote_ids)},
            )
            parser.error(f"Batch run {run_id} failed at {stage}: {type(error).__name__}.")
        finish_batch_run(
            engine, run_id, stage=stage, status="succeeded",
            details={"report": args.output.name, "quote_count": len(quote_ids)},
        )
    print(f"Processed {len(fixtures)} fixture articles. Batch run {run_id} wrote {args.output}")
    return 0


def run_offline_daily(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence offline-daily",
        description="Run the offline fixture pipeline once for a UTC report date.",
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--date", type=date.fromisoformat, help="Report date (default: today in UTC)")
    parser.add_argument(
        "--reports-dir", type=Path, default=Path(os.environ.get("MQI_REPORT_DIR", "reports")),
    )
    args = parser.parse_args(argv)
    report_date = args.date if args.date is not None else datetime.now(UTC).date()
    if report_date < date.min + timedelta(days=14):
        parser.error("Report date must allow a full 14-day window.")

    output = args.reports_dir / f"{report_date.isoformat()}-offline.md"
    if not output.is_symlink() and output.is_file():
        print(f"Daily report already exists: {output}")
        return 0
    try:
        args.reports_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        parser.error(f"Could not prepare report directory: {error}")
    return run_offline_batch([
        "--manifest", str(args.manifest), "--date", report_date.isoformat(),
        "--output", str(output),
    ])


def review_offline_selection(
    parser: argparse.ArgumentParser,
    selected: list[tuple[dict, bytes, datetime, BBCArticle | ReutersArticle]],
    model: str,
    api_key: str,
    save: bool,
) -> None:
    import httpx

    from media_quotes_intelligence.infrastructure.openai_inference import (
        InferenceError,
        OpenAIQuoteRelevance,
    )
    from media_quotes_intelligence.pipeline.relevance import assess_article_quotes

    reviewed = []
    try:
        with httpx.Client() as client:
            assessor = OpenAIQuoteRelevance(client, api_key, model)
            for result, raw_html, retrieved_at, article in selected:
                assessments = assess_article_quotes(article.headline, article.paragraphs, assessor)
                result["quotes"] = [
                    {**asdict(candidate), "relevance": asdict(decision), "quote_id": None}
                    for candidate, decision in assessments
                ]
                reviewed.append((result, raw_html, retrieved_at, article))
    except (InferenceError, ValueError) as error:
        parser.error(f"Could not assess selected quotes: {error}")

    if save:
        with database_engine(parser) as engine:
            from media_quotes_intelligence.infrastructure.quote_store import record_quote_check

            for result, raw_html, retrieved_at, article in reviewed:
                evidence = _fixture_evidence(
                    result["source"], raw_html, retrieved_at, article, canonical_url=result["url"],
                )
                for quote in result["quotes"]:
                    decision = quote["relevance"]
                    if decision["status"] == "relevant":
                        quote["quote_id"] = record_quote_check(
                            engine, evidence, quote["text"],
                            relevance_reason=decision["reason"], relevance_model=model,
                        )


def write_selection_draft(
    parser: argparse.ArgumentParser,
    results: list[dict],
    model: str,
    api_key: str,
    report_date: date,
    output: Path,
) -> None:
    import httpx

    from media_quotes_intelligence.infrastructure.openai_inference import (
        InferenceError,
        OpenAIDecisionReviewer,
        OpenAISectionInference,
    )
    from media_quotes_intelligence.pipeline.decision_proposals import (
        REPORT_CATEGORIES,
        VerifiedQuoteEvidence,
        propose_report_decision,
    )
    from media_quotes_intelligence.pipeline.fixture_batch import write_batch_report
    from media_quotes_intelligence.pipeline.reporting import ReportQuote, generate_report_with_inferences

    saved = [
        quote for result in results for quote in result.get("quotes", [])
        if quote.get("quote_id") is not None
    ]
    quote_ids = sorted({quote["quote_id"] for quote in saved})
    with database_engine(parser) as engine:
        from media_quotes_intelligence.infrastructure.quote_store import read_report_quotes

        rows = read_report_quotes(engine, quote_ids)
    evidence = {
        row["quote_id"]: VerifiedQuoteEvidence(row["quote_id"], row["text"], row["published_at"])
        for row in rows
    }
    if evidence.keys() != set(quote_ids):
        parser.error("Some saved quotes could not be read back for the draft.")

    proposals = {}
    report_quotes = []
    try:
        with httpx.Client() as client:
            reviewer = OpenAIDecisionReviewer(client, api_key, model)
            for row in rows:
                quote_id = row["quote_id"]
                if row["superseded"]:
                    continue
                proposal = propose_report_decision(
                    evidence[quote_id], evidence.values(), REPORT_CATEGORIES, reviewer,
                )
                proposals[quote_id] = asdict(proposal)
                report_quotes.append(ReportQuote(
                    quote_id=quote_id,
                    text=row["text"],
                    category=row["category"] or proposal.category,
                    source_name=row["source_name"],
                    publication_name=row["publication_name"],
                    published_on=row["published_at"].astimezone(UTC).date(),
                    article_title=row["headline"],
                    article_url=row["canonical_url"],
                ))
            markdown = generate_report_with_inferences(
                report_quotes, report_date, OpenAISectionInference(client, api_key, model),
            )
        notice = "> Draft for review. Proposed supersession has no effect until recorded."
        write_batch_report(output, markdown.replace("\n\n", f"\n\n{notice}\n\n", 1))
    except (InferenceError, OSError, ValueError) as error:
        parser.error(f"Could not write the draft report: {error}")
    for quote in saved:
        quote["proposal"] = proposals.get(quote["quote_id"])


def select_offline_articles(argv: list[str]) -> int:
    from media_quotes_intelligence.infrastructure.sources.bbc import discover_bbc_article_urls
    from media_quotes_intelligence.infrastructure.sources.reuters import discover_reuters_article_urls
    from media_quotes_intelligence.pipeline.article_selection import select_article_reason
    from media_quotes_intelligence.pipeline.quotes import detect_quote_candidates

    parser = argparse.ArgumentParser(
        prog="python -m media_quotes_intelligence offline-select",
        description="Discover and filter articles from saved publisher pages.",
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--openai-model", help="Assess detected quotes with this model")
    parser.add_argument("--save-fixture", action="store_true", help="Save relevant quotes")
    parser.add_argument("--draft-report", type=Path, help="Write a reviewable Markdown draft")
    parser.add_argument("--report-date", type=date.fromisoformat, help="Draft's UTC report date")
    args = parser.parse_args(argv)
    model = args.openai_model.strip() if args.openai_model is not None else ""
    if args.save_fixture and not model:
        parser.error("--save-fixture requires relevance assessment with --openai-model.")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if args.openai_model is not None and (not model or not api_key):
        parser.error("Provide a model name and set OPENAI_API_KEY to assess relevance.")
    if args.report_date is not None and args.draft_report is None:
        parser.error("--report-date requires --draft-report.")
    report_date = args.report_date or datetime.now(UTC).date()
    if args.draft_report is not None:
        if not args.save_fixture:
            parser.error("--draft-report requires --save-fixture and --openai-model.")
        if report_date < date.min + timedelta(days=14):
            parser.error("Report date must allow a full 14-day window.")
        if args.draft_report.exists() or not args.draft_report.parent.is_dir():
            parser.error("Choose a new draft report path in an existing directory.")
    discover = {"bbc": discover_bbc_article_urls, "reuters": discover_reuters_article_urls}
    base = args.manifest.parent
    results = []
    selected = []
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        if not isinstance(manifest, list) or not manifest:
            raise ValueError("Expected a nonempty list of saved publisher listings.")
        for entry in manifest:
            source = entry["source"]
            if source not in discover or not isinstance(entry["articles"], dict):
                raise ValueError("Each listing needs a supported source and an article path map.")
            listing = (base / entry["listing"]).read_text(encoding="utf-8-sig")
            for url in discover[source](listing):
                path = entry["articles"].get(url)
                if path is None:
                    results.append({"source": source, "url": url, "status": "unavailable"})
                    continue
                raw_html, retrieved_at, article = _read_local_article(parser, base / path, source)
                reason = select_article_reason(article.headline, article.paragraphs)
                result = {
                    "source": source, "url": url, "headline": article.headline,
                    "status": "selected" if reason else "excluded",
                    "reason": reason or "no_matching_topic_terms",
                    "quotes": [
                        asdict(quote) for quote in detect_quote_candidates(article.paragraphs)
                    ] if reason and not model else [],
                }
                results.append(result)
                if reason and model:
                    selected.append((result, raw_html, retrieved_at, article))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"Could not process saved listings: {error}")
    if model:
        review_offline_selection(parser, selected, model, api_key, args.save_fixture)
    if args.draft_report is not None:
        write_selection_draft(parser, results, model, api_key, report_date, args.draft_report)
    print(json.dumps(results, indent=2))
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv[:1] == ["quote-history"]:
        return quote_history(argv[1:])
    if argv[:1] == ["quote-decision"]:
        return record_quote_decision(argv[1:])
    if argv[:1] == ["quote-propose"]:
        return propose_quote_decision(argv[1:])
    if argv[:1] == ["quote-report"]:
        return quote_report(argv[1:])
    if argv[:1] == ["quote-scan"]:
        return scan_article_quotes(argv[1:])
    if argv[:1] == ["offline-run"]:
        return run_offline_batch(argv[1:])
    if argv[:1] == ["offline-daily"]:
        return run_offline_daily(argv[1:])
    if argv[:1] == ["offline-select"]:
        return select_offline_articles(argv[1:])

    parser = argparse.ArgumentParser(
        description="Verify a candidate quote against a local article HTML file.",
        epilog=(
            "Commands: quote-history, quote-decision, quote-propose, quote-report, "
            "quote-scan, offline-run, offline-daily, offline-select. "
            "Use --help after a command."
        ),
    )
    parser.add_argument(
        "--source", choices=("bbc", "reuters"), default="bbc",
        help="Article source (default: bbc)",
    )
    parser.add_argument("article", type=Path, help="Path to a UTF-8 HTML file")
    parser.add_argument("quote", help="Candidate quote to verify exactly")
    parser.add_argument(
        "--save-fixture", action="store_true",
        help="Record the check in DATABASE_URL as local fixture data",
    )
    args = parser.parse_args(argv)

    raw_html, retrieved_at, article = _read_local_article(parser, args.article, args.source)

    quote_id = None
    if args.save_fixture:
        with database_engine(parser) as engine:
            from media_quotes_intelligence.infrastructure.quote_store import record_quote_check

            evidence = _fixture_evidence(args.source, raw_html, retrieved_at, article)
            quote_id = record_quote_check(engine, evidence, args.quote)
        matches = quote_id is not None
    else:
        matches = select_verbatim_quotes_from_paragraphs(article.paragraphs, [args.quote])
    print(f"Headline: {article.headline}")
    print(f"Published: {article.published_at.isoformat()}")
    print("Quote: exact match" if matches else "Quote: no exact match")
    if quote_id is not None:
        print(f"Quote ID: {quote_id}")
    return 0 if matches else 1


if __name__ == "__main__":
    raise SystemExit(main())
