# Architecture

## Component responsibilities

- The data pipeline discovers and parses articles through source adapters,
  assesses candidate quotes, verifies their exact wording against the article,
  and writes verified quotes and processing records. It also produces the
  rolling Markdown report.
- The read-only FastAPI backend serves stored quotes, verification history,
  source totals, and processing runs from PostgreSQL. It serves Markdown
  reports from the configured local report directory.
- The frontend reads from the API and presents reports, filters, and pipeline
  status.
- The domain package contains shared concepts and rules, including the
  requirements a candidate must meet to become a verified quote.
- Infrastructure modules handle source-specific parsing, database access,
  and LLM providers.

The API and pipeline share one Python package and run through separate
entry points. The offline workflow reads saved or synthetic pages. Publisher
acquisition and historical backfill remain pending.

## Quote verification boundary

The pipeline detects explicitly marked passages. An LLM may assess their
relevance, draft category or supersession proposals, and generate section
inferences. The pipeline
must verify that the exact text occurs as one continuous passage in the
acquired article before accepting it. The pipeline records the verification
result and processing run so the decision can be audited.

## Repository layout

```text
media-quotes-intelligence/
├── docs/
├── src/
│   └── media_quotes_intelligence/
│       ├── domain/           # Shared models and verification rules
│       ├── pipeline/         # Ingestion and report generation
│       ├── dashboard_api.py  # Read-only FastAPI endpoints
│       └── infrastructure/  # Source adapters, PostgreSQL, and LLM providers
├── migrations/              # Alembic database migrations
├── tests/
│   └── fixtures/            # Sample articles and expected outputs
├── frontend/                # Dashboard
└── README.md
```

The pipeline and API depend on the shared domain. The domain does not depend
on FastAPI, PostgreSQL, or an LLM provider. Reuters and BBC parsing stays
inside their respective source adapters.
