"""Pydantic schemas for Gmail OTP forgot-password and password reset workflow."""

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

from app.schemas.auth import EmailIdentity, validate_strong_password


class ForgotPasswordRequest(EmailIdentity):
    pass


class ResendOTPRequest(EmailIdentity):
    pass


class VerifyOTPRequest(EmailIdentity):
    otp: Annotated[
        str, StringConstraints(strict=True, strip_whitespace=True, pattern=r"^[0-9]{6}$")
    ]


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reset_token: str = Field(min_length=20, max_length=256)
    new_password: SecretStr = Field(min_length=8, max_length=256)
    confirm_password: SecretStr = Field(min_length=8, max_length=256)

    @model_validator(mode="after")
    def validate_reset_passwords(self):
        pw = self.new_password.get_secret_value()
        validate_strong_password(pw)
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class GenericMessageResponse(BaseModel):
    message: str


class OTPActionResponse(BaseModel):
    message: str
    expires_in_seconds: int
    cooldown_seconds: int


class VerifyOTPResponse(BaseModel):
    message: str
    reset_token: str
    expires_in_seconds: int
