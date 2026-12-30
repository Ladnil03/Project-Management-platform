import hmac

from fastapi import Request

from app.core.errors import ForbiddenError


def verify_csrf(request: Request) -> None:
    cookie_token = request.cookies.get("csrf_token")
    header_token = request.headers.get("X-CSRF-Token")
    if (
        not cookie_token
        or not header_token
        or not cookie_token.isascii()
        or not header_token.isascii()
        or not hmac.compare_digest(cookie_token, header_token)
    ):
        raise ForbiddenError("CSRF_FAILED", "CSRF validation failed.")
