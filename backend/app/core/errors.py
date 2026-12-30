class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


class UnauthorizedError(AppError):
    def __init__(
        self, code: str = "UNAUTHORIZED", message: str = "Authentication required."
    ) -> None:
        super().__init__(401, code, message)


class ForbiddenError(AppError):
    def __init__(
        self,
        code: str = "FORBIDDEN",
        message: str = "You do not have permission for this action.",
    ) -> None:
        super().__init__(403, code, message)


class NotFoundError(AppError):
    def __init__(
        self, code: str = "NOT_FOUND", message: str = "Resource not found."
    ) -> None:
        super().__init__(404, code, message)


class ConflictError(AppError):
    def __init__(
        self, code: str = "CONFLICT", message: str = "Resource conflict."
    ) -> None:
        super().__init__(409, code, message)


class ValidationAppError(AppError):
    def __init__(
        self, code: str = "VALIDATION_ERROR", message: str = "Invalid input."
    ) -> None:
        super().__init__(422, code, message)


class RateLimitError(AppError):
    def __init__(self) -> None:
        super().__init__(
            429, "RATE_LIMITED", "Too many requests. Please try again later."
        )
