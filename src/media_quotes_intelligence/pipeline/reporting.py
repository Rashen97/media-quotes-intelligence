import re
from collections.abc import Callable, Iterable, Mapping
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


def _select_report_quotes(quotes: Iterable[ReportQuote], report_date: date) -> list[ReportQuote]:
    start = report_date - timedelta(days=14)
    return sorted(
        (
            item for item in quotes
            if start <= item.published_on < report_date and not item.superseded
        ),
        key=lambda item: (
            item.category.casefold(),
            item.category,
            -item.published_on.toordinal(),
            item.quote_id,
        ),
    )


def render_rolling_report(quotes: Iterable[ReportQuote], report_date: date) -> str:
    """Render the 14 complete calendar days before the report date."""
    return _render_report(_select_report_quotes(quotes, report_date), report_date, {})


def generate_report_with_inferences(
    quotes: Iterable[ReportQuote],
    report_date: date,
    infer_section: Callable[[str, tuple[str, ...]], str],
) -> str:
    """Ask for one brief inference per section using only its selected quotes."""
    selected = _select_report_quotes(quotes, report_date)
    inferences = {}
    for category, items in groupby(selected, key=lambda item: item.category):
        quote_texts = tuple(item.text for item in items)
        inference = " ".join(infer_section(category, quote_texts).split())
        if not inference:
            raise ValueError(f"Missing inference for category {category!r}")
        inferences[category] = inference
    return _render_report(selected, report_date, inferences)


def _render_report(
    selected: list[ReportQuote], report_date: date, inferences: Mapping[str, str]
) -> str:
    start = report_date - timedelta(days=14)
    end = report_date - timedelta(days=1)
    sections = [f"# Media Quotes Intelligence ({start.isoformat()} to {end.isoformat()})"]
    if not selected:
        sections.append("No eligible verified quotes for this period.")

    for category, items in groupby(selected, key=lambda item: item.category):
        sections.append(f"## {_markdown_label(category)}")
        if category in inferences:
            sections.append(f"**Inference** {_markdown_label(inferences[category])}")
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
