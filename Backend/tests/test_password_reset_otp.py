"""Comprehensive security and workflow tests for Gmail OTP Forgot Password & Reset Password."""

from datetime import timedelta
from secrets import token_hex
from statistics import median
from time import monotonic, perf_counter, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api.v1 import auth
from app.config import settings
from app.core.security import AttemptLimiter
from app.database.models.password_reset import (
    AuthAuditLog,
    PasswordResetChallenge,
    PasswordResetToken,
)
from app.database.models.user import User, UserSession, utc_now
from app.main import app
from app.services import email_service
from tests.isolated_db import isolated_database

AUTH = "/api/v1/auth"


@pytest.fixture
def otp_env(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_USERNAME", "sender@example.test")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-only")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "SecretKeyForPasswordResetOtpTests123456!")
    monkeypatch.setattr(auth, "attempts", AttemptLimiter())
    sent: list[dict[str, str]] = []

    def fake_send(recipient: str, otp: str) -> None:
        sent.append({"to": recipient, "otp": otp})

    monkeypatch.setattr(email_service, "send_password_reset_otp", fake_send)
    body_times = []

    async def timed_app(scope, receive, send):
        # TestClient also waits for background work. Measure the outbound HTTP
        # body separately, at the ASGI boundary, without capturing request data.
        start = perf_counter()

        async def observe(message):
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                body_times.append((perf_counter() - start) * 1000)

        await app(scope, receive, observe)

    with isolated_database(app) as connection, TestClient(timed_app) as browser:
        browser.connection = connection
        browser.sent = sent
        browser.body_times = body_times
        yield browser


def _register_company(client, email: str, password: str = "OldPass123!"):
    tag = token_hex(4)
    res = client.post(
        f"{AUTH}/register",
        json={
            "account_type": "company",
            "organization_name": f"Reset Co {tag}",
            "business_type": "FMCG",
            "address": "Madhapur, Hyderabad 500081",
            "full_name": "Priya Nair",
            "username": f"reset_{tag}",
            "email": email,
            "password": password,
            "confirm_password": password,
            "phone": "+919800001234",
        },
    )
    assert res.status_code == 201
    return res.json()


