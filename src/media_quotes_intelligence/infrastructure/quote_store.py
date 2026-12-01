import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Engine, RowMapping, text

from media_quotes_intelligence.domain.verification import is_verbatim_quote


@dataclass(frozen=True)
class ArticleEvidence:
    source_slug: str
    source_name: str
    canonical_url: str
    retrieved_url: str
    retrieved_at: datetime
    headline: str
    publication_name: str
    published_at: datetime
    parser_version: str
    paragraphs: tuple[str, ...]


def record_quote_check(
    engine: Engine,
    article: ArticleEvidence,
    candidate: str,
    *,
    relevance_reason: str | None = None,
    relevance_model: str | None = None,
    batch_run_id: int | None = None,
) -> int | None:
    """Verify one candidate and atomically record the article and check."""
    metadata = {
        "slug": article.source_slug,
        "name": article.source_name,
        "canonical_url": article.canonical_url,
        "retrieved_url": article.retrieved_url,
        "headline": article.headline,
        "publication_name": article.publication_name,
        "parser_version": article.parser_version,
    }
    if any(not value.strip() for value in metadata.values()):
        raise ValueError("Article metadata must be nonblank")
    if article.published_at.utcoffset() is None or article.retrieved_at.utcoffset() is None:
        raise ValueError("Article timestamps must be timezone-aware")

    started_at = datetime.now(UTC)
    match = next(
        (
            (index, paragraph.index(candidate))
            for index, paragraph in enumerate(article.paragraphs)
            if is_verbatim_quote(candidate, paragraph)
        ),
        None,
    )
    candidate_digest = hashlib.sha256(candidate.encode("utf-8")).digest()
    body = json.dumps(
        ["paragraphs-v1", article.paragraphs], ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")

    with engine.begin() as connection:
        source_id = connection.execute(text("""
            INSERT INTO sources (slug, name) VALUES (:slug, :name)
            ON CONFLICT (slug) DO NOTHING RETURNING id
        """), metadata).scalar_one_or_none()
        if source_id is None:
            source_id = connection.execute(
                text("SELECT id FROM sources WHERE slug = :slug"), metadata
            ).scalar_one()
        article_id = connection.execute(text("""
            INSERT INTO articles (source_id, canonical_url) VALUES (:source_id, :canonical_url)
            ON CONFLICT (source_id, canonical_url) DO NOTHING RETURNING id
        """), {**metadata, "source_id": source_id}).scalar_one_or_none()
        if article_id is None:
            article_id = connection.execute(text("""
                SELECT id FROM articles WHERE source_id = :source_id AND canonical_url = :canonical_url
            """), {**metadata, "source_id": source_id}).scalar_one()
        run_id = batch_run_id
        if run_id is None:
            run_id = connection.execute(text("""
                INSERT INTO processing_runs (started_at, status)
                VALUES (:started_at, 'running') RETURNING id
            """), {"started_at": started_at}).scalar_one()
        retrieval_id = connection.execute(text("""
            INSERT INTO article_retrievals
                (article_id, run_id, retrieved_at, retrieved_url, headline,
                 publication_name, published_at, parser_version, body_sha256)
            VALUES
                (:article_id, :run_id, :retrieved_at, :retrieved_url, :headline,
                 :publication_name, :published_at, :parser_version, :body_sha256)
            RETURNING id
        """), {
            **metadata,
            "article_id": article_id,
            "run_id": run_id,
            "retrieved_at": article.retrieved_at,
            "published_at": article.published_at,
            "body_sha256": hashlib.sha256(body).digest(),
        }).scalar_one()

        checked_at = datetime.now(UTC)
        quote_id = None
        if match is not None:
            quote_params = {
                "article_id": article_id,
                "candidate": candidate,
                "digest": candidate_digest,
                "checked_at": checked_at,
            }
            quote_id = connection.execute(text("""
                INSERT INTO quotes (article_id, text, text_sha256, extracted_at)
                VALUES (:article_id, :candidate, :digest, :checked_at)
                ON CONFLICT (article_id, text_sha256) DO NOTHING RETURNING id
            """), quote_params).scalar_one_or_none()
            if quote_id is None:
                quote_id, stored_text = connection.execute(text("""
                    SELECT id, text FROM quotes
                    WHERE article_id = :article_id AND text_sha256 = :digest
                """), quote_params).one()
                if stored_text != candidate:
                    raise ValueError("Quote digest collision")

        paragraph_index, start_offset = match if match is not None else (None, None)
        connection.execute(text("""
            INSERT INTO quote_verifications
                (article_id, quote_id, retrieval_id, checked_at, verifier_version,
                 outcome, reason_code, candidate_sha256, paragraph_index, start_offset, end_offset)
            VALUES
                (:article_id, :quote_id, :retrieval_id, :checked_at, 'verbatim-v1',
                 :outcome, :reason_code, :candidate_sha256, :paragraph_index, :start_offset, :end_offset)
        """), {
            "article_id": article_id,
            "quote_id": quote_id,
            "retrieval_id": retrieval_id,
            "checked_at": checked_at,
            "outcome": "accepted" if match is not None else "rejected",
            "reason_code": None if match is not None else "no_exact_match",
            "candidate_sha256": None if match is not None else candidate_digest,
            "paragraph_index": paragraph_index,
            "start_offset": start_offset,
            "end_offset": start_offset + len(candidate) if start_offset is not None else None,
        })
        if batch_run_id is None:
            connection.execute(text("""
                UPDATE processing_runs SET status = 'succeeded', finished_at = :finished_at
                WHERE id = :run_id
            """), {"run_id": run_id, "finished_at": checked_at})
        if relevance_reason is not None and quote_id is not None:
            connection.execute(text("""
                INSERT INTO processing_events
                    (run_id, source_id, article_id, occurred_at, stage, outcome, details)
                VALUES
                    (:run_id, :source_id, :article_id, :checked_at, 'quote_relevance',
                     'relevant', CAST(:details AS jsonb))
            """), {
                "run_id": run_id,
                "source_id": source_id,
                "article_id": article_id,
                "checked_at": checked_at,
                "details": json.dumps({
                    "quote_id": quote_id, "reason": relevance_reason, "model": relevance_model,
                }),
            })
    return quote_id


def start_batch_run(engine: Engine) -> int:
    with engine.begin() as connection:
        return connection.execute(text("""
            INSERT INTO processing_runs (started_at, status)
            VALUES (now(), 'running') RETURNING id
        """)).scalar_one()


def finish_batch_run(
    engine: Engine, run_id: int, *, stage: str, status: str, details: dict[str, object]
) -> None:
    with engine.begin() as connection:
        connection.execute(text("""
            UPDATE processing_runs SET status = :status, finished_at = now()
            WHERE id = :run_id AND status = 'running'
        """), {"run_id": run_id, "status": status})
        connection.execute(text("""
            INSERT INTO processing_events (run_id, occurred_at, stage, outcome, details)
            VALUES (:run_id, now(), :stage, :status, CAST(:details AS jsonb))
        """), {
            "run_id": run_id, "stage": stage, "status": status, "details": json.dumps(details),
        })


def read_quote_history(engine: Engine, quote_id: int) -> list[RowMapping]:
    """Read accepted verification evidence in the order the checks were recorded."""
    with engine.connect() as connection:
        return list(connection.execute(text("""
            SELECT q.id AS quote_id, q.text, q.extracted_at, s.id AS source_id,
                   s.name AS source_name, a.canonical_url, r.retrieved_url,
                   r.headline, r.publication_name, r.published_at, r.retrieved_at,
                   r.parser_version, r.body_sha256, run.id AS run_id,
                   run.status AS run_status, v.checked_at, v.verifier_version,
                   v.paragraph_index, v.start_offset, v.end_offset
            FROM quotes q
            JOIN articles a ON a.id = q.article_id
            JOIN sources s ON s.id = a.source_id
            JOIN quote_verifications v ON v.quote_id = q.id
            JOIN article_retrievals r ON r.id = v.retrieval_id
            JOIN processing_runs run ON run.id = r.run_id
            WHERE q.id = :quote_id
            ORDER BY v.id
        """), {"quote_id": quote_id}).mappings())


def read_dashboard_overview(engine: Engine, today: date) -> dict:
    start = today - timedelta(days=13)
    with engine.connect() as connection:
        totals = connection.execute(text("""
            SELECT count(*) AS verified,
                   count(*) FILTER (WHERE decision.superseded) AS superseded,
                   count(DISTINCT decision.category)
                       FILTER (WHERE NOT decision.superseded) AS categories
            FROM quotes q
            LEFT JOIN LATERAL (
                SELECT category, superseded FROM quote_report_decisions
                WHERE quote_id = q.id ORDER BY id DESC LIMIT 1
            ) decision ON true
        """)).mappings().one()
        sources = connection.execute(text("""
            SELECT s.name, count(*) AS count
            FROM quotes q
            JOIN articles a ON a.id = q.article_id
            JOIN sources s ON s.id = a.source_id
            GROUP BY s.name ORDER BY count DESC, s.name
        """)).mappings()
        counts = connection.execute(text("""
            SELECT (extracted_at AT TIME ZONE 'UTC')::date AS day, count(*) AS count
            FROM quotes
            WHERE extracted_at >= :start AND extracted_at < :end
            GROUP BY day
        """), {
            "start": datetime.combine(start, time.min, UTC),
            "end": datetime.combine(today + timedelta(days=1), time.min, UTC),
        }).all()
        source_totals = [dict(row) for row in sources]
    by_day = dict(counts)
    days = [start + timedelta(days=index) for index in range(14)]
    return {
        "totals": dict(totals),
        "sources": source_totals,
        "activity": [{"day": day, "count": by_day.get(day, 0)} for day in days],
    }


def list_processing_runs(engine: Engine, limit: int) -> list[RowMapping]:
    """Return recent processing runs with their recorded event outcomes."""
    with engine.connect() as connection:
        return list(connection.execute(text("""
            SELECT run.id, run.started_at, run.finished_at, run.status,
                   COALESCE(events.items, '[]'::jsonb) AS events
            FROM processing_runs run
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(
                    jsonb_build_object('stage', e.stage, 'outcome', e.outcome)
                    ORDER BY e.occurred_at, e.id
                ) AS items
                FROM processing_events e WHERE e.run_id = run.id
            ) events ON true
            ORDER BY run.started_at DESC, run.id DESC
            LIMIT :limit
        """), {"limit": limit}).mappings())


def list_verified_quotes(engine: Engine, *, limit: int, offset: int) -> list[RowMapping]:
    """Return a stable page of quotes with their latest accepted metadata."""
    with engine.connect() as connection:
        return list(connection.execute(text("""
            SELECT q.id AS quote_id, q.text, q.extracted_at, s.slug AS source_slug,
                   s.name AS source_name, a.canonical_url, latest.headline,
                   latest.publication_name, latest.published_at,
                   decision.category, decision.superseded
            FROM quotes q
            JOIN articles a ON a.id = q.article_id
            JOIN sources s ON s.id = a.source_id
            JOIN LATERAL (
                SELECT r.headline, r.publication_name, r.published_at
                FROM quote_verifications v
                JOIN article_retrievals r ON r.id = v.retrieval_id
                WHERE v.quote_id = q.id AND v.outcome = 'accepted'
                ORDER BY v.checked_at DESC, v.id DESC LIMIT 1
            ) latest ON true
            LEFT JOIN LATERAL (
                SELECT category, superseded FROM quote_report_decisions
                WHERE quote_id = q.id ORDER BY id DESC LIMIT 1
            ) decision ON true
            ORDER BY latest.published_at DESC, q.id DESC
            LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings())


def read_report_quotes(
    engine: Engine, quote_ids: list[int] | None = None
) -> list[RowMapping]:
    """Read verified quotes with their latest evidence and report decisions."""
    if quote_ids == []:
        return []
    with engine.connect() as connection:
        return list(connection.execute(text("""
            SELECT DISTINCT ON (q.id)
                   q.id AS quote_id, q.text, s.name AS source_name, a.canonical_url,
                   r.headline, r.publication_name, r.published_at,
                   decision.category, decision.superseded
            FROM quotes q
            JOIN articles a ON a.id = q.article_id
            JOIN sources s ON s.id = a.source_id
            JOIN quote_verifications v ON v.quote_id = q.id AND v.outcome = 'accepted'
            JOIN article_retrievals r ON r.id = v.retrieval_id
            LEFT JOIN LATERAL (
                SELECT category, superseded FROM quote_report_decisions
                WHERE quote_id = q.id ORDER BY id DESC LIMIT 1
            ) decision ON true
            WHERE (CAST(:quote_ids AS bigint[]) IS NULL AND decision.category IS NOT NULL)
               OR q.id = ANY(CAST(:quote_ids AS bigint[]))
            ORDER BY q.id, v.checked_at DESC, v.id DESC
        """), {"quote_ids": quote_ids}).mappings())
