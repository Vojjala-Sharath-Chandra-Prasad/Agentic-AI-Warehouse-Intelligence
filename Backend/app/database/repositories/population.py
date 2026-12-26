from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.data import DataRecord
from app.database.models.population import PopulationRun
from app.database.repositories.data import serialize_collection


def layers(db: Session, owner: int) -> dict:
    records = {"population": [], "geographic": []}
    query = (
        select(DataRecord)
        .where(DataRecord.owner_id == owner, DataRecord.dataset.in_(records.keys()))
        .order_by(DataRecord.id)
    )
    for row in db.scalars(query):
        records[row.dataset].append(serialize_collection(row))
    return records


def recent(db: Session, owner: int):
    query = (
        select(
            PopulationRun.id,
            PopulationRun.created_at,
            PopulationRun.status,
            PopulationRun.radius_km,
            PopulationRun.region_count,
            PopulationRun.resolution,
        )
        .where(PopulationRun.owner_id == owner)
        .order_by(PopulationRun.id.desc())
        .limit(20)
    )
    return db.execute(query).all()


def latest(db: Session, owner: int, key: int) -> PopulationRun:
    return db.scalars(
        select(PopulationRun).where(
            PopulationRun.owner_id == owner, PopulationRun.id == key
        )
    ).one()
