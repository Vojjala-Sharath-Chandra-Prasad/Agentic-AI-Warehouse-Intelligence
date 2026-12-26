from typing import Annotated

from fastapi import APIRouter, File, UploadFile
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.database.repositories import data as repo
from app.schemas.data import DatasetKey, ImportCommit, ManagedDataset
from app.services import data as service

router = APIRouter(
    prefix="/warehouse/data", tags=["Data Management"], route_class=AuthRoute
)


@router.get("/geographic/overview")
def geographic_overview(user: Admin, db: Database):
    return repo.geographic_overview(db, user.id)


@router.get("/{dataset}")
def list_dataset(dataset: ManagedDataset, user: Admin, db: Database):
    return repo.list_dataset(db, user.id, dataset)


@router.post("/{dataset}", status_code=201)
def create_record(dataset: ManagedDataset, payload: dict, user: Admin, db: Database):
    return service.create_record(db, user.id, dataset, payload)


@router.put("/{dataset}/{key}")
def update_record(
    dataset: ManagedDataset,
    key: PositiveInt,
    version: PositiveInt,
    payload: dict,
    user: Admin,
    db: Database,
):
    return service.update_record(db, user.id, dataset, key, version, payload)


@router.delete("/{dataset}/{key}", status_code=204)
def delete_record(dataset: ManagedDataset, key: PositiveInt, user: Admin, db: Database):
    service.delete_record(db, user.id, dataset, key)


@router.post("/{dataset}/preview")
async def preview_upload(
    dataset: DatasetKey,
    user: Admin,
    db: Database,
    file: Annotated[UploadFile, File(...)],
):
    return await service.preview_upload(db, user.id, dataset, file)


@router.post("/{dataset}/import", status_code=201)
def import_rows(dataset: DatasetKey, body: ImportCommit, user: Admin, db: Database):
    return service.import_rows(
        db, user.id, dataset, body.filename, body.size, body.rows
    )
