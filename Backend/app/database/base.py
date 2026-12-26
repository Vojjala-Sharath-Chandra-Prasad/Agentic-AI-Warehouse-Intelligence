"""Shared model metadata, independent of the runtime engine and secrets."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
