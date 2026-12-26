import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.database.models import Role

GMAIL_ERROR = "Please enter a valid Gmail address ending with @gmail.com."
PASSWORD_POLICY_ERROR = (
    "Password must be at least 8 characters and include uppercase, lowercase, number, and special character."
)


def validate_gmail_address(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError(GMAIL_ERROR)
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(GMAIL_ERROR)
    try:
        address = validate_email(
            cleaned, check_deliverability=False, allow_smtputf8=False
        )
    except EmailNotValidError:
        raise ValueError(GMAIL_ERROR) from None
    if address.domain.lower() != "gmail.com":
        raise ValueError(GMAIL_ERROR)
    return address.normalized.lower()


def validate_strong_password(value: str) -> str:
    if (
        len(value) < 8
        or not value.strip()
        or not re.search(r"[A-Z]", value)
        or not re.search(r"[a-z]", value)
        or not re.search(r"[0-9]", value)
        or not re.search(r"[^A-Za-z0-9\s]", value)
    ):
        raise ValueError(PASSWORD_POLICY_ERROR)
    return value


class EmailIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return validate_gmail_address(value)


class Login(EmailIdentity):
    password: SecretStr = Field(min_length=1, max_length=256)
    account_type: Role | None = None


CoordLat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
CoordLon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class RegistrationFields(EmailIdentity):
    full_name: str = Field(min_length=2, max_length=120)
    username: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9._-]{2,39}$")
    phone: str = Field(pattern=r"^\+?[0-9]{7,15}$")
    organization_name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=5, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default="India", max_length=100)
    latitude: CoordLat | None = None
    longitude: CoordLon | None = None
    google_place_id: str | None = Field(default=None, max_length=255)
    password: SecretStr = Field(min_length=8, max_length=256)
    confirm_password: SecretStr = Field(min_length=8, max_length=256)

    @field_validator(
        "full_name",
        "username",
        "phone",
        "organization_name",
        "address",
        "city",
        "state",
        "postal_code",
        "country",
        "google_place_id",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value, info):
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            return None if info.field_name in {
                "username",
                "city",
                "state",
                "postal_code",
                "country",
                "google_place_id",
            } else value
        if info.field_name == "username":
            return value.lower()
        if info.field_name == "google_place_id":
            return value
        return " ".join(value.split())

    @model_validator(mode="after")
    def validate_passwords(self):
        pw = self.password.get_secret_value()
        validate_strong_password(pw)
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class WarehouseRegistration(RegistrationFields):
    account_type: Literal["warehouse"]
    warehouse_capacity_m2: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class CompanyRegistration(RegistrationFields):
    account_type: Literal["company"]
    business_type: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
    ]


Category = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class SupplierRegistration(RegistrationFields):
    account_type: Literal["supplier"]
    product_categories: list[Category] = Field(min_length=1, max_length=20)

    @field_validator("product_categories")
    @classmethod
    def distinct_categories(cls, values):
        if len({item.casefold() for item in values}) != len(values):
            raise ValueError("Provide distinct categories.")
        return values


Registration = Annotated[
    WarehouseRegistration | CompanyRegistration | SupplierRegistration,
    Field(discriminator="account_type"),
]


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    username: str
    email: str
    phone: str | None
    role: Role
    email_verified: bool = False
    is_active: bool
    organization_name: str | None
    address: str | None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    google_place_id: str | None = None
    location_category: str | None = None
    data_source: str | None = None
    is_demo: bool = False
    business_type: str | None
    warehouse_capacity_m2: Decimal | None
    product_categories: list[str] | None


class SessionProfile(BaseModel):
    user: Profile
    expires_at: datetime | None = None
