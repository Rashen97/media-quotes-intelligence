def is_verbatim_quote(candidate: str, article_text: str) -> bool:
    """Check whether a nonblank candidate occurs exactly in the article text."""
    return bool(candidate.strip()) and candidate in article_text
