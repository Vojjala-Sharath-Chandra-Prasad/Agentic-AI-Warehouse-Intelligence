from datetime import UTC, datetime, timedelta
from secrets import token_hex, token_urlsafe

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api.v1 import auth
from app.config import settings
from app.core.security import COOKIE, AttemptLimiter, passwords
from app.database.models import User, UserSession
from app.main import app
from tests.isolated_db import isolated_database

AUTH = "/api/v1/auth"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", token_urlsafe(48))
    monkeypatch.setattr(auth, "attempts", AttemptLimiter())
    with isolated_database(app) as connection, TestClient(app) as browser:
        browser.connection = connection
        yield browser


@pytest.fixture
def registration():
    username = "test-" + token_hex(6)
    password = f"Wi@{token_urlsafe(16)}9!"
    return {
        "account_type": "company",
        "organization_name": "Avenstra Retail",
        "business_type": "Retail",
        "address": "HITEC City, Hyderabad",
        "full_name": "  Kavya   Rao  ",
        "username": username.upper(),
        "email": f"{username}@gmail.com",
        "password": password,
        "confirm_password": password,
        "phone": "+919000000001",
    }


def credentials(data):
    return {"email": data["email"].upper(), "password": data["password"]}


def sign_in(client, data):
    assert client.post(f"{AUTH}/register", json=data).status_code == 201
    response = client.post(f"{AUTH}/login", json=credentials(data))
    assert response.status_code == 200
    return response


@pytest.fixture
def warehouse(registration):
    registration.pop("business_type")
    registration.pop("username")
    return dict(
        registration,
        account_type="warehouse",
        warehouse_capacity_m2="1200.50",
    )


def test_warehouse_registration(client, warehouse):
    short_ok = f"Ab1!{token_hex(4)}"
    warehouse = dict(warehouse, password=short_ok, confirm_password=short_ok)
    reg = client.post(f"{AUTH}/register", json=warehouse)
    assert reg.status_code == 201
    assert COOKIE in client.cookies
    assert reg.json()["user"]["role"] == "warehouse"
    assert reg.json()["user"]["email_verified"] is False
    profile = client.get(f"{AUTH}/me").json()["user"]
    assert profile["warehouse_capacity_m2"] == "1200.50"
    assert profile["organization_name"] == warehouse["organization_name"]
    assert client.post(f"{AUTH}/register", json=warehouse).status_code == 409


@pytest.mark.parametrize(
    "bad_email",
    [
        "warehouse@yahoo.com",
        "company@outlook.com",
        "supplier@hotmail.com",
        "user@gmail.co",
        "user@gmai.com",
        "user@gmail.com.fake.com",
        "user@company.com",
        "usergmail.com",
    ],
)
def test_gmail_only_validation(client, registration, bad_email):
    res = client.post(f"{AUTH}/register", json=dict(registration, email=bad_email))
    assert res.status_code == 422
    assert "@gmail.com" in res.json()["detail"]
    login_res = client.post(
        f"{AUTH}/login", json={"email": bad_email, "password": "Password1!"}
    )
    assert login_res.status_code == 422


@pytest.mark.parametrize("weak", ["alllowercase1!", "ALLUPPERCASE1!", "NoDigitsHere!", "NoSpecialChar1"])
def test_weak_password_rejected(client, registration, weak):
    res = client.post(
        f"{AUTH}/register", json=dict(registration, password=weak, confirm_password=weak)
    )
    assert res.status_code == 422


@pytest.mark.parametrize("capacity", [0, -1, "0.001", "NaN", True, "12345678901"])
def test_invalid_capacity(client, warehouse, capacity):
    result = client.post(
        f"{AUTH}/register", json=dict(warehouse, warehouse_capacity_m2=capacity)
    )
    assert result.status_code == 422


def test_wrong_role_does_not_issue_session(client, registration):
    assert client.post(f"{AUTH}/register", json=registration).status_code == 201
    client.cookies.clear()
    login = dict(credentials(registration), account_type="warehouse")
    assert client.post(f"{AUTH}/login", json=login).status_code == 403
    assert COOKIE not in client.cookies
    assert client.get(f"{AUTH}/me").status_code == 401


@pytest.mark.parametrize("categories", [[], [" "], ["Tea", "tea"], ["A" * 61], "Tea"])
def test_invalid_categories(client, registration, categories):
    registration.pop("business_type")
    registration.update(account_type="supplier", product_categories=categories)
    assert client.post(f"{AUTH}/register", json=registration).status_code == 422


