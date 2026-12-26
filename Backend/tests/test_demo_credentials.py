"""Regression tests for the local-only seed and interactive approval boundary."""

import os
import re
import subprocess
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe

import pytest
from fastapi import HTTPException
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.core.security import passwords
from app.database.models import Role, User, UserSession
from app.database.models.inventory import PurchaseRequest, SupplierDelivery
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    WarehouseProposal,
)
from app.database.models.password_reset import (
    PasswordResetChallenge,
    PasswordResetToken,
)
from app.database.models.user import utc_now
from app.main import app
from app.schemas.auth import Login
from app.services import auth
from scripts import seed_three_role_demo as demo
from tests.isolated_db import isolated_database


def _strong():
    return token_urlsafe(30) + "aA1!"


@pytest.fixture
def sandbox():
    if not re.fullmatch(
        r"warehouse_(?:security_test|phase0)_[0-9a-f]+", settings.DB_NAME
    ):
        pytest.skip(
            "Requires an empty isolated warehouse_security_test_<hex> MySQL schema."
        )
    with (
        isolated_database(app) as connection,
        Session(bind=connection, join_transaction_mode="create_savepoint") as db,
    ):
        assert db.scalar(select(func.count()).select_from(User)) == 0
        db.rollback()
        yield db


def test_optional_setting_and_hidden_configuration(monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    sample = _strong()
    config = Settings(
        _env_file=None, DB_USER="fixture", DB_PASSWORD=sample, JWT_SECRET_KEY=sample
    )
    assert config.DEMO_PASSWORD is None
    assert sample not in repr(config) and sample not in config.model_dump_json()
    with pytest.raises(ValidationError) as err:
        Settings(
            _env_file=None, APP_ENV="production", JWT_SECRET_KEY="", DB_PASSWORD=sample
        )
    assert sample not in str(err.value)


def test_only_explicit_server_map_key_can_be_used_outside_development():
    legacy, server = _strong(), _strong()
    cfg = Settings(
        _env_file=None,
        APP_ENV="production",
        DB_USER="fixture",
        DB_PASSWORD=_strong(),
        JWT_SECRET_KEY=_strong(),
        GOOGLE_MAPS_SERVER_API_KEY="",
        GOOGLE_MAPS_PLATFORM_API=legacy,
        GOOGLE_MAPS_API_KEY=legacy,
    )
    assert not cfg.google_maps_key
    cfg.GOOGLE_MAPS_SERVER_API_KEY = server
    assert cfg.google_maps_key == server
    assert all(k not in cfg.model_dump_json() for k in (legacy, server))


@pytest.mark.parametrize("case", ["missing", "short", "no-number", "too-long"])
def test_seed_cli_rejects_unsafe_passwords(case, sandbox):
    values = {
        "missing": "",
        "short": token_hex(2),
        "no-number": "aA!" + "b" * 18,
        "too-long": _strong() * 7,
    }
    value = values[case]
    script = Path(demo.__file__).resolve()
    proc = subprocess.run(
        [sys.executable, "-B", str(script)],
        cwd=script.parents[2],
        env=dict(os.environ, DEMO_PASSWORD=value),
        check=False,
        capture_output=True,
        timeout=45,
    )
    assert proc.returncode != 0 and b"DEMO_PASSWORD" in proc.stderr
    assert not value or value.encode() not in proc.stdout + proc.stderr
    assert sandbox.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.parametrize(
    "key, value",
    [("APP_ENV", "production"), ("API_HOST", "0.0.0.0"), ("DB_HOST", "db.invalid")],
)
def test_demo_commands_are_local_only(key, value, sandbox, monkeypatch):
    monkeypatch.setattr(settings, key, value)
    for command in [demo._seed, demo._rotate]:
        with pytest.raises(demo.DemoError, match="local development"):
            command(sandbox)


def _interactive(monkeypatch, approval):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: approval)


def test_declined_rotation_has_no_side_effects(sandbox, monkeypatch):
    _interactive(monkeypatch, "")
    with pytest.raises(demo.DemoError, match="cancelled"):
        demo._rotate(sandbox)
    assert not sandbox.in_transaction()


