"""Domain errors raised by services and mapped to HTTP responses.

Services never import FastAPI: they raise these errors (with a French,
user-facing message) and app/main.py turns them into JSON responses.
"""


class DomainError(Exception):
    """Base class: `status_code` + French message shown in the UI."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class ValidationError(DomainError):
    status_code = 422