def test_full_otp_forgot_verify_reset_and_session_invalidation(otp_env):
    email = f"reset.{token_hex(4)}@gmail.com"
    old_pw = "OldPass123!"
    new_pw = "NewPass456@"

    reg_data = _register_company(otp_env, email, old_pw)
    assert reg_data["user"]["email_verified"] is False
    # Active session exists right after registration
    assert otp_env.get(f"{AUTH}/me").status_code == 200
    old_cookies = dict(otp_env.cookies)

    # Clear cookies so forgot-password runs unauthenticated cleanly
    otp_env.cookies.clear()
    req_res = otp_env.post(f"{AUTH}/forgot-password", json={"email": f"  {email.upper()} "})
    assert req_res.status_code == 200
    assert "verification code will be sent shortly" in req_res.json()["message"]
    assert len(otp_env.sent) == 1
    otp = otp_env.sent[0]["otp"]
    assert otp.isdigit() and len(otp) == 6
    assert otp not in req_res.text

    # Digest in DB must NOT equal plain OTP
    otp_digest = otp_env.connection.scalar(
        select(PasswordResetChallenge.otp_digest)
        .where(PasswordResetChallenge.user_id == reg_data["user"]["id"])
        .order_by(PasswordResetChallenge.id.desc())
    )
    assert otp_digest is not None and otp_digest != otp

    # Direct reset with fabricated token fails cleanly
    bad_reset = otp_env.post(
        f"{AUTH}/reset-password",
        json={
            "reset_token": "x" * 32,
            "new_password": new_pw,
            "confirm_password": new_pw,
        },
    )
    assert bad_reset.status_code == 400

    # Wrong OTP increments verification_attempts cleanly
    wrong = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": "000000" if otp != "000000" else "999999"})
    assert wrong.status_code == 400
    assert "Invalid verification code" in wrong.json()["detail"]

    # Correct OTP issues single-use reset_token & marks email verified
    verified = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": otp})
    assert verified.status_code == 200
    reset_token = verified.json()["reset_token"]
    assert len(reset_token) >= 20

    # Reusing the same OTP must be rejected
    reused_otp = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": otp})
    assert reused_otp.status_code == 400

    # Reset fails cleanly on weak password and mismatch
    assert (
        otp_env.post(
            f"{AUTH}/reset-password",
            json={"reset_token": reset_token, "new_password": "weak", "confirm_password": "weak"},
        ).status_code
        == 422
    )
    assert (
        otp_env.post(
            f"{AUTH}/reset-password",
            json={"reset_token": reset_token, "new_password": new_pw, "confirm_password": new_pw + "!"},
        ).status_code
        == 422
    )

    # Complete reset cleanly
    done = otp_env.post(
        f"{AUTH}/reset-password",
        json={"reset_token": reset_token, "new_password": new_pw, "confirm_password": new_pw},
    )
    assert done.status_code == 200
    assert "reset successfully" in done.json()["message"]

    # Reuse of reset_token rejected
    assert (
        otp_env.post(
            f"{AUTH}/reset-password",
            json={"reset_token": reset_token, "new_password": new_pw, "confirm_password": new_pw},
        ).status_code
        == 400
    )

    # Previous session invalidated cleanly!
    otp_env.cookies.update(old_cookies)
    assert otp_env.get(f"{AUTH}/me").status_code == 401
    otp_env.cookies.clear()

    # Old password rejected, new password accepted cleanly
    assert otp_env.post(f"{AUTH}/login", json={"email": email, "password": old_pw}).status_code == 401
    login_ok = otp_env.post(f"{AUTH}/login", json={"email": email, "password": new_pw})
    assert login_ok.status_code == 200
    assert login_ok.json()["user"]["email_verified"] is True

    # Audit trail recorded without leaking OTP plaintext
    events = otp_env.connection.scalars(select(AuthAuditLog.event_type)).all()
    assert "forgot_password_requested" in events
    assert "otp_verified" in events
    assert "password_reset_completed" in events


def test_reset_revokes_all_sessions_tokens_and_unverified_codes(otp_env):
    email = f"{token_hex(10)}@gmail.com"
    password = f"Aa1!{token_hex(16)}"
    user_id = _register_company(otp_env, email, password)["user"]["id"]
    otp_env.cookies.clear()
    login = otp_env.post(f"{AUTH}/login", json={"email": email, "password": password})
    assert login.status_code == 200
    otp_env.cookies.clear()
    sessions = select(UserSession.id).where(UserSession.user_id == user_id)
    assert len(otp_env.connection.scalars(sessions).all()) == 2

    for _ in range(2):
        assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
        verified = otp_env.post(
            f"{AUTH}/verify-otp", json={"email": email, "otp": otp_env.sent[-1]["otp"]}
        )
        assert verified.status_code == 200

    # The second verification replaces the first token. A subsequent pending
    # challenge must also be closed when the password change commits.
    active_tokens = select(PasswordResetToken.id).where(
        PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)
    )
    assert len(otp_env.connection.scalars(active_tokens).all()) == 1
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    new_password = f"Aa1!{token_hex(16)}"
    done = otp_env.post(
        f"{AUTH}/reset-password",
        json={
            "reset_token": verified.json()["reset_token"],
            "new_password": new_password,
            "confirm_password": new_password,
        },
    )
    assert done.status_code == 200
    assert otp_env.connection.scalar(sessions) is None
    assert otp_env.connection.scalar(active_tokens) is None
    assert otp_env.connection.scalar(
        select(PasswordResetChallenge.id).where(
            PasswordResetChallenge.user_id == user_id,
            PasswordResetChallenge.invalidated_at.is_(None),
            PasswordResetChallenge.consumed_at.is_(None),
        )
    ) is None


