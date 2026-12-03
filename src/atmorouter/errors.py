"""Exceptions raised by the AtmoRouter client."""
from __future__ import annotations

from typing import Any, Optional


class AtmoRouterError(Exception):
    """Base class for all errors raised by this package."""


class APIConnectionError(AtmoRouterError):
    """The request never produced an HTTP response (network error, timeout)."""


class APIStatusError(AtmoRouterError):
    """The API answered with a non-2xx status."""

    def __init__(self, message: str, *, status_code: int, body: Any = None,
                 request_id: Optional[str] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.body = body
        self.request_id = request_id

    def __str__(self) -> str:
        return f"Error code: {self.status_code} - {self.message}"


class AuthenticationError(APIStatusError):
    """401 or 403."""


class RateLimitError(APIStatusError):
    """429."""


class BadRequestError(APIStatusError):
    """400, 404, 422 and other client errors."""


class InternalServerError(APIStatusError):
    """5xx."""


def make_status_error(status: int, body: Any, request_id: Optional[str]) -> APIStatusError:
    message = f"HTTP {status}"
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict) and err.get("message"):
            message = str(err["message"])
        elif isinstance(err, str):
            message = err
    elif isinstance(body, str) and body:
        message = body[:300]
    if status in (401, 403):
        cls = AuthenticationError
    elif status == 429:
        cls = RateLimitError
    elif status >= 500:
        cls = InternalServerError
    else:
        cls = BadRequestError
    return cls(message, status_code=status, body=body, request_id=request_id)
