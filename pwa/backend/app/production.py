"""Serve the field application and its API over the same HTTPS origin."""

import os
from contextlib import closing

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .agents import create_agent
from .config import BACKEND_DIR
from .db import connect
from .main import create_app


def create_production_app():
    app = create_app()
    password = os.getenv("FIELD_AGENT_PASSWORD")
    if password:
        with closing(connect(app.state.settings.db_path)) as conn:
            if conn.execute("SELECT 1 FROM agents LIMIT 1").fetchone() is None:
                create_agent(conn, "terrain", password, "Équipe terrain")
    dist = BACKEND_DIR.parent / "frontend" / "dist"

    @app.get("/signaler", include_in_schema=False)
    @app.get("/signalements", include_in_schema=False)
    @app.get("/signalements/{report_id}", include_in_schema=False)
    def app_shell():
        return FileResponse(dist / "index.html")

    app.mount("/", StaticFiles(directory=dist, html=True), name="pwa")
    return app
