from fastapi import APIRouter, Depends, HTTPException

from app.storage.contracts import Storage
from app.storage.factory import get_storage
from app.schemas.household import HouseholdCreate, HouseholdMemberAdd, HouseholdMemberResponse, HouseholdResponse, HouseholdRoleUpdate

from app.storage.errors import (
    HouseholdConflictError,
    HouseholdNotFoundError,
    HouseholdPermissionError,
)
from app.security import get_current_user
from app.schemas.auth import UserResponse

router = APIRouter(prefix = "/households", tags= ["households"])

@router.post(
    "",
    response_model=HouseholdResponse,
    status_code=201,
)
def create_household_endpoint(
    household_data: HouseholdCreate,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.create_household(household_data,
            current_user.id,
        )

    except HouseholdConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )


@router.get(
    "",
    response_model=list[HouseholdResponse],
)
def get_my_households(
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user)
):
    return db.get_user_households(current_user.id
    )

@router.get(
    "/{household_id}",
    response_model=HouseholdResponse
)
def get_household_endpoint(
    household_id: int,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user)
):
    household = db.get_household_for_user(household_id,
        current_user.id
    )

    if household is None:
        raise HTTPException(
            status_code=404,
            detail="Household not found"
        )
    
    return household

@router.get(
    "/{household_id}/members",
    response_model=list[HouseholdMemberResponse],
)
def get_members(
    household_id: int,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.get_household_members(household_id,
            current_user.id,
        )
    except HouseholdNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

@router.post(
    "/{household_id}/members",
    response_model=HouseholdMemberResponse,
    status_code=201,
)
def add_member(
    household_id: int,
    member_data: HouseholdMemberAdd,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.add_household_member(household_id,
            current_user.id,
            member_data,
        )

    except HouseholdNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=403,
            detail=str(error),
        )

    except HouseholdConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )

@router.patch(
    "/{household_id}/members/{target_user_id}/role",
    response_model=HouseholdMemberResponse,
)
def update_member_role(
    household_id: int,
    target_user_id: int,
    role_data: HouseholdRoleUpdate,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        return db.update_household_member_role(household_id,
            current_user.id,
            target_user_id,
            role_data.role,
        )

    except HouseholdNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=403,
            detail=str(error),
        )

    except HouseholdConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )

@router.delete(
    "/{household_id}/members/{target_user_id}",
    status_code=204,
)
def remove_member(
    household_id: int,
    target_user_id: int,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.remove_household_member(household_id,
            current_user.id,
            target_user_id,
        )

    except HouseholdNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except HouseholdPermissionError as error:
        raise HTTPException(
            status_code=403,
            detail=str(error),
        )

    except HouseholdConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )

@router.post(
    "/{household_id}/leave",
    status_code=204,
)
def leave(
    household_id: int,
    db: Storage = Depends(get_storage),
    current_user: UserResponse = Depends(get_current_user),
):
    try:
        db.leave_household(household_id,
            current_user.id,
        )

    except HouseholdNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except HouseholdConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )