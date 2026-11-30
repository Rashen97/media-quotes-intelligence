from media_quotes_intelligence.pipeline.relevance import RelevanceDecision, assess_article_quotes


def test_assesses_material_generic_and_uncertain_quotes_in_context() -> None:
    paragraphs = (
        "The official said, “Ukraine’s promised aid will double next month.”",
        "The official added, “Thank you for coming.”",
        "An observer replied, “It changed yesterday.”",
    )
    expected = (
        RelevanceDecision("relevant", "Concrete change in expected support."),
        RelevanceDecision("irrelevant", "Generic greeting."),
        RelevanceDecision("uncertain", "Unknown subject."),
    )
    calls = []

    def assess(headline: str, paragraph: str, candidate: str) -> RelevanceDecision:
        assert headline == "Fictional briefing on Ukraine"
        assert candidate in paragraph
        calls.append(paragraph)
        return expected[len(calls) - 1]

    results = assess_article_quotes("Fictional briefing on Ukraine", paragraphs, assess)

    assert calls == list(paragraphs)
    assert tuple(decision for _, decision in results) == expected
    assert results[0][0].text == "“Ukraine’s promised aid will double next month.”"
