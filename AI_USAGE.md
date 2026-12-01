# AI usage

OpenAI Codex assisted with architecture, code, tests, and documentation
during development. The project author supplied the assessment brief,
set the scope, and steered the work through small milestones. The author
reviewed progress and managed GitHub branches and pull requests.

| Area | AI assistance | Verification |
| --- | --- | --- |
| Architecture and setup | Codex drafted architecture notes, Python packaging, and local setup commands. | The author ran the initial editable install and reported the result. Codex later rehearsed setup from a clean checkout. |
| Publisher adapters and exact text | Codex implemented fixture parsing, detection, and verification tests. | The author supplied saved BBC pages for comparison. Codex checked the parser against those pages and ran the labelled coverage tests. Reuters compatibility is tested using synthetic HTML. |
| Storage and reporting | Codex implemented migrations, quote audit history, and the rolling Markdown report. | Codex applied the migrations and exercised storage, report generation, and outage recovery against disposable PostgreSQL databases. |
| Dashboard | Codex implemented the React UI, API integration, and setup notes. | Codex checked the build and API responses. The author confirmed that both fixture sources, the reports, and run logs appeared in the dashboard. |
| Handover | Codex drafted the quickstart, assessment notes, and this disclosure. | The handover identifies fixture-based results and remaining gaps. |

## Runtime AI boundary

The optional OpenAI integrations assess candidate relevance, propose report
decisions, and draft section inferences. A proposal requires review before
it becomes a stored decision. The model receives selected inputs only.
Deterministic code checks the original passage, saves the exact wording,
filters the report period, and renders quote metadata. Offline tests use
labelled decisions or simulated API responses.

The project author ran one real `gpt-6.2-astra` check against synthetic BBC-
and Reuters-style fixtures. Codex inspected the resulting draft, confirmed
that it preserved both stored passages, and checked its two-sentence
inference against the selected quotes. The inference described the
December deliveries as expected or planned and stated that delivery was
unconfirmed. The model proposed a shared category and no supersession.
The [saved example](docs/examples/synthetic-model-draft.md) documents this
single run.
