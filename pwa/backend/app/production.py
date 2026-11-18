"""Serve the field application and its API over the same HTTPS origin."""

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import BACKEND_DIR
from .main import create_app


def create_production_app():
    app = create_app()
    dist = BACKEND_DIR.parent / "frontend" / "dist"

    @app.get("/signaler", include_in_schema=False)
    @app.get("/signalements", include_in_schema=False)
    @app.get("/signalements/{report_id}", include_in_schema=False)
    def app_shell():
        return FileResponse(dist / "index.html")

    app.mount("/", StaticFiles(directory=dist, html=True), name="pwa")
    return app
