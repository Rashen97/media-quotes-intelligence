import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from media_quotes_intelligence.pipeline.relevance import RELEVANCE_STATUSES


def write_batch_report(path: Path, markdown: str) -> None:
    """Publish a complete report without overwriting an existing report."""
    with NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", newline="", delete=False
    ) as output:
        temporary = Path(output.name)
        try:
            output.write(markdown)
            output.close()
            os.link(temporary, path)
        finally:
            output.close()
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class FixtureDecision:
    status: str
    reason: str
    category: str | None
    superseded: bool


@dataclass(frozen=True)
class FixtureArticle:
    path: Path
    source: str
    decisions: dict[str, FixtureDecision]


def parse_fixture_manifest(value: object, base_dir: Path) -> list[FixtureArticle]:
    """Read labelled assessments for an offline run."""
    if not isinstance(value, list) or not value:
        raise ValueError("Expected a nonempty list of fixture articles.")
    articles = []
    for entry in value:
        if not isinstance(entry, dict):
            raise ValueError("Each fixture article must be an object.")
        path, source, raw_decisions = (
            entry.get("path"), entry.get("source"), entry.get("decisions")
        )
        if not isinstance(path, str) or not path.strip() or source not in ("bbc", "reuters"):
            raise ValueError("Each fixture requires a path and source (bbc or reuters).")
        if not isinstance(raw_decisions, dict):
            raise ValueError(f"{path}: expected decisions keyed by exact quote text.")

        decisions = {}
        for candidate, item in raw_decisions.items():
            if not isinstance(item, dict):
                raise ValueError(f"{path}: each quote decision must be an object.")
            status, reason, category = item.get("status"), item.get("reason"), item.get("category")
            superseded = item.get("superseded", False)
            if status not in RELEVANCE_STATUSES or not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"{path}: each quote decision needs a supported status and reason.")
            if not isinstance(superseded, bool):
                raise ValueError(f"{path}: superseded must be a boolean.")
            if status == "relevant" and (
                not isinstance(category, str) or not category.strip()
            ):
                raise ValueError(f"{path}: relevant quotes require a category.")
            decisions[candidate] = FixtureDecision(
                status, reason.strip(), category.strip() if isinstance(category, str) else None,
                superseded,
            )
        articles.append(FixtureArticle(base_dir / path, source, decisions))
    return articles
