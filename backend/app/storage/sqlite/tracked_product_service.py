from decimal import Decimal

from sqlalchemy import func, select

from sqlite3 import SQLITE_CONSTRAINT_PRIMARYKEY
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


from app.models.inventory_item import InventoryItem
from app.storage.sqlite.models import SQLiteProduct
from app.models.tracked_product import TrackedProduct
from app.schemas.tracked_product import (
    TrackedProductCreate,
)

from app.storage.postgres.auxiliary_functions import (
    ProductNotFoundError,
    TrackedProductConflictError,
    require_household_access,
)
from app.storage.postgres.tracked_product_service import get_tracked_product


def create_tracked_product(
    db: Session,
    household_id: int,
    user_id: int,
    data: TrackedProductCreate,
) -> TrackedProduct:

    require_household_access(
        db,
        household_id,
        user_id,
    )

    product = db.get(
        SQLiteProduct,
        data.product_id,
    )

    if product is None:
        raise ProductNotFoundError(
            "Product not found"
        )

    existing = get_tracked_product(
        db,
        household_id,
        data.product_id,
    )

    if existing is not None:
        raise TrackedProductConflictError(
            "Product is already being tracked"
        )

    tracked_product = TrackedProduct(
        household_id=household_id,
        product_id=data.product_id,
        minimum_quantity=data.minimum_quantity,
    )

    db.add(tracked_product)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_PRIMARYKEY:
            raise TrackedProductConflictError("Product is already being tracked") from error
        raise
    db.refresh(tracked_product)

    return tracked_product

def get_low_stock_products(
    db: Session,
    household_id: int,
) -> list[tuple[TrackedProduct, Decimal]]:

    current_quantity = func.round(
        func.coalesce(InventoryItem.quantity, 0),
        3,
    )

    stmt = (
        select(
            TrackedProduct,
            current_quantity.label("current_quantity"),
        )
        .outerjoin(
            InventoryItem,
            (
                (InventoryItem.household_id == TrackedProduct.household_id)
                & (
                    InventoryItem.product_id
                    == TrackedProduct.product_id
                )
            ),
        )
        .where(
            TrackedProduct.household_id == household_id,
            current_quantity < TrackedProduct.minimum_quantity,
        )
        .order_by(TrackedProduct.product_id)
    )

    return [
        (tracked_product, Decimal(str(quantity)).quantize(Decimal("0.001")))
        for tracked_product, quantity in db.execute(stmt).all()
    ]