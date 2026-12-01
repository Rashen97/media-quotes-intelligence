# Media Quotes Intelligence

Media Quotes Intelligence verifies, stores, and reports quotations about
Russia’s war on Ukraine. The runnable demo uses BBC and Reuters fixtures.
Automated publisher access and the backfill from 1 October 2026 remain pending.

## Reviewer quickstart

Prerequisites are Python 3.12, Node.js 24 with npm, and a running Docker
engine. Run the commands from the root of a fresh checkout. The PostgreSQL
credentials below are for the disposable localhost demo database.

```powershell
python -m venv .venv
$demoPython = '.\.venv\Scripts\python.exe'
& $demoPython -m pip install -e ".[api,database,test]"
docker run --rm --name mqi-review-db -d -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=mqi_review_demo -e POSTGRES_DB=mqi_review postgres:17
docker logs -f mqi-review-db
```

Wait for PostgreSQL to finish initialization and accept connections, then
press Ctrl+C to leave the log viewer. The database keeps running.

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://postgres:mqi_review_demo@127.0.0.1:55432/mqi_review'
& $demoPython -m alembic upgrade head
& $demoPython -m media_quotes_intelligence offline-daily --manifest tests/fixtures/offline_manifest.json --date 2026-11-16
& $demoPython -m uvicorn media_quotes_intelligence.dashboard_api:create_app --factory --host 127.0.0.1 --port 8000
```

Leave the API running. In a second PowerShell terminal at the repository root:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open the local URL printed by Vite. The demo should show one verified BBC
fixture quote, its verification run, and `2026-11-16-offline.md`. The Reuters
candidate is labelled uncertain in this manifest and is omitted from that
report. The fixed report date keeps the fixture publications in the 14-day
window. No publisher or LLM credentials are used by the demo.

If port 8000 is already in use, choose another `--port` for Uvicorn and set
`MQI_API_TARGET` to the matching URL in the Vite terminal before starting it.

When finished, stop the two servers with Ctrl+C and run
`docker stop mqi-review-db` to remove the disposable database container.

## Assessment walkthrough

1. Open **Quote database** and select “We’ll continue.”. Check its source,
   article title, publication date, verification run ID, and paragraph offsets.
2. Open **Run Logs** and locate that run. Its events record relevance and
   report writing.
3. Open **Reports**, select `2026-11-16-offline.md`, and find the same passage
   under International Support. The original punctuation and wording are
   preserved.

The labelled report test checks whether current quotations appear verbatim,
superseded quotations remain in storage, and irrelevant or uncertain
candidates stay out of the report. Automated inference tests use simulated
responses and check that only eligible quotes reach the model. A separate
real OpenAI run on synthetic material assessed five candidates, saved two,
and generated a two-sentence inference. Review confirmed that both sentences
were supported by the selected quotes. See the
[synthetic model draft](docs/examples/synthetic-model-draft.md). Real publisher
coverage, historical backfill, and broader model quality remain unverified.
See [AI usage](AI_USAGE.md) for how AI assisted development and how the work
was checked.

## Verification principle

A quotation is accepted only when code verifies that its exact text appears
as a continuous passage in the acquired article. Each accepted quote must
be traceable to its source URL, publication date, retrieval time, and
processing run.

AI may assess relevance and draft clearly labelled report inferences.
The article supplies the verified wording, which the report preserves.

## Architecture and design decisions

```mermaid
flowchart LR
    Pages["Saved BBC and Reuters pages"] --> Select["Discover, select and parse"]
    Select --> Detect["Detect candidate passages"]
    Detect --> Verify["Check exact text and paragraph offsets"]
    Verify --> Assess["Assess relevance"]
    Assess -->|"Relevant and verified"| DB[("PostgreSQL: quotes, evidence and run logs")]
    DB --> Report["14-day Markdown report"]
    DB --> API["Read-only FastAPI"]
    Report --> API --> UI["React dashboard"]
    Model["Optional OpenAI"] -.-> Assess
    Model -.-> Review["Draft category and supersession proposals"]
    Review -->|"Approved decision"| DB
    Model -.->|"Section inference"| Report
