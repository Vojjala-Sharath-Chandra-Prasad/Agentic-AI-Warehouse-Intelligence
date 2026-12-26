from fastapi import APIRouter, Query
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.schemas.product import ProductInput, ProductUpdate
from app.services import product_service

router = APIRouter(prefix="/products", tags=["Products"], route_class=AuthRoute)


@router.get("")
def list_products(
    user: Admin,
    db: Database,
    q: str = "",
    category: str = "",
    status: str = "",
    sort: str = "id",
    asc: bool = False,
    page: int = Query(default=1, ge=1, le=500),
    size: int = Query(default=20, ge=1, le=100),
):
    return product_service.list_products(
        db,
        user.id,
        q=q,
        category=category,
        status=status,
        sort=sort,
        asc=asc,
        page=page,
        size=size,
    )


@router.post("", status_code=201)
def create_product(payload: ProductInput, user: Admin, db: Database):
    return product_service.create_product(db, user.id, payload)


@router.get("/{product_id}")
def get_product(product_id: PositiveInt, user: Admin, db: Database):
    return product_service.get_product(db, user.id, product_id)


@router.patch("/{product_id}")
def update_product(
    product_id: PositiveInt, payload: ProductUpdate, user: Admin, db: Database
):
    return product_service.update_product(db, user.id, product_id, payload)


@router.delete("/{product_id}")
def delete_product(product_id: PositiveInt, user: Admin, db: Database):
    return product_service.delete_product(db, user.id, product_id)