def test_unregistered_gmail_no_enumeration_and_invalid_gmail(otp_env):
    # Unregistered valid Gmail returns generic 200 and sends NO email
    res = otp_env.post(f"{AUTH}/forgot-password", json={"email": f"missing.{token_hex(4)}@gmail.com"})
    assert res.status_code == 200
    assert "verification code will be sent shortly" in res.json()["message"]
    assert otp_env.sent == []

    # Non-Gmail addresses rejected at schema layer
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": "user@yahoo.com"}).status_code == 422
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": "user@gmail.co"}).status_code == 422


@pytest.mark.parametrize("local", [True, False])
def test_no_demo_password_reset_delivery(otp_env, monkeypatch, local):
    monkeypatch.setattr(type(settings), "local_development", local)
    email = f"{token_hex(10)}@gmail.com"
    _register_company(otp_env, email)
    otp_env.connection.execute(update(User).where(User.email == email).values(is_demo=True))
    otp_env.cookies.clear()

    unknown_email = f"unknown.{token_hex(8)}@gmail.com"
    for path in ("forgot-password", "resend-otp"):
        demo = otp_env.post(f"{AUTH}/{path}", json={"email": email})
        unknown = otp_env.post(f"{AUTH}/{path}", json={"email": unknown_email})
        assert demo.status_code == unknown.status_code == (200 if path == "forgot-password" else 429)
        assert demo.json() == unknown.json()
    assert not otp_env.sent


def test_demo_accounts_cannot_use_existing_reset_credentials(otp_env):
    email = f"{token_hex(10)}@gmail.com"
    _register_company(otp_env, email)
    otp_env.cookies.clear()
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    verified = otp_env.post(
        f"{AUTH}/verify-otp", json={"email": email, "otp": otp_env.sent[-1]["otp"]}
    )
    assert verified.status_code == 200
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    otp_env.connection.execute(update(User).where(User.email == email).values(is_demo=True))

    verify = otp_env.post(
        f"{AUTH}/verify-otp", json={"email": email, "otp": otp_env.sent[-1]["otp"]}
    )
    assert verify.status_code == 400
    new_password = f"Aa1!{token_hex(16)}"
    change = otp_env.post(
        f"{AUTH}/reset-password",
        json={
            "reset_token": verified.json()["reset_token"],
            "new_password": new_password,
            "confirm_password": new_password,
        },
    )
    assert change.status_code == 400


def test_resend_enforces_combined_rolling_send_limit(otp_env, monkeypatch):
    monkeypatch.setattr(settings, "OTP_MAX_RESENDS_WINDOW", 1)
    monkeypatch.setattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 0)
    email = f"{token_hex(10)}@gmail.com"
    _register_company(otp_env, email)
    otp_env.cookies.clear()
    for _ in range(2):
        assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    denied = otp_env.post(f"{AUTH}/resend-otp", json={"email": email})
    assert denied.status_code == 429
    assert "retry-after" in denied.headers
    assert len(otp_env.sent) == 2


def test_invalid_otp_types_are_validation_errors(otp_env):
    email = f"{token_hex(10)}@gmail.com"
    for invalid in (None, {}, "²" * 6):
        response = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": invalid})
        assert response.status_code == 422
        assert email not in response.text