```

| Concern | Design choice and trade-off |
| --- | --- |
| AI and pipeline | Deterministic extraction, exact-match verification, and report rendering protect the source wording. AI can assess relevance, propose decisions, and draft inferences. Supersession proposals require review before changing report eligibility. |
| Retrieval and context | PostgreSQL joins link selected quotes to source metadata and verification evidence. Section inferences receive only that section's eligible quotes. The relevance check receives the candidate, its paragraph, and the headline. |
| Reliability | The CLI bounds database connection waits. An offline batch records failure stages, and retries reuse quote IDs. Reports are published as complete files with no overwrite. A database outage before the run starts is recorded by the calling scheduler rather than PostgreSQL. |
| Auditability | Source and article identifiers, run IDs, exact offsets, and content fingerprints trace saved quotes to the snapshot used. Decision history retains changes to category and supersession. Replaying verification requires the original snapshot. |
| Scalability | The read-only API pages quote results and the database indexes key lookup paths. The CLI processes its batch synchronously. Throughput under production volumes has yet to be measured. |
| Cost and tokens | The topic filter runs before model assessment. Model calls are opt-in and have output token limits. The repeatable offline demo uses supplied decisions, which avoids API usage. |

See the [architecture notes](docs/ARCHITECTURE.md) and
[data model](docs/DATA_MODEL.md) for details.

### Quote coverage

Two labelled synthetic articles exercise the BBC and Reuters parsers and the
candidate extractor. Each test adds 250 unquoted background paragraphs. Of five
labelled quotations, the baseline extractor found three and produced one
extra candidate. The updated extractor finds all five with no extras. It
keeps the outer passage in a nested curly double quotation, recognises curly
single-quoted passages, and preserves exact text and offsets. Unrelated page
text and cross-paragraph fragments are excluded in these fixtures. These
results measure extraction on the labelled examples. The relevance check
runs separately.

## Source coverage

BBC article discovery, parsing, and exact quote verification have been checked
against manually saved BBC pages. The repository demo uses synthetic fixtures
and runs without network access or credentials.

Reuters article parsing and exact quote verification are covered by synthetic
fixtures. Compatibility with Reuters article pages has yet to be verified.

Live ingestion for BBC and Reuters remains pending approved access to article
text. See the [source access policy](docs/SOURCE_POLICY.md).

## Run the dashboard

![Media Quotes Intelligence dashboard showing quote activity and source coverage](docs/images/dashboard-overview.png)

Dashboard overview populated with synthetic BBC and Reuters fixture quotes.

From the repository root, start the React and TypeScript dashboard:

```powershell
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open the local URL printed by Vite. Overview, Quote database, and Run Logs
use stored PostgreSQL records. The dashboard supports quote search and filters.
Overview charts quote extraction over the latest 14 UTC dates.
The Reports tab previews and downloads
generated Markdown files. Restart Vite after pulling the dashboard changes
so it picks up the API proxy.

### Start the read-only dashboard API

