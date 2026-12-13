"""Factory de la app FastAPI con servido de frontend estático."""

from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.api.routes import auth, participant, admin as admin_routes

STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="Amigo Secreto API", version="1.0.0")

    app.include_router(auth.router)
    app.include_router(participant.router)
    app.include_router(admin_routes.router)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def page_index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/gift", include_in_schema=False)
    def page_gift():
        return FileResponse(STATIC_DIR / "gift.html")

    @app.get("/admin", include_in_schema=False)
    def page_admin():
        return FileResponse(STATIC_DIR / "admin.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    return app


app = create_app()