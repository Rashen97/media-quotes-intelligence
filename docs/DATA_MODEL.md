# Quote data model

This draft defines the first PostgreSQL persistence milestone. It supports
verified quotes, source metadata, and an audit trail from retrieval through
verification.

## Apply the initial migration

From the repository root, install the database dependencies in the project
environment. Set `DATABASE_URL` to your PostgreSQL connection URL in
`postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE` format, then run:

```powershell
conda run --name media-quotes-py312 python -m pip install -e ".[database,test]"
conda run --name media-quotes-py312 python -m alembic upgrade head
conda run --name media-quotes-py312 python -m alembic current
```

The initial migration is `0001_quote_persistence`. Migration
`0002_quote_report_decisions` adds report decision history. Run migration
experiments against a disposable PostgreSQL database.

The persistence integration test writes synthetic fixture records. Set
`MQI_TEST_DATABASE_URL` to the connection URL of a **disposable database**
after migrating it, then run:

```powershell
conda run --name media-quotes-py312 python -m pytest -q tests/integration/test_quote_store.py
```

## Records and relationships

| Record | Fields and relationships |
| --- | --- |
| **Source** | `id`, unique `slug`, and `name`. BBC and Reuters are separate source records. |
| **Article** | `id`, `source_id` referencing the source, and `canonical_url`. The pair `(source_id, canonical_url)` is unique. |
| **Processing run** | `id`, `started_at`, `finished_at`, and `status`. One run can attempt multiple articles. |
| **Article retrieval** | `id`, `article_id`, `run_id`, `retrieved_at`, `retrieved_url`, `headline`, `publication_name`, `published_at`, `parser_version`, and `body_sha256`. Each successful retrieval captures the metadata and body fingerprint used for that verification run. |
| **Quote** | `id`, `article_id`, `text`, `text_sha256`, and `extracted_at`. The extraction timestamp records first acceptance. Quote identity is scoped to the article and exact text. |
| **Quote verification** | `id`, `quote_id` for an accepted match, `retrieval_id`, `checked_at`, `verifier_version`, `outcome`, and `reason_code` for rejections. Successful checks record `paragraph_index`, `start_offset`, and `end_offset`. Rejected candidates can be audited with a candidate digest and a reason code. |
| **Processing event** | `id`, `run_id`, optional `source_id` and `article_id`, `occurred_at`, `stage`, `outcome`, and structured `details`. This includes failures such as a timeout before any retrieval record exists. |

The assessment's quote ID, quote text, and extraction date come from **Quote**.
Source ID and name come from **Source**, and the article web link comes from
**Article**. The accepted **Article retrieval** supplies the article name
(headline), publication name, and publication date. Report queries follow the
verification record to the metadata captured during that check.

## Integrity and repeat runs

- Require a source, canonical URL, headline, publication name, and
  timezone-aware publication timestamp before accepting a quote. Store
  timestamps with time zone. Preserve the exact parsed quote text, including
  punctuation and whitespace within the passage.
- Compute the quote fingerprint over the exact UTF-8 text. Enforce uniqueness
  on `(article_id, text_sha256)` and compare the stored text on a digest
  conflict before reusing the quote ID. Save the quote and its accepted
  verification in the same transaction. A later run can link an existing
  quote to a new retrieval and verification.
- Keep retrievals and checks as historical records. Compute the article body
  fingerprint over an unambiguous, versioned serialization of the ordered
  parsed paragraphs. Match offsets are zero-based Unicode character indexes
  within the paragraph, with an exclusive end offset. A fingerprint and
  offsets help identify the input used. Replaying the check requires access
  to that version of the text under the source's terms.
- Each verification carries the article ID alongside the quote and retrieval
  IDs. Composite foreign keys require those records to belong to the same
  article. The outcome constraint requires offsets for accepted checks and a
  candidate digest and reason code for rejected checks.
- Keep report and LLM retrieval fields relational. Use JSONB for optional
  processing details, and return selected quote text with source, date, and
  provenance as structured context.

## Example audit trail

An offline BBC run retrieves the fictional briefing fixture and records the
headline, publication timestamp, parser version, and body fingerprint. The
verifier finds `“We’ll continue.”` within the first paragraph and records its
offsets against that retrieval. The quote stores the exact text and its first
extraction timestamp. Running the fixture again reuses the same quote ID and
adds a record of the later check.

## Report decision history

Each decision records an accepted quote ID, category, superseded status,
reason, decision author, and timestamp. A change adds a row and preserves
earlier decisions. The highest decision ID is the current decision for a
quote. Reports use that decision by default. The CLI accepts a JSON override
for a specific report.

Relevance decisions belong to a separate stage. Live ingestion and
historical backfill depend on approved access to article text.