def test_separate_sessions(client, registration):
    sign_in(client, registration)
    first = client.cookies[COOKIE]
    client.cookies.clear()
    assert (
        client.post(f"{AUTH}/login", json=credentials(registration)).status_code == 200
    )
    assert client.cookies[COOKIE] != first
    assert client.post(f"{AUTH}/logout").status_code == 204
    client.cookies.set(COOKIE, first)
    assert client.get(f"{AUTH}/me").status_code == 200


def test_bad_hash_does_not_leak_to_client(client, registration):
    user = sign_in(client, registration).json()["user"]
    client.connection.execute(
        update(User).where(User.id == user["id"]).values(password_hash="invalid-hash")
    )
    result = client.post(f"{AUTH}/login", json=credentials(registration))
    assert result.status_code == 503
    assert "invalid-hash" not in result.text
    assert registration["password"] not in result.text


@pytest.mark.parametrize("role", ["company", "supplier"])
def test_account_lifecycle(client, registration, role):
    if role == "supplier":
        registration["account_type"] = role
        registration.pop("business_type")
        registration["product_categories"] = ["Office supplies", "Electronics"]
    response = sign_in(client, registration)
    session = response.json()
    assert session["user"] == {
        "id": session["user"]["id"],
        "full_name": "Kavya Rao",
        "username": registration["username"].lower(),
        "email": registration["email"],
        "phone": registration["phone"],
        "role": role,
        "organization_name": registration["organization_name"],
        "address": registration["address"],
        "business_type": registration.get("business_type"),
        "product_categories": registration.get("product_categories"),
        "warehouse_capacity_m2": None,
        "city": None,
        "state": None,
        "postal_code": None,
        "country": "India",
        "latitude": None,
        "longitude": None,
        "google_place_id": None,
        "location_category": (
            "Company location" if role == "company" else "Supplier location"
        ),
        "data_source": "application",
        "is_demo": False,
        "email_verified": False,
        "is_active": True,
    }
    assert registration["password"] not in response.text
    stored = client.connection.scalar(
        select(User.password_hash).where(User.id == session["user"]["id"])
    )
    assert stored.startswith("$argon2id$")
    assert passwords.verify(registration["password"], stored)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "max-age=31536000" in cookie
    assert session["expires_at"] is None
    token = client.cookies[COOKIE]
    profile = client.get(f"{AUTH}/me")
    assert profile.headers["cache-control"] == "no-store"
    assert "max-age=31536000" in profile.headers["set-cookie"].lower()
    assert profile.json() == session
    assert client.post(f"{AUTH}/logout").status_code == 204
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, token)
    assert client.get(f"{AUTH}/me").status_code == 401


@pytest.mark.parametrize("duplicate", ["email", "username"])
def test_duplicate_identity(client, registration, duplicate):
    assert client.post(f"{AUTH}/register", json=registration).status_code == 201
    other = dict(
        registration,
        username="test-" + token_hex(6),
        email=token_hex(6) + "@gmail.com",
    )
    other[duplicate] = registration[duplicate].swapcase()
    result = client.post(f"{AUTH}/register", json=other)
    assert result.status_code == 409
    assert registration["password"] not in result.text
    assert (
        client.post(f"{AUTH}/login", json=credentials(registration)).status_code == 200
    )


@pytest.mark.parametrize(
    "invalid",
    [
        {"account_type": "warehouse"},
        {"account_type": "admin"},
        {"role": "warehouse"},
        {"is_active": True},
        {"business_type": " "},
        {"organization_name": " "},
        {"address": " "},
        {"product_categories": ["Textiles"]},
        {"email": "invalid"},
        {"username": " x "},
        {"full_name": "  "},
        {"phone": "abc"},
        {"password": "x" * 7, "confirm_password": "x" * 7},
        {"password": " " * 8, "confirm_password": " " * 8},
        {"confirm_password": "y" * 20},
    ],
)
def test_rejected_input_is_never_echoed(client, registration, invalid):
    payload = registration | invalid
    result = client.post(f"{AUTH}/register", json=payload)
    assert result.status_code == 422
    assert payload["password"] not in result.text
    assert payload["confirm_password"] not in result.text
    assert "input" not in result.text


