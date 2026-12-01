import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Query
from sqlalchemy import Engine, create_engine

from media_quotes_intelligence.infrastructure.quote_store import (
    list_verified_quotes,
    list_processing_runs,
    read_dashboard_overview,
    read_quote_history,
)


REPORT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.md")


def create_app(engine: Engine | None = None, report_dir: FilePath | None = None) -> FastAPI:
    reports = (
        report_dir if report_dir is not None
        else FilePath(os.environ.get("MQI_REPORT_DIR", "reports"))
    ).resolve()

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

    @app.get("/api/overview")
    def overview() -> dict:
        engine = app.state.engine
        return {
            **read_dashboard_overview(engine, datetime.now(UTC).date()),
            "latest_quotes": [dict(row) for row in list_verified_quotes(engine, limit=4, offset=0)],
        }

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

    @app.get("/api/runs")
    def runs(limit: Annotated[int, Query(ge=1, le=100)] = 25) -> dict:
        return {"items": [dict(row) for row in list_processing_runs(app.state.engine, limit)]}

    @app.get("/api/reports")
    def report_list() -> dict:
        if not reports.is_dir():
            return {"items": []}
        names = sorted(
            (
                file.name for file in reports.iterdir()
                if REPORT_NAME.fullmatch(file.name) and not file.is_symlink() and file.is_file()
            ),
            reverse=True,
        )
        return {"items": names}

    @app.get("/api/reports/{name}")
    def report_content(name: str) -> dict:
        if not REPORT_NAME.fullmatch(name):
            raise HTTPException(status_code=404, detail="Report not found.")
        file = reports / name
        if file.is_symlink() or not file.is_file():
            raise HTTPException(status_code=404, detail="Report not found.")
        try:
            markdown = file.read_bytes().decode("utf-8-sig")
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="Report not found.") from error
        except (OSError, UnicodeError) as error:
            raise HTTPException(status_code=500, detail="Could not read report.") from error
        return {"name": name, "markdown": markdown}

    return app
