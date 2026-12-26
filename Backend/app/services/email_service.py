"""Deliver reset emails via the backend's Nodemailer helper."""

import json
import subprocess

from app.config import BASE_DIR, settings

TEMPLATE_PATH = BASE_DIR / "app" / "templates" / "password_reset_otp.html"
MAILER_PATH = BASE_DIR / "mailer" / "smtp.mjs"


class EmailDeliveryError(RuntimeError):
    """Raised when SMTP is misconfigured, unreachable, or rejects email submission."""


def render_otp_email_html(otp: str) -> str:
    html = TEMPLATE_PATH.read_text(encoding="utf-8")
    return html.replace("{{OTP}}", otp).replace(
        "{{EXPIRE_MINUTES}}", str(settings.OTP_EXPIRE_MINUTES)
    )


def render_otp_email_text(otp: str, expire_minutes: int = 5) -> str:
    return (
        "Warehouse Intelligence — Password Reset Verification\n\n"
        "Hello,\n\n"
        "We received a request to reset the password associated with your Warehouse Intelligence account.\n\n"
        f"Your verification code is: {otp}\n\n"
        f"This verification code expires in {expire_minutes} minutes.\n"
        "Do not share this code with anyone.\n"
        "If you did not request a password reset, you can safely ignore this email.\n\n"
        "Regards,\n"
        "Warehouse Intelligence Security Team\n"
    )


def validate_mail_config() -> None:
    missing = [
        name
        for name in ("SMTP_USERNAME", "SMTP_PASSWORD")
        if not (value := getattr(settings, name).strip()) or value.startswith("<YOUR_")
    ]
    if missing:
        if settings.APP_ENV == "development":
            raise EmailDeliveryError(
                f"Password reset email is not configured. Set {' and '.join(missing)} "
                "in Backend/.env and restart FastAPI. Gmail requires an App Password."
            )
        raise EmailDeliveryError(
            "Password reset email is not configured. Contact the administrator."
        )
    if not settings.SMTP_USE_TLS and settings.SMTP_PORT != 465:
        raise EmailDeliveryError(
            "Password reset email requires a secure SMTP connection."
        )


def _run_mailer(message: dict | None = None) -> None:
    """A missing message checks connectivity and authentication without sending mail."""
    validate_mail_config()
    host = settings.SMTP_HOST.strip()
    password = settings.SMTP_PASSWORD.strip()
    if host.lower() == "smtp.gmail.com":
        password = password.replace(" ", "")
    payload = {
        "host": host,
        "port": settings.SMTP_PORT,
        "timeout": settings.SMTP_TIMEOUT_SECONDS * 1000,
        "auth": {"user": settings.SMTP_USERNAME.strip(), "pass": password},
        "message": message,
    }
    # Keep credentials and message bodies out of command lines, logs and API errors.
    try:
        result = subprocess.run(
            ["node", str(MAILER_PATH)],
            check=False,
            input=json.dumps(payload).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=settings.SMTP_TIMEOUT_SECONDS + 2,
        )
    except OSError:
        raise EmailDeliveryError("Unable to start the Node.js email service.") from None
    except subprocess.TimeoutExpired:
        raise EmailDeliveryError(
            "Email delivery timed out. Please try again later."
        ) from None

    if result.stdout == b"AUTH":
        raise EmailDeliveryError(
            "SMTP authentication failed. Check the sender address and App Password."
        )
    if result.returncode or result.stdout != b"OK":
        raise EmailDeliveryError(
            "Unable to deliver verification email. Please try again later."
        )


def send_password_reset_otp(recipient_email: str, otp: str) -> None:
    _run_mailer(
        {
            "from": {
                "name": settings.SMTP_FROM_NAME.strip() or "Warehouse Intelligence",
                "address": settings.SMTP_FROM_EMAIL.strip()
                or settings.SMTP_USERNAME.strip(),
            },
            "to": {"address": recipient_email},
            "subject": "Warehouse Intelligence — Password Reset Verification Code",
            "text": render_otp_email_text(otp, settings.OTP_EXPIRE_MINUTES),
            "html": render_otp_email_html(otp),
        }
    )


if __name__ == "__main__":
    try:
        _run_mailer()
    except EmailDeliveryError as exc:
        raise SystemExit(str(exc)) from None
    print("Nodemailer verified the SMTP connection and login. No email was sent.")
