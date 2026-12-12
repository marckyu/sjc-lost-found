from typing import Optional


class AppException(Exception):
    """Base class for errors the API reports to the client as {"error": ..., "message": ...}."""

    status_code: int = 400
    default_message: str = "Request failed."

    def __init__(self, message: Optional[str] = None, headers: Optional[dict] = None):
        self.message = message or self.default_message
        self.headers = headers
        super().__init__(self.message)


class BadRequestError(AppException):
    status_code = 400
    default_message = "Bad request."


class UnauthorizedError(AppException):
    status_code = 401
    default_message = "Please sign in."


class ForbiddenError(AppException):
    status_code = 403
    default_message = "You are not allowed to do that."


class NotFoundError(AppException):
    status_code = 404
    default_message = "Not found."


class ConflictError(AppException):
    status_code = 409
    default_message = "This conflicts with the current state."


class TooManyRequestsError(AppException):
    status_code = 429
    default_message = "Too many requests. Please try again later."