def test_regular_account_prevents_shared_seeding(sandbox, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_PASSWORD", SecretStr(_strong()))
    email, name, role = next(iter(demo.ACCOUNT_EMAILS.values()))
    digest = passwords.hash(_strong())
    sandbox.add(
        User(
            email=email,
            username=name,
            full_name="Local fixture",
            role=role,
            is_demo=False,
            password_hash=digest,
        )
    )
    sandbox.commit()
    with pytest.raises(demo.DemoError, match="without real accounts"):
        demo._seed(sandbox)
    sandbox.rollback()
    with pytest.raises(demo.DemoError, match="Identity conflict"):
        demo._existing_demo(sandbox, next(iter(demo.ACCOUNT_EMAILS)))
    assert sandbox.scalar(select(User.password_hash)) == digest


def _relationships(db):
    keys = [
        (Facility.id, Facility.owner_id),
        (CompanyRequest.id, CompanyRequest.company_id, CompanyRequest.owner_id),
        (
            WarehouseProposal.id,
            WarehouseProposal.request_id,
            WarehouseProposal.facility_id,
        ),
        (Inventory.id, Inventory.facility_id, Inventory.quantity),
        (
            PurchaseRequest.id,
            PurchaseRequest.warehouse_id,
            PurchaseRequest.supplier_user_id,
        ),
        (
            SupplierDelivery.id,
            SupplierDelivery.purchase_request_id,
            SupplierDelivery.status,
        ),
    ]
    return [db.execute(select(*cols).order_by(cols[0])).all() for cols in keys]


def test_isolated_seed_and_approved_rotation(sandbox, monkeypatch, capsys):
    db = sandbox
    shared = _strong()
    monkeypatch.setattr(settings, "DEMO_PASSWORD", SecretStr(shared))
    assert demo._seed(db)["users_added"] == 6
    users = list(db.scalars(select(User).order_by(User.id)))
    assert Counter(u.role for u in users) == {role: 2 for role in Role}
    assert all(u.is_demo and u.data_source == "DEMO DATA" for u in users)
    assert len({u.password_hash for u in users}) == 6
    assert all(
        u.password_hash.startswith("$argon2id$")
        and passwords.verify(shared, u.password_hash)
        for u in users
    )
    identifiers = {u.email: u.id for u in users}
    before = _relationships(db)
    assert [len(rows) for rows in before] == [6, 6, 3, 6, 8, 4]
    assert demo._seed(db)["users_added"] == 0
    assert _relationships(db) == before
    # A regular account can coexist with the old demo data. Rotation must leave
    # both the regular password and its current session untouched.
    other_digest = passwords.hash(_strong())
    other = User(
        full_name="Local fixture",
        username=token_hex(10),
        email=token_hex(12) + "@example.invalid",
        role=Role.company,
        is_demo=False,
        password_hash=other_digest,
    )
    db.add(other)
    db.flush()
    other_session = token_hex(16)
    db.add(UserSession(user_id=other.id, id=other_session))
    for u in users:
        db.add(UserSession(user_id=u.id, id=token_hex(16)))
    challenge = PasswordResetChallenge(
        user_id=users[0].id,
        otp_digest=token_hex(32),
        expires_at=utc_now() + timedelta(minutes=5),
    )
    db.add(challenge)
    db.flush()
    db.add(
        PasswordResetToken(
            user_id=users[0].id,
            challenge_id=challenge.id,
            token_hash=token_hex(32),
            expires_at=utc_now() + timedelta(minutes=10),
        )
    )
    db.commit()
    replacements = {email: _strong() for email, _, _ in demo.ACCOUNT_EMAILS.values()}
    _interactive(monkeypatch, "ROTATE SIX DEMOS")
    answers = iter(item for v in replacements.values() for item in (v, v))
    monkeypatch.setattr(demo.getpass, "getpass", lambda _: next(answers))
    demo._rotate(db)
    assert _relationships(db) == before
    assert db.get(User, other.id).password_hash == other_digest
    assert db.get(UserSession, other_session).expires_at is None
    updated = list(db.scalars(select(User).where(User.is_demo.is_(True))))
    assert {u.email: u.id for u in updated} == identifiers
    assert all(
        passwords.verify(replacements[u.email], u.password_hash) for u in updated
    )
    assert all(not passwords.verify(shared, u.password_hash) for u in updated)
    deadlines = db.scalars(
        select(UserSession.expires_at).where(
            UserSession.user_id.in_(identifiers.values())
        )
    ).all()
    assert len(deadlines) == 6 and all(d and d <= utc_now() for d in deadlines)
    assert db.scalar(select(PasswordResetChallenge.invalidated_at)) is not None
    assert db.scalar(select(PasswordResetToken.used_at)) is not None
    out, err = capsys.readouterr()
    assert all(x not in out + err for x in [shared, *replacements.values()])


def test_demo_reseed_preserves_rotated_logins(sandbox, monkeypatch):
    """Exercise the real login and revocation code inside the test transaction only."""
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", _strong())
    original = _strong()
    monkeypatch.setattr(settings, "DEMO_PASSWORD", SecretStr(original))
    assert demo._seed(sandbox)["users_added"] == 6
    old_sessions = []
    for email, _, role in demo.ACCOUNT_EMAILS.values():
        token, _ = auth.login(
            sandbox, Login(email=email, account_type=role, password=SecretStr(original)), None
        )
        old_sessions.append(token)
    # The seed helper also reads summary data after commit.
    sandbox.rollback()
    replacements = {email: _strong() for email, _, _ in demo.ACCOUNT_EMAILS.values()}
    _interactive(monkeypatch, "ROTATE SIX DEMOS")
    answers = iter(v for individual in replacements.values() for v in (individual, individual))
    monkeypatch.setattr(demo.getpass, "getpass", lambda _: next(answers))
    # Exercise the point where a fractional expiry would round into the future.
    rotation_time = utc_now().replace(microsecond=999999)
    monkeypatch.setattr(demo, "utc_now", lambda: rotation_time)
    demo._rotate(sandbox)
    deadlines = sandbox.scalars(select(UserSession.expires_at)).all()
    assert deadlines == [rotation_time.replace(microsecond=0)] * 6
    for token in old_sessions:
        with pytest.raises(HTTPException) as exc:
            auth.current_session(sandbox, token)
        assert exc.value.status_code == 401
    assert demo._seed(sandbox)["users_added"] == 0
    digests = list(sandbox.scalars(select(User.password_hash)))
    assert len(digests) == 6 and all(value.startswith("$argon2id$") for value in digests)
    assert len({value.split("$")[4] for value in digests}) == 6
    for email, _, role in demo.ACCOUNT_EMAILS.values():
        with pytest.raises(HTTPException) as exc:
            auth.login(
                sandbox, Login(email=email, account_type=role, password=SecretStr(original)), None
            )
        assert exc.value.status_code == 401
        login = Login(email=email, account_type=role, password=SecretStr(replacements[email]))
        token, _ = auth.login(sandbox, login, None)
        assert auth.current_session(sandbox, token).user.role == role