After [migrating PostgreSQL](docs/DATA_MODEL.md#apply-the-initial-migration)
and setting `DATABASE_URL`, run:

```powershell
conda run --name media-quotes-py312 python -m pip install -e ".[api,database]"
conda run --name media-quotes-py312 python -m uvicorn media_quotes_intelligence.dashboard_api:create_app --factory --host 127.0.0.1
```

Open `http://127.0.0.1:8000/docs` to try the stored quote and verification
history endpoints. To populate the Quote database tab, run the offline
pipeline or save a fixture quote with the commands below.

See [`.env.example`](.env.example) for the configuration variables. The
commands read values from the shell environment.

Reports are read from `reports/` by default. To show a generated report
in the dashboard, create that directory and pass a dated path such as
`--output reports/2026-11-16-offline.md` to the offline pipeline. Set
`MQI_REPORT_DIR` before starting the API to use another directory. The
Run Logs tab shows the most recent 25 processing runs and their events.

## Run the offline quote verification demo

From the repository root, run this in the configured Python 3.12 Conda
environment. The demo reads a synthetic HTML fixture and checks the candidate
against each parsed paragraph. The default parser is BBC. Use `--source reuters`
for the Reuters fixture.

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence tests/fixtures/bbc_article.html "The fictional briefing ended at noon."
conda run --name media-quotes-py312 python -m media_quotes_intelligence --source reuters tests/fixtures/reuters_article.html "The fictional briefing ended at noon."
```

The command prints the headline, publication timestamp, and match result.
Exit code `0` means a match, `1` means no match, and `2` means an input or
parsing error.

### Detect and assess candidate quotes

Run discovery and deterministic article selection over mixed saved BBC and
Reuters listings:

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence offline-select --manifest tests/fixtures/offline_selection_manifest.json
```

The manifest maps discovered URLs to saved files and has no relevance labels.
The command prints selection reasons and extracts candidates from matching
articles. The filter looks for a Ukraine reference and a war-related term
in the same headline or paragraph. The supplied fixture selects two articles
and excludes two football stories. Selection is keyword-based and may miss
articles that refer to the topic indirectly.

Set `OPENAI_API_KEY` and pass `--openai-model MODEL_ID` to assess quotes from
selected articles. Add `--save-fixture` with `DATABASE_URL` configured to
save relevant quotes. The listing URL is retained as the article reference.
The audit record identifies the input as a local snapshot and records the
relevance reason and model. The included listings use fictional URLs.
Use synthetic material or content you have permission to send to the model.

To produce a draft report with proposed categories and section inferences,
add `--draft-report reports/2026-11-30-draft.md --report-date 2026-11-30`
to the same command. Create the output directory first. The command prints
the proposals, including any cited newer quote ID. Existing decisions take
precedence, and a proposed supersession leaves the quote visible until someone
records the decision. Use `quote-decision` for approved decisions and
`quote-report` for the final report.

To detect explicitly quoted passages automatically, run:

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence quote-scan tests/fixtures/bbc_article.html
```

The scanner prints each passage and its paragraph-relative offsets. You can
append `--openai-model MODEL_ID` with `OPENAI_API_KEY` configured to assess
relevance. The model receives the headline, candidate, and surrounding
paragraph, so use synthetic material or content you have permission to send.
Add `--save-fixture` to that assessment command with `DATABASE_URL` configured
to store candidates assessed as relevant, along with the reason and model.

### Save a fixture quote and inspect its history

Use the [database setup instructions](docs/DATA_MODEL.md#apply-the-initial-migration)
to install database support, set `DATABASE_URL`, and migrate a local PostgreSQL
database. Run this command twice to record two checks of the same quote:

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence --save-fixture tests/fixtures/bbc_article.html "The fictional briefing ended at noon."
```

Both runs return the same quote ID. Substitute that ID for `1` in the next
command to read its exact text, source label, and verification runs as JSON.

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence quote-history 1
```

Saved records are labelled as demo fixtures. Their article identifiers are
derived from the saved HTML, and verification uses the parsed paragraphs.

### Write a rolling Markdown report

Save the BBC fixture quote using the command above, then record its category
and status. Replace `1` with the quote ID that command returned.

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence quote-decision 1 --category "International Support" --status current --reason "Fixture review" --decided-by "demo reviewer"
conda run --name media-quotes-py312 python -m media_quotes_intelligence quote-report --date 2026-11-16 --output report.md
```

The report covers the previous 14 complete UTC dates and uses the latest
accepted verification and stored decision for each selected quote. Record a
new decision with `--status superseded` to exclude a quote while preserving
its history. To supply report-specific decisions, pass `--decisions` with a
JSON file such as `{"1": {"category": "International Support", "superseded": false}}`.
Use a new output path for each run.

### Run the multi-article demo offline

With PostgreSQL migrated and `DATABASE_URL` set, run:

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence offline-run --manifest tests/fixtures/offline_manifest.json --date 2026-11-16 --output offline-report.md
```

The manifest supplies labelled relevance and category decisions for BBC and
Reuters fixtures. The command checks those labels against the detected
passages, saves relevant quotes and decision history, and writes a report
from the stored records for that batch. The example includes one BBC quote
and leaves an uncertain Reuters candidate out. It makes no publisher or LLM
requests.

Once a manifest passes validation, each invocation records a batch run.
If report writing fails, the run is marked failed in Run Logs. Rerun the
same command to reuse stored quote IDs and record a new attempt. A completed
report is published as a complete file and existing report files are kept.

### Run the offline pipeline daily

Use this command from the repository root with a migrated PostgreSQL
database and `DATABASE_URL` set:

```powershell
conda run --no-capture-output --name media-quotes-py312 python -m media_quotes_intelligence offline-daily --manifest tests/fixtures/offline_manifest.json
```

The command uses today's UTC date and writes `reports/YYYY-MM-DD-offline.md`.
Use `--date 2026-11-16` to replay the fixture reporting window or
`--reports-dir` to change the destination. An existing report for that date
skips the run. A scheduler should run from the repository root, provide
`DATABASE_URL`, and avoid overlapping invocations. The command itself
uses local fixtures.

If PostgreSQL is down before the batch starts, each connection attempt has
a five-second timeout. The command exits with code `2` and writes no report.
Its error is available in the scheduler's output
log. There is no new database audit record until the database is reachable.
Once PostgreSQL is accepting connections, rerun the same command for the
same report date. The retry can create the report, and a later invocation
skips it once the file exists.

For optional AI section inferences, set `OPENAI_API_KEY` in your environment
and append `--openai-model MODEL_ID` to the report command. Replace `MODEL_ID`
with a Responses API model available to your account. The command sends each
section's category and eligible quote text to OpenAI. Use synthetic material
or excerpts you have permission to send. With the flag omitted, quoting and
Markdown generation run without an LLM request.

### Propose a report decision

With `DATABASE_URL` and `OPENAI_API_KEY` configured, use `quote-propose` to
draft a category and check for superseding evidence. Replace the sample IDs
with stored verified quote IDs and `MODEL_ID` with a model that supports
structured Responses API output:

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence quote-propose 1 --evidence 2 --openai-model MODEL_ID
```

Repeat `--evidence` to supply more quotes. The request sends the target and
supplied newer quotes with their IDs and publication timestamps. Use only
synthetic material or material you have permission to send. The command
prints a draft as JSON. Review it before recording a decision with
`quote-decision`.
