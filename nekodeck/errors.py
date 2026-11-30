"""Neko Deck 的错误类型。每个错误都带 HTTP 语义，方便在 API 层直接映射。"""

from __future__ import annotations


class DeckError(Exception):
    """Deck 的业务错误。"""

    def __init__(self, message: str, code: str = "error", status: int = 500):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class BadRequest(DeckError):
    def __init__(self, message: str, code: str = "bad_request"):
        super().__init__(message, code, 400)


class Unauthorized(DeckError):
    def __init__(self, message: str, code: str = "unauthorized"):
        super().__init__(message, code, 401)


class NotFound(DeckError):
    def __init__(self, message: str, code: str = "not_found"):
        super().__init__(message, code, 404)


class Conflict(DeckError):
    def __init__(self, message: str, code: str = "conflict"):
        super().__init__(message, code, 409)


class UpstreamError(DeckError):
    def __init__(self, message: str, code: str = "upstream_error"):
        super().__init__(message, code, 502)