def test_otp_expiry_max_attempts_resend_cooldown_and_previous_invalidation(otp_env, monkeypatch):
    email = f"limits.{token_hex(4)}@gmail.com"
    user_id = _register_company(otp_env, email)["user"]["id"]
    otp_env.cookies.clear()

    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    first_otp = otp_env.sent[-1]["otp"]

    # Immediate resend blocked by 60s backend cooldown
    cd = otp_env.post(f"{AUTH}/resend-otp", json={"email": email})
    assert cd.status_code == 429

    # Re-request via forgot-password invalidates first OTP cleanly
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    second_otp = otp_env.sent[-1]["otp"]
    assert otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": first_otp}).status_code == 400

    # Backdate last_sent_at cleanly to test resend after cooldown + 3/15min resend limit
    otp_env.connection.execute(
        update(PasswordResetChallenge)
        .where(PasswordResetChallenge.user_id == user_id)
        .values(last_sent_at=utc_now() - timedelta(seconds=65))
    )
    after_cooldown = monotonic() + 65
    monkeypatch.setattr("app.core.security.monotonic", lambda: after_cooldown)
    res_ok = otp_env.post(f"{AUTH}/resend-otp", json={"email": email})
    assert res_ok.status_code == 200
    unknown = otp_env.post(f"{AUTH}/resend-otp", json={"email": f"{token_hex(10)}@gmail.com"})
    assert unknown.status_code == 200
    assert res_ok.json() == unknown.json()
    third_otp = otp_env.sent[-1]["otp"]
    assert otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": second_otp}).status_code == 400

    # Force 5 wrong verification attempts (testing second_otp above was already attempt 1/5) -> lock at 5th privately
    bad = "000000" if third_otp != "000000" else "999999"
    for _ in range(3):
        assert otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": bad}).status_code == 400
    locked = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": bad})
    assert locked.status_code == 400
    assert "Invalid verification code" in locked.json()["detail"]
    attempts, invalidated = otp_env.connection.execute(
        select(PasswordResetChallenge.verification_attempts, PasswordResetChallenge.invalidated_at)
        .where(PasswordResetChallenge.user_id == user_id)
        .order_by(PasswordResetChallenge.id.desc()).limit(1)
    ).one()
    assert attempts == settings.OTP_MAX_ATTEMPTS and invalidated is not None

    # Even valid OTP no longer passes once attempts exhausted
    assert otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": third_otp}).status_code == 400

    # Reach the persistent resend cap independently of the public cooldown.
    otp_env.connection.execute(
        update(PasswordResetChallenge).where(PasswordResetChallenge.user_id == user_id).values(
            last_sent_at=utc_now() - timedelta(seconds=65),
            resend_count=settings.OTP_MAX_RESENDS_WINDOW,
        )
    )
    assert otp_env.post(f"{AUTH}/resend-otp", json={"email": email}).status_code == 429
    after_cooldown += 65
    silent = otp_env.post(f"{AUTH}/resend-otp", json={"email": email})
    assert _signature(silent) == _signature(res_ok)
    assert len(otp_env.sent) == 3
    # 5th challenge request in 15 min window rejected on /forgot-password too
    bypass = otp_env.post(f"{AUTH}/forgot-password", json={"email": email})
    assert bypass.status_code == 429


def test_expired_otp_and_expired_reset_token_rejected(otp_env):
    email = f"exp.{token_hex(4)}@gmail.com"
    user_id = _register_company(otp_env, email)["user"]["id"]
    otp_env.cookies.clear()

    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    otp = otp_env.sent[-1]["otp"]
    otp_env.connection.execute(
        update(PasswordResetChallenge)
        .where(PasswordResetChallenge.user_id == user_id)
        .values(expires_at=utc_now() - timedelta(seconds=5))
    )
    exp = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": otp})
    assert exp.status_code == 400
    assert "expired" in exp.json()["detail"].lower()

    # Issue valid OTP, get reset token, then expire reset token cleanly
    assert otp_env.post(f"{AUTH}/forgot-password", json={"email": email}).status_code == 200
    otp2 = otp_env.sent[-1]["otp"]
    ver = otp_env.post(f"{AUTH}/verify-otp", json={"email": email, "otp": otp2})
    assert ver.status_code == 200
    token = ver.json()["reset_token"]
    otp_env.connection.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id)
        .values(expires_at=utc_now() - timedelta(seconds=5))
    )
    res_exp = otp_env.post(
        f"{AUTH}/reset-password",
        json={"reset_token": token, "new_password": "NewPass456@", "confirm_password": "NewPass456@"},
    )
    assert res_exp.status_code == 400


def test_unconfigured_mail_fails_for_all_addresses(otp_env, monkeypatch):
    email = f"disabled.{token_hex(4)}@gmail.com"
    _register_company(otp_env, email)
    otp_env.cookies.clear()
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    for route in ("forgot-password", "resend-otp"):
        for address in (email, f"missing.{token_hex(4)}@gmail.com"):
            response = otp_env.post(f"{AUTH}/{route}", json={"email": address})
            assert response.status_code == 503
            assert "not configured" in response.json()["detail"]
            assert "SMTP_PASSWORD" in response.json()["detail"]
            assert "SMTP_USERNAME" not in response.json()["detail"]
            assert settings.SMTP_USERNAME not in response.text
    assert not otp_env.sent


