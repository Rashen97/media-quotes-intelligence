Media Quotes Intelligence is a planned system for collecting and verifying
quotations about Russia’s war on Ukraine. The initial sources are Reuters
and BBC, with historical coverage starting on 1 October 2026. The system
will generate a daily Markdown report covering the previous 14 days.

## Verification principle

A quotation is accepted only when code verifies that its exact text appears
as a continuous passage in the acquired article. Each accepted quote must
be traceable to its source URL, publication date, retrieval time, and
processing run.

AI may assess relevance and draft clearly labelled report inferences.
The article supplies the verified wording, which the report preserves.

## Run the offline BBC demo

From the repository root, run this in the configured Python 3.12 Conda
environment. The demo reads a synthetic HTML fixture and checks the candidate
against each parsed paragraph.

```powershell
conda run --name media-quotes-py312 python -m media_quotes_intelligence tests/fixtures/bbc_article.html "The fictional briefing ended at noon."
```

The command prints the headline, publication timestamp, and match result.
Exit code `0` means a match, `1` means no match, and `2` means an input or
parsing error.

