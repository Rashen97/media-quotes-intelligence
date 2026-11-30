import argparse
from pathlib import Path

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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify a candidate quote against a local article HTML file.",
    )
    parser.add_argument(
        "--source", choices=("bbc", "reuters"), default="bbc",
        help="Article source (default: bbc)",
    )
    parser.add_argument("article", type=Path, help="Path to a UTF-8 HTML file")
    parser.add_argument("quote", help="Candidate quote to verify exactly")
    args = parser.parse_args()

    parse_article = parse_reuters_article if args.source == "reuters" else parse_bbc_article
    try:
        article = parse_article(args.article.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeError, BBCArticleParseError, ReutersArticleParseError) as error:
        parser.error(f"{args.article}: {error}")

    matches = select_verbatim_quotes_from_paragraphs(article.paragraphs, [args.quote])
    print(f"Headline: {article.headline}")
    print(f"Published: {article.published_at.isoformat()}")
    print("Quote: exact match" if matches else "Quote: no exact match")
    return 0 if matches else 1


if __name__ == "__main__":
    raise SystemExit(main())
