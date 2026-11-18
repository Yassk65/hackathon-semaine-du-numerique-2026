"""Erreurs de validation 422 lisibles : [{champ, message}]."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _field(loc: tuple) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "header", "path")]
    return ".".join(parts) or "payload"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for e in exc.errors():
            msg = str(e.get("msg", "invalide"))
            if msg.startswith("Value error, "):
                msg = msg[len("Value error, ") :]
            errors.append({"field": _field(tuple(e.get("loc", ()))), "message": msg})
        summary = "; ".join(f"{x['field']} : {x['message']}" for x in errors[:5])
        return JSONResponse(status_code=422, content={"detail": f"Données invalides – {summary}", "errors": errors})
