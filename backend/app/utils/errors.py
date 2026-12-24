import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("mlh.errors")


class AppError(Exception):
    """Structured application error rendered using the API_SPEC.md error envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
            }
        },
    )


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def validation_error_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(p) for p in err.get("loc", [])),
            "issue": err.get("msg", "Invalid value"),
        }
        for err in exc.errors()
    ]
    return error_response(
        status_code=422,
        code="validation_error",
        message="One or more fields failed validation.",
        details=details,
    )


async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Never expose stack traces, SQL, secrets, or personal data in 500 responses."""
    logger.error("Unhandled server error: %s", type(exc).__name__)
    return error_response(
        status_code=500,
        code="internal_error",
        message="An unexpected server error occurred. Please try again later.",
    )
