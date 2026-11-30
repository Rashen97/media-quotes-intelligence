import argparse
import hashlib
import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from media_quotes_intelligence.infrastructure.sources.bbc import (
    BBCArticleParseError,
    parse_bbc_article,
)
from media_quotes_intelligence.infrastructure.sources.reuters import (
    ReutersArticleParseError,
    parse_reuters_article,
)
from media_quotes_intelligence.pipeline.quotes import (
    select_verbatim_quotes_from_paragraphs,
)

if TYPE_CHECKING:
    from sqlalchemy import Engine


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
        engine = create_engine(url, hide_parameters=True)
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


def main() -> int:
    argv = sys.argv[1:]
    if argv[:1] == ["quote-history"]:
        return quote_history(argv[1:])

    parser = argparse.ArgumentParser(
        description="Verify a candidate quote against a local article HTML file.",
        epilog="Use quote-history QUOTE_ID to read saved verification history.",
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

    parse_article = parse_reuters_article if args.source == "reuters" else parse_bbc_article
    try:
        raw_html = args.article.read_bytes()
        retrieved_at = datetime.now(UTC)
        article = parse_article(raw_html.decode("utf-8-sig"))
    except (OSError, UnicodeError, BBCArticleParseError, ReutersArticleParseError) as error:
        parser.error(f"{args.article}: {error}")

    quote_id = None
    if args.save_fixture:
        with database_engine(parser) as engine:
            from media_quotes_intelligence.infrastructure.quote_store import (
                ArticleEvidence,
                record_quote_check,
            )

            source_name = "BBC" if args.source == "bbc" else "Reuters"
            fixture_uri = f"urn:mqi:fixture:sha256:{hashlib.sha256(raw_html).hexdigest()}"
            evidence = ArticleEvidence(
                source_slug=f"fixture-{args.source}",
                source_name=f"{source_name} demo fixture",
                canonical_url=fixture_uri,
                retrieved_url=fixture_uri,
                retrieved_at=retrieved_at,
                headline=article.headline,
                publication_name=f"{source_name} demo fixture",
                published_at=article.published_at,
                parser_version=f"{args.source}-html-v1",
                paragraphs=article.paragraphs,
            )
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
