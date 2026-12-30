from uuid import uuid4

import pytest

from app.core.errors import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.tasks.service import _has_path


def test_argon2_password_roundtrip() -> None:
    hashed = hash_password("CorrectHorseBatteryStaple!")
    assert hashed != "CorrectHorseBatteryStaple!"
    assert verify_password(hashed, "CorrectHorseBatteryStaple!") is True
    assert verify_password(hashed, "WrongPassword") is False


def test_jwt_roundtrip_and_invalid() -> None:
    uid = uuid4()
    secret = "a-very-long-test-secret-for-jwt-signing"
    token = create_access_token(uid, secret, expires_minutes=15)
    assert decode_access_token(token, secret) == uid

    with pytest.raises(UnauthorizedError):
        decode_access_token(token, "wrong-secret-long-enough-for-testing-only")

    with pytest.raises(UnauthorizedError):
        decode_access_token("not.a.jwt", secret)


def test_token_hashing_deterministic() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != hash_token("abd")


def test_dependency_cycle_detection() -> None:
    t1, t2, t3, t4 = uuid4(), uuid4(), uuid4(), uuid4()
    edges = [(t1, t2), (t2, t3)]
    # Adding t3 -> t1 would create a cycle (there is already a path t1 -> t3)
    assert _has_path(edges, t1, t3) is True
    # Adding t3 -> t4 does not create a cycle
    assert _has_path(edges, t4, t3) is False
