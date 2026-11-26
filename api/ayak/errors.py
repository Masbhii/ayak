from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Single error type for the API. The handler maps it to {error:{code,message,details}}."""

    def __init__(
        self,
        code: str,
        message: str,
        status: int = 422,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}
