from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.storage.contracts import Storage
from app.storage.factory import get_storage
from app.schemas.auth import UserResponse
from app.schemas.tracked_product import (
    LowStockItemResponse,
    TrackedProductCreate,
    TrackedProductResponse,
    TrackedProductUpdate,
)
from app.security import get_current_user

from app.storage.errors import (
    ProductNotFoundError,
    TrackedProductConflictError,
    TrackedProductNotFoundError,
    HouseholdPermissionError,
)


router = APIRouter(
    prefix="/households/{household_id}/tracked-products",
    tags=["tracked-products"],
)


@router.get(
    "",
    response_model=list[TrackedProductResponse],
)
def get_tracked_products(
    household_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.require_household_access(household_id,
            current_user.id,
        )

        return db.get_household_tracked_products(household_id,
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )


@router.post(
    "",
    response_model=TrackedProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_tracked_product_endpoint(
    data: TrackedProductCreate,
    household_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.create_tracked_product(household_id,
            current_user.id,
            data,
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    except ProductNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )

    except TrackedProductConflictError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )


@router.patch(
    "/{product_id}",
    response_model=TrackedProductResponse,
)
def update_tracked_product_endpoint(
    data: TrackedProductUpdate,
    household_id: int = Path(gt=0),
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.update_tracked_product(household_id,
            current_user.id,
            product_id,
            data,
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    except TrackedProductNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_tracked_product_endpoint(
    household_id: int = Path(gt=0),
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.delete_tracked_product(household_id,
            current_user.id,
            product_id,
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    except TrackedProductNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )


@router.get(
    "/low-stock",
    response_model=list[LowStockItemResponse],
)
def get_low_stock(
    household_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.require_household_access(household_id,
            current_user.id,
        )

        items = db.get_low_stock_products(household_id,
        )

        return [
            LowStockItemResponse(
                household_id=tracked_product.household_id,
                product_id=tracked_product.product_id,
                minimum_quantity=tracked_product.minimum_quantity,
                current_quantity=current_quantity,
            )
            for tracked_product, current_quantity in items
        ]

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )