"""Exception hierarchy for :mod:`pypowens`."""

from __future__ import annotations

from typing import Any


class PowensError(Exception):
    """Base class for every error raised by the wrapper."""


class PowensConfigError(PowensError):
    """Raised when the client is misconfigured (missing domain, credentials, ...)."""


class PowensAPIError(PowensError):
    """Raised when the Powens API returns a non-2xx response.

    Powens error bodies usually look like::

        {"code": "invalidToken", "message": "The token is invalid", ...}
    """

    def __init__(
        self,
        status_code: int,
        *,
        code: str | None = None,
        message: str | None = None,
        payload: Any = None,
        retry_after: float | None = None,
        request_id: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.payload = payload
        # Seconds to wait before retrying, from the ``Retry-After`` header.
        self.retry_after: float | None = retry_after
        # Powens joint un request_id à ses erreurs : c'est LA référence à donner
        # à leur support — le perdre rend un ticket ininstruisible.
        self.request_id: str | None = request_id
        detail = message or code or "unknown error"
        if request_id:
            detail = f"{detail} (request_id={request_id})"
        super().__init__(f"[HTTP {status_code}] {detail}")


class PowensAuthError(PowensAPIError):
    """Raised on authentication/authorization failures (HTTP 401/403)."""


class PowensRateLimitError(PowensAPIError):
    """Raised when Powens rate-limits the client (HTTP 429)."""


class PowensPaginationError(PowensError):
    """A paginated listing could not be read to the end.

    Raised instead of returning a partial list that callers would take for the
    whole one (repeated ``next`` href, page limit, malformed page). Nothing is
    remembered: calling again restarts from the first page.
    """
