from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.storage.contracts import Storage
from app.storage.factory import get_storage
from app.schemas.auth import UserResponse
from app.schemas.inventory_item import (
    InventoryItemCreate,
    InventoryItemResponse,
    InventoryItemUpdate,
    InventoryQuantityChange,
)
from app.security import get_current_user

from app.storage.errors import (
    HouseholdPermissionError,
    InventoryNotFoundError,
    InventoryConflictError,
    ProductNotFoundError,
)


router = APIRouter(
    prefix="/households/{household_id}/inventory",
    tags=["inventory"],
)


@router.get(
    "",
    response_model=list[InventoryItemResponse],
)
def get_inventory(
    household_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.require_household_access(household_id, current_user.id)
        return db.get_household_inventory(household_id)

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )


@router.get(
    "/{product_id}",
    response_model=InventoryItemResponse,
)
def get_inventory_item_endpoint(
    household_id: int = Path(gt=0),
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.require_household_access(household_id, current_user.id)

        item = db.get_inventory_item(household_id,
            product_id,
        )

        if item is None:
            raise InventoryNotFoundError("Inventory item not found")

        return item

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    except InventoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))

    except InventoryNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )


@router.post(
    "",
    response_model=InventoryItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inventory_item_endpoint(
    item_data: InventoryItemCreate,
    household_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.create_inventory_item(household_id,
            current_user.id,
            item_data,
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

    except InventoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.post("/{product_id}/adjust", response_model=InventoryItemResponse)
def adjust_inventory_item(
    data: InventoryQuantityChange,
    household_id: int = Path(gt=0),
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.change_inventory_quantity(household_id, current_user.id, product_id, data.delta)
    except HouseholdPermissionError as error:
        raise HTTPException(status_code=403, detail=str(error))
    except InventoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))

    except InventoryNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.patch(
    "/{product_id}",
    response_model=InventoryItemResponse,
)
def update_inventory_item_endpoint(
    item_data: InventoryItemUpdate,
    household_id: int = Path(gt=0),
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.update_inventory_item(household_id,
            current_user.id,
            product_id,
            item_data,
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    except InventoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))

    except InventoryNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_inventory_item_endpoint(
    household_id: int = Path(gt=0),
    product_id: int = Path(gt=0),
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.delete_inventory_item(household_id,
            current_user.id,
            product_id,
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )

    except InventoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))

    except InventoryNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