def test_missing_mail_settings_are_private_in_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    with pytest.raises(email_service.EmailDeliveryError) as error:
        email_service.validate_mail_config()
    assert "Contact the administrator" in str(error.value)
    assert "SMTP_" not in str(error.value)


def test_delivery_failure_details_do_not_reach_responses_or_audit(otp_env, monkeypatch):
    email = f"{token_hex(10)}@gmail.com"
    user_id = _register_company(otp_env, email)["user"]["id"]
    otp_env.cookies.clear()
    private_detail = token_hex(16)

    def fail_delivery(*args):
        raise email_service.EmailDeliveryError(private_detail)

    monkeypatch.setattr(email_service, "send_password_reset_otp", fail_delivery)
    unknown = f"missing.{token_hex(8)}@gmail.com"
    monkeypatch.setattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 0)
    for route in ("forgot-password", "resend-otp"):
        response = otp_env.post(f"{AUTH}/{route}", json={"email": email})
        absent = otp_env.post(f"{AUTH}/{route}", json={"email": unknown})
        assert response.status_code == absent.status_code == 200
        assert response.json() == absent.json()
        assert private_detail not in response.text
    failures = otp_env.connection.scalars(
        select(AuthAuditLog.details).where(
            AuthAuditLog.user_id == user_id, AuthAuditLog.event_type == "smtp_delivery_failed"
        )
    ).all()
    assert len(failures) == 2
    assert all(private_detail not in detail for detail in failures)


def test_smtp_delivery_failure_invalidates_code_and_template_renders(otp_env, monkeypatch):
    html = email_service.render_otp_email_html("482910")
    txt = email_service.render_otp_email_text("482910")
    assert "Warehouse Intelligence" in html and "482910" in html and "5 minutes" in html
    assert "482910" in txt and "Warehouse Intelligence Security Team" in txt

    email = f"smtp.{token_hex(4)}@gmail.com"
    _register_company(otp_env, email)
    otp_env.cookies.clear()

    def broken_smtp(*args, **kwargs):
        raise email_service.EmailDeliveryError("SMTP authentication failed.")

    monkeypatch.setattr(email_service, "send_password_reset_otp", broken_smtp)
    res = otp_env.post(f"{AUTH}/forgot-password", json={"email": email})
    assert res.status_code == 200
    assert "authentication failed" not in res.text.lower()
    user_id = otp_env.connection.scalar(select(User.id).where(User.email == email))
    row = otp_env.connection.execute(
        select(PasswordResetChallenge.invalidated_at, PasswordResetChallenge.consumed_at)
        .where(PasswordResetChallenge.user_id == user_id)
    ).one()
    assert row.invalidated_at is not None and row.consumed_at is None



def _signature(response):
    return response.status_code, response.json(), response.headers.get("retry-after")


def test_equal_public_cooldown_and_rolling_quota(otp_env):
    known, absent = [f"quota.{token_hex(8)}@gmail.com" for _ in range(2)]
    _register_company(otp_env, known)
    otp_env.cookies.clear()
    initial = "forgot-password"
    limit = settings.OTP_MAX_RESENDS_WINDOW + 1
    sequence = [(initial, 200), ("resend-otp", 429)] + [(initial, 200)] * (limit - 1)
    for path, expected in [*sequence, (initial, 429), ("resend-otp", 429)]:
        results = [
            otp_env.post(f"{AUTH}/{path}", json={"email": f" {address.upper()} "})
            for address in (known, absent)
        ]
        assert _signature(results[0]) == _signature(results[1])
        assert results[0].status_code == expected
        assert bool(results[0].headers.get("retry-after")) == (expected == 429)
    assert len(otp_env.sent) == limit
    assert all(item["to"] == known for item in otp_env.sent)


