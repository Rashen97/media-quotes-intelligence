import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from urllib.parse import quote, urlsplit


@dataclass(frozen=True)
class ReportQuote:
    quote_id: int
    text: str
    category: str
    source_name: str
    publication_name: str
    published_on: date
    article_title: str
    article_url: str
    superseded: bool = False


def _markdown_label(text: str) -> str:
    line = " ".join(text.splitlines())
    return re.sub(r"([\\`*_{}\[\]<>()#+\-.!|&~])", r"\\\1", line)


def _article_reference(item: ReportQuote) -> str:
    title = _markdown_label(item.article_title)
    try:
        url = urlsplit(item.article_url)
    except ValueError:
        return title
    if url.scheme not in {"https", "http"} or not url.hostname:
        return title
    target = quote(item.article_url, safe=":/?#[]@!$&'()*+,;=%")
    return f"[{title}](<{target}>)"


def render_rolling_report(quotes: Iterable[ReportQuote], report_date: date) -> str:
    """Render the 14 complete calendar days before the report date."""
    start = report_date - timedelta(days=14)
    end = report_date - timedelta(days=1)
    selected = sorted(
        (
            item for item in quotes
            if start <= item.published_on <= end and not item.superseded
        ),
        key=lambda item: (
            item.category.casefold(),
            item.category,
            -item.published_on.toordinal(),
            item.quote_id,
        ),
    )
    sections = [f"# Media Quotes Intelligence ({start.isoformat()} to {end.isoformat()})"]
    if not selected:
        sections.append("No eligible verified quotes for this period.")

    for category, items in groupby(selected, key=lambda item: item.category):
        sections.append(f"## {_markdown_label(category)}")
        for item in items:
            longest_run = max((len(run) for run in re.findall(r"`+", item.text)), default=0)
            fence = "`" * max(3, longest_run + 1)
            source = _markdown_label(item.source_name)
            publication = _markdown_label(item.publication_name)
            sections.append(
                f"{fence}\n{item.text}\n{fence}\n\n"
                f"- **Source** {source}\n"
                f"- **Publication** {publication}\n"
                f"- **Published** {item.published_on.isoformat()}\n"
                f"- **Article** {_article_reference(item)}"
            )

    return "\n\n".join(sections) + "\n"