def test_wrong_password_and_unknown_email(client, registration):
    unknown = client.post(f"{AUTH}/login", json=credentials(registration))
    assert client.post(f"{AUTH}/register", json=registration).status_code == 201
    client.cookies.clear()
    wrong = client.post(
        f"{AUTH}/login", json=dict(credentials(registration), password=token_hex(12))
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert COOKIE not in client.cookies
    assert client.get(f"{AUTH}/me").status_code == 401


def test_inactive_account(client, registration):
    user = sign_in(client, registration).json()["user"]
    client.connection.execute(
        update(User).where(User.id == user["id"]).values(is_active=False)
    )
    assert client.get(f"{AUTH}/me").status_code == 401
    assert (
        client.post(f"{AUTH}/login", json=credentials(registration)).status_code == 401
    )


def test_demo_login_and_existing_session_require_local_development(
    client, registration, monkeypatch
):
    monkeypatch.setattr(type(settings), "local_development", False)
    user = sign_in(client, registration).json()["user"]
    client.connection.execute(
        update(User).where(User.id == user["id"]).values(is_demo=True)
    )

    assert client.get(f"{AUTH}/me").status_code == 401
    client.cookies.clear()
    denied = client.post(f"{AUTH}/login", json=credentials(registration))
    assert denied.status_code == 401
    assert COOKIE not in client.cookies

    monkeypatch.setattr(type(settings), "local_development", True)
    assert client.post(f"{AUTH}/login", json=credentials(registration)).status_code == 200
    assert client.get(f"{AUTH}/me").status_code == 200


def test_password_changed_during_verification_does_not_issue_session(
    client, registration, monkeypatch
):
    user = client.post(f"{AUTH}/register", json=registration).json()["user"]
    client.cookies.clear()
    verify = passwords.verify

    def verify_then_change_password(password, stored_hash):
        verified = verify(password, stored_hash)
        client.connection.execute(
            update(User)
            .where(User.id == user["id"])
            .values(password_hash=passwords.hash(token_hex(24)))
        )
        return verified

    monkeypatch.setattr(passwords, "verify", verify_then_change_password)
    result = client.post(f"{AUTH}/login", json=credentials(registration))
    assert result.status_code == 401
    assert COOKIE not in client.cookies


def test_session_remains_active_until_logout(client, registration):
    sign_in(client, registration)
    key = settings.JWT_SECRET_KEY
    claims = jwt.decode(client.cookies[COOKIE], key, algorithms=["HS256"])
    assert "exp" not in claims
    row = client.connection.execute(
        select(UserSession.expires_at).where(UserSession.id == claims["jti"])
    ).one()
    assert row.expires_at is None
    # Simulate a signed session issued well before the former time limit.
    claims["iat"] = datetime.now(UTC) - timedelta(days=7)
    token = jwt.encode(claims, key, algorithm="HS256")
    client.cookies.clear()
    client.cookies.set(COOKIE, token, domain="testserver.local", path="/api/v1")
    assert client.get(f"{AUTH}/me").status_code == 200
    assert client.post(f"{AUTH}/logout").status_code == 204
    client.cookies.set(COOKIE, token)
    assert client.get(f"{AUTH}/me").status_code == 401


@pytest.mark.parametrize(
    "case", ["expired", "bad-signature", "missing-jti", "malformed", "revoked"]
)
def test_bad_token(client, registration, case):
    sign_in(client, registration)
    key = settings.JWT_SECRET_KEY
    claims = jwt.decode(client.cookies[COOKIE], key, algorithms=["HS256"])
    if case == "expired":
        claims["exp"] = datetime.now(UTC) - timedelta(minutes=1)
    elif case == "bad-signature":
        key = token_urlsafe(48)
    elif case == "missing-jti":
        del claims["jti"]
    elif case == "revoked":
        client.connection.execute(
            update(UserSession)
            .where(UserSession.id == claims["jti"])
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    token = (
        "invalid" if case == "malformed" else jwt.encode(claims, key, algorithm="HS256")
    )
    client.cookies.clear()
    client.cookies.set(COOKIE, token)
    assert client.get(f"{AUTH}/me").status_code == 401


def test_origin_protection_and_health(client, registration):
    for path in ("register", "login", "logout"):
        result = client.post(
            f"{AUTH}/{path}",
            json=registration,
            headers={"Origin": "https://untrusted.example"},
        )
        assert result.status_code == 403
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database_status"] == "connected"


def test_throttle(client, registration):
    for _ in range(10):
        assert (
            client.post(f"{AUTH}/login", json=credentials(registration)).status_code
            == 401
        )
    denied = client.post(f"{AUTH}/login", json=credentials(registration))
    assert denied.status_code == 429
    assert "retry-after" in denied.headers


def test_no_signing_with_blank_secret(client, registration, monkeypatch):
    assert client.post(f"{AUTH}/register", json=registration).status_code == 201
    client.cookies.clear()
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "")
    result = client.post(f"{AUTH}/login", json=credentials(registration))
    assert result.status_code == 503
    assert COOKIE not in client.cookies
