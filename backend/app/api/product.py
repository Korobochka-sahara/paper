from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.storage.contracts import Storage
from app.storage.factory import get_storage
from app.schemas.product import ProductCreate, ProductResponse

from app.storage.errors import ProductConflictError

from app.security import get_current_user

router = APIRouter(
    prefix="/products",
    tags=["products"],
)


@router.get(
    "/search",
    response_model=list[ProductResponse],
)
def search(
    q: str = Query(
        min_length=1,
        max_length=255,
    ),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000),
    db: Storage = Depends(get_storage),
):
    return db.search_catalog_products(query=q,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=ProductResponse,
    status_code=201,
)
def create(
    product_data: ProductCreate,
    db: Storage = Depends(get_storage),
    current_user = Depends(get_current_user),
):
    try:
        return db.create_product(product_data)

    except ProductConflictError:
        raise HTTPException(
            status_code=409,
            detail="Product with this barcode already exists",
        )


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
)
def get(
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
):
    product = db.get_product(product_id)

    if product is None:
        raise HTTPException(
            status_code=404,
            detail="Product not found",
        )

    return product
