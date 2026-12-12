from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .app_exceptions import AppException


def _body(text: str) -> dict:
    # "error" and "message" both, so the frontend can read either one.
    return {"error": text, "message": text}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def app_error(_request: Request, exc: AppException):
        return JSONResponse(_body(exc.message), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            _body(detail),
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        errors = exc.errors()
        first = errors[0] if errors else {}
        field = ".".join(
            str(p) for p in first.get("loc", ()) if p not in ("body", "query", "form", "path")
        )
        msg = first.get("msg", "Invalid value")
        text = f"{field}: {msg}" if field else msg
        return JSONResponse(_body(text), status_code=422)
