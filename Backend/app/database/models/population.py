from sqlalchemy import JSON, CheckConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.models.operations import Owned, Record


class PopulationRun(Record, Owned, Base):
    """Immutable, owner-scoped measurement snapshot and audited results."""

    __tablename__ = "population_runs"
    __table_args__ = (
        Index("ix_population_history", "owner_id", "id"),
        CheckConstraint("radius_km BETWEEN 1 AND 200", name="ck_population_radius"),
        CheckConstraint("resolution BETWEEN 0 AND 15", name="ck_population_h3"),
        CheckConstraint("region_count >= 0", name="ck_population_regions"),
    )
    method: Mapped[str] = mapped_column(String(48))
    radius_km: Mapped[int]
    resolution: Mapped[int]
    region_count: Mapped[int]
    status: Mapped[str] = mapped_column(String(24))
    inputs: Mapped[dict] = mapped_column(JSON)
    output: Mapped[dict] = mapped_column(JSON)
