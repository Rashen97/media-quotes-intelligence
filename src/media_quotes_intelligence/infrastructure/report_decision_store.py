from sqlalchemy import Engine, RowMapping, text


def record_report_decision(
    engine: Engine,
    quote_id: int,
    *,
    category: str,
    superseded: bool,
    reason: str,
    decided_by: str,
) -> int:
    """Append a report decision to an accepted quote's audit history."""
    values = {
        "quote_id": quote_id,
        "category": category.strip(),
        "superseded": superseded,
        "reason": reason.strip(),
        "decided_by": decided_by.strip(),
    }
    if not all(values[key] for key in ("category", "reason", "decided_by")):
        raise ValueError("Category, reason, and decision author must be nonblank.")
    with engine.begin() as connection:
        decision_id = connection.execute(text("""
            INSERT INTO quote_report_decisions (quote_id, category, superseded, reason, decided_by)
            SELECT :quote_id, :category, :superseded, :reason, :decided_by
            WHERE EXISTS (
                SELECT 1 FROM quote_verifications
                WHERE quote_id = :quote_id AND outcome = 'accepted'
            )
            RETURNING id
        """), values).scalar_one_or_none()
        if decision_id is None:
            raise ValueError(f"No verified quote found for ID {quote_id}.")
    return decision_id


def read_report_decision_history(engine: Engine, quote_id: int) -> list[RowMapping]:
    """Read decision history with the most recently recorded decision first."""
    with engine.connect() as connection:
        return list(connection.execute(text("""
            SELECT id, quote_id, category, superseded, reason, decided_by, decided_at
            FROM quote_report_decisions WHERE quote_id = :quote_id
            ORDER BY id DESC
        """), {"quote_id": quote_id}).mappings())
