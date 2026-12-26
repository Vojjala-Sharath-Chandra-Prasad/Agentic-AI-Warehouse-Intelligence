"""Exercise the real Node helper with a loopback SMTP server and a temporary certificate."""

import ipaddress
import re
import socket
import ssl
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from secrets import token_hex
from time import monotonic

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api.v1 import auth
from app.config import settings
from app.core.security import AttemptLimiter
from app.database.models.password_reset import PasswordResetChallenge
from app.database.models.user import utc_now
from app.main import app
from app.services import email_service
from tests.isolated_db import isolated_database
from tests.test_password_reset_otp import AUTH, _register_company


def _local_tls(tmp_path, monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    certfile, keyfile = tmp_path / "cert.pem", tmp_path / "key.pem"
    certfile.write_bytes(cert.public_bytes(pem))
    keyfile.write_bytes(
        key.private_bytes(
            pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile, keyfile)
    monkeypatch.setenv("NODE_EXTRA_CA_CERTS", str(certfile))
    return context


def _receive(listener, context, scenario, recipient):
    connection, _ = listener.accept()
    with connection:
        connection.settimeout(5)
        connection.sendall(b"220 localhost ESMTP\r\n")
        with connection.makefile("rb") as stream:
            assert stream.readline().startswith(b"EHLO ")
            connection.sendall(b"250-localhost\r\n250 STARTTLS\r\n")
            assert stream.readline() == b"STARTTLS\r\n"
            connection.sendall(b"220 Ready\r\n")

        with (
            context.wrap_socket(connection, server_side=True) as tls,
            tls.makefile("rb") as stream,
        ):
            assert stream.readline().startswith(b"EHLO ")
            tls.sendall(b"250-localhost\r\n250 AUTH PLAIN\r\n")
            auth = stream.readline().split()
            assert auth[:2] == [b"AUTH", b"PLAIN"]
            assert b64decode(auth[2]) == b"\0sender@example.test\0test-only"
            if scenario == "reject":
                tls.sendall(b"535 Invalid credentials for sender@example.test\r\n")
                return None
            tls.sendall(b"235 OK\r\n")
            if scenario == "verify":
                assert stream.readline() == b"QUIT\r\n"
                tls.sendall(b"221 Bye\r\n")
                return None
            assert stream.readline().startswith(b"MAIL FROM:<sender@example.test>")
            tls.sendall(b"250 OK\r\n")
            assert stream.readline().startswith(f"RCPT TO:<{recipient}>".encode())
            tls.sendall(b"250 OK\r\n")
            assert stream.readline() == b"DATA\r\n"
            tls.sendall(b"354 Continue\r\n")
            lines = []
            while (line := stream.readline()) != b".\r\n":
                assert line
                lines.append(line)
            tls.sendall(b"250 Accepted\r\n")
            return message_from_bytes(b"".join(lines), policy=policy.default)


@pytest.fixture
def local_smtp(tmp_path, monkeypatch):
    context = _local_tls(tmp_path, monkeypatch)
    with (
        socket.create_server(("127.0.0.1", 0)) as listener,
        ThreadPoolExecutor(1) as pool,
    ):
        listener.settimeout(5)
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", listener.getsockname()[1])
        monkeypatch.setattr(settings, "SMTP_USERNAME", "sender@example.test")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-only")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "")
        monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
        monkeypatch.setattr(settings, "OTP_EXPIRE_MINUTES", 7)

        def capture(scenario="send", recipient="recipient@example.test"):
            return pool.submit(_receive, listener, context, scenario, recipient)

        yield capture


@pytest.mark.parametrize("scenario", ["send", "reject", "verify"])
def test_nodemailer_starttls(local_smtp, scenario):
    delivery = local_smtp(scenario)
    if scenario == "verify":
        email_service._run_mailer()
        assert delivery.result() is None
        return
    if scenario == "reject":
        with pytest.raises(
            email_service.EmailDeliveryError, match="authentication failed"
        ) as err:
            email_service.send_password_reset_otp("recipient@example.test", "012345")
        assert "sender@example.test" not in str(err.value)
        assert delivery.result() is None
        return
    email_service.send_password_reset_otp("recipient@example.test", "012345")
    message = delivery.result()
    assert message["To"] == "recipient@example.test"
    for subtype in ("plain", "html"):
        body = message.get_body((subtype,)).get_content()
        assert "012345" in body and "7 minutes" in body


def test_forgot_and_resend_through_nodemailer(local_smtp, monkeypatch):
    """Submit both API requests and verify the code received over SMTP."""
    monkeypatch.setattr(auth, "attempts", AttemptLimiter())
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", token_hex(32))
    email = f"reset.{token_hex(5)}@gmail.com"
    with isolated_database(app) as connection, TestClient(app) as client:
        user_id = _register_company(client, email)["user"]["id"]
        client.cookies.clear()
        for endpoint in ("forgot-password", "resend-otp"):
            if endpoint == "resend-otp":
                # Advance past the cooldown without relying on MySQL timestamp rounding.
                cooldown = timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS + 1)
                after_cooldown = monotonic() + cooldown.total_seconds()
                monkeypatch.setattr(
                    "app.core.security.monotonic", lambda tick=after_cooldown: tick
                )
                connection.execute(
                    update(PasswordResetChallenge)
                    .where(PasswordResetChallenge.user_id == user_id)
                    .values(last_sent_at=utc_now() - cooldown)
                )
            delivery = local_smtp(recipient=email)
            response = client.post(f"{AUTH}/{endpoint}", json={"email": email})
            assert response.status_code == 200
            message = delivery.result()
            assert message["To"] == email
            text = message.get_body(("plain",)).get_content()
            match = re.search(r"verification code is: (\d{6})", text)
            assert match
            code = match.group(1)
            assert code not in response.text
            assert code in message.get_body(("html",)).get_content()
        verified = client.post(f"{AUTH}/verify-otp", json={"email": email, "otp": code})
        assert verified.status_code == 200
        assert verified.json()["reset_token"]
