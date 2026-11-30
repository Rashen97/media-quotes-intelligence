import pytest

from media_quotes_intelligence.domain.verification import is_verbatim_quote


@pytest.mark.parametrize(
    ("candidate", "article_text", "expected"),
    [
        ("Support continues.", "She said, “Support continues.”", True),
        ("We’ll continue.", "She said, “We’ll continue.”", True),
        ("We'll continue.", "She said, “We’ll continue.”", False),
        ("Support continues.", "Support  continues.", False),
        ("Support continues.", "Support, she said, continues.", False),
        ("", "An article.", False),
        (" ", "An article.", False),
    ],
)
def test_is_verbatim_quote(candidate: str, article_text: str, expected: bool) -> None:
    assert is_verbatim_quote(candidate, article_text) is expected
