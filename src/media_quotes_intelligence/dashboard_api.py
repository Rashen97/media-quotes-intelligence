import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Query
from sqlalchemy import Engine, create_engine

from media_quotes_intelligence.infrastructure.quote_store import (
    list_verified_quotes,
    read_quote_history,
)


def create_app(engine: Engine | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if engine is None:
            url = os.environ.get("DATABASE_URL")
            if not url:
                raise RuntimeError("Set DATABASE_URL to a migrated PostgreSQL database.")
            app.state.engine = create_engine(url, hide_parameters=True)
        else:
            app.state.engine = engine
        try:
            yield
        finally:
            if engine is None:
                app.state.engine.dispose()

    app = FastAPI(title="Media Quotes Intelligence", lifespan=lifespan)

    @app.get("/api/quotes")
    def quotes(
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> dict:
        rows = list_verified_quotes(app.state.engine, limit=limit + 1, offset=offset)
        return {
            "items": [dict(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    @app.get("/api/quotes/{quote_id}/history")
    def quote_history(quote_id: Annotated[int, Path(gt=0, lt=2**63)]) -> dict:
        history = read_quote_history(app.state.engine, quote_id)
        if not history:
            raise HTTPException(status_code=404, detail="Verified quote not found.")
        return {
            "items": [
                dict(row, body_sha256=bytes(row["body_sha256"]).hex()) for row in history
            ],
        }

    return app