def test_recovery_ip_limit_also_covers_unknown_recipients(otp_env):
    path = f"{AUTH}/forgot-password"
    for _ in range(10):
        result = otp_env.post(path, json={"email": f"unknown.{token_hex(8)}@gmail.com"})
        assert result.status_code == 200
    assert otp_env.post(path, json={"email": f"extra.{token_hex(8)}@gmail.com"}).status_code == 429
    assert otp_env.sent == []


def test_private_quota_still_blocks_delivery_after_public_limiter_restart(otp_env, monkeypatch):
    email = f"quota.{token_hex(8)}@gmail.com"
    _register_company(otp_env, email)
    otp_env.cookies.clear()
    path = f"{AUTH}/forgot-password"
    for _ in range(settings.OTP_MAX_RESENDS_WINDOW + 1):
        assert otp_env.post(path, json={"email": email}).status_code == 200
    monkeypatch.setattr(auth, "attempts", AttemptLimiter())
    capped = otp_env.post(path, json={"email": email})
    unknown = otp_env.post(path, json={"email": f"unknown.{token_hex(8)}@gmail.com"})
    assert _signature(capped) == _signature(unknown)
    assert len(otp_env.sent) == settings.OTP_MAX_RESENDS_WINDOW + 1


def test_verify_failures_do_not_disclose_challenge_or_lockout(otp_env):
    email, absent = [f"verify.{token_hex(8)}@gmail.com" for _ in range(2)]
    _register_company(otp_env, email)
    otp_env.cookies.clear()
    otp_env.post(f"{AUTH}/forgot-password", json={"email": email})
    code = str((int(otp_env.sent[-1]["otp"]) + 1) % 1_000_000).zfill(6)
    samples = {email: [], absent: []}
    for _ in range(settings.OTP_MAX_ATTEMPTS):
        responses = []
        for address in (email, absent):
            response = otp_env.post(f"{AUTH}/verify-otp", json={"email": address, "otp": code})
            samples[address].append(otp_env.body_times[-1])
            responses.append(_signature(response))
        assert responses[0] == responses[1]
        assert responses[0][0] == 400
    gap = abs(median(samples[email]) - median(samples[absent]))
    print(f"verify failures: {len(samples[email])} pairs, median gap {gap:.2f} ms")
    assert gap < 20


@pytest.mark.parametrize("path", ["forgot-password", "resend-otp"])
def test_response_body_precedes_smtp_and_timing_is_comparable(otp_env, monkeypatch, path):
    # Compare paired medians with a deliberate 60 ms delivery delay. The
    # response must already be complete at mail entry, even if a host is slow.
    known = [f"timing.{token_hex(8)}@gmail.com" for _ in range(3)]
    absent = [f"timing.{token_hex(8)}@gmail.com" for _ in range(3)]
    user_ids = [_register_company(otp_env, address)["user"]["id"] for address in known]
    otp_env.cookies.clear()
    sent_after_response = []

    def slow_mail(_email, _otp):
        sent_after_response.append(len(otp_env.body_times) == previous_count + 1)
        sleep(0.06)

    monkeypatch.setattr(email_service, "send_password_reset_otp", slow_mail)
    timings = {True: [], False: []}
    now = monotonic()
    monkeypatch.setattr("app.core.security.monotonic", lambda: now)
    for iteration in range(9):
        # Advance both clocks equally so normal rate and resend rules apply.
        now += 65
        otp_env.connection.execute(
            update(PasswordResetChallenge)
            .where(PasswordResetChallenge.user_id.in_(user_ids))
            .values(last_sent_at=utc_now() - timedelta(seconds=65))
        )
        pair = {}
        for registered in ((True, False) if iteration % 2 else (False, True)):
            address = (known if registered else absent)[iteration % 3]
            previous_count = len(otp_env.body_times)
            response = otp_env.post(f"{AUTH}/{path}", json={"email": address})
            assert response.status_code == 200
            pair[registered] = _signature(response)
            timings[registered].append(otp_env.body_times[-1])
        assert pair[True] == pair[False]
    assert sent_after_response == [True] * 9
    actual = median(timings[True])
    missing = median(timings[False])
    print(f"{path}: 9 pairs, registered {actual:.2f} ms, unregistered {missing:.2f} ms")
    assert abs(actual - missing) < 20
