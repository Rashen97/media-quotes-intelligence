from media_quotes_intelligence.pipeline.quotes import QuoteCandidate, detect_quote_candidates


def test_detects_straight_and_curly_quotes_with_exact_offsets() -> None:
    paragraphs = (
        'She said, “We’ll  continue.” Then: "Next steps."',
        'He repeated: "Next steps."',
    )

    candidates = detect_quote_candidates(paragraphs)

    assert candidates == [
        QuoteCandidate("“We’ll  continue.”", 0, 10, 28),
        QuoteCandidate('"Next steps."', 0, 35, 48),
        QuoteCandidate('"Next steps."', 1, 13, 26),
    ]
    for candidate in candidates:
        paragraph = paragraphs[candidate.paragraph_index]
        assert paragraph[candidate.start_offset:candidate.end_offset] == candidate.text


def test_ignores_blank_quotes_contractions_and_cross_paragraph_quotes() -> None:
    paragraphs = (
        "We’ll continue. “This is unfinished",
        'and closes here.” Empty markers: "" and “ ”.',
        '"An unmatched straight opening',
        'with a closing mark."',
    )

    assert detect_quote_candidates(paragraphs) == []


def test_keeps_apostrophes_inside_curly_single_quoted_passages() -> None:
    paragraph = "We’ll follow up. She said, ‘Ukraine’s requests haven’t changed.’"

    candidates = detect_quote_candidates([paragraph])

    assert len(candidates) == 1
    assert candidates[0].text == "‘Ukraine’s requests haven’t changed.’"
