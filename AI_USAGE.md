# AI usage

I used OpenAI Codex as a coding assistant while building Media Quotes Intelligence. I supplied the project brief, chose the project scope, and worked through one change at a time so I could review and explain the design.

| Area | How I used Codex | How the work was checked |
| --- | --- | --- |
| README and architecture | Codex suggested wording, a repository layout, and the rationale for keeping the API and pipeline in one Python package with separate entry points. I asked about the trade-offs of giving them separate top-level directories. | I edited the documents, committed the changes, and opened and merged the documentation PRs. |
| Python package setup | Codex wrote the initial `pyproject.toml` and package initializer and helped troubleshoot the missing Python 3.12 interpreter on Windows. | I ran the editable install in a Python 3.12 Conda environment and confirmed that the import resolved to the package under `src/`. |
| Verbatim quote verification | Codex implemented the exact-text check and wrote seven pytest cases. | Codex ran the tests on Python 3.12 and reviewed the committed diff. All seven cases passed. I committed the change and opened PR #4. |
| AI disclosure | Codex drafted this log from the development conversation. | The log identifies who performed the checks so I can review each claim before committing it. |

## Quote verification and AI

The planned pipeline may use an LLM to suggest candidate quotes, assess relevance, or draft report inferences. The implemented verifier checks that a nonblank candidate appears as one continuous, exact passage in the supplied article text. The tests cover exact matches, punctuation and spacing differences, split passages, and blank candidates. Source provenance, speaker attribution, and publication dates require their own checks as the pipeline is built.
