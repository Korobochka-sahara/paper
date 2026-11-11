from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums.household import HouseholdRole
from app.models.household_member import HouseholdMember


from app.storage.errors import (
    ProductConflictError,
    HouseholdNotFoundError,
    HouseholdMemberNotFoundError,
    HouseholdPermissionError,
    HouseholdConflictError,
    TrackedProductNotFoundError,
    TrackedProductConflictError,
    ProductNotFoundError,
    InventoryConflictError,
    InventoryNotFoundError,
 )

# Вспомогательные функции

def get_household_member(
    db: Session,
    household_id: int,
    user_id: int,
) -> HouseholdMember | None:
    stmt = select(HouseholdMember).where(
        HouseholdMember.household_id == household_id,
        HouseholdMember.user_id == user_id,
    )

    return db.scalar(stmt)


def require_household_access(
    db: Session,
    household_id: int,
    user_id: int,
) -> HouseholdMember:
    member = get_household_member(
        db,
        household_id,
        user_id,
    )

    if member is None:
        raise HouseholdPermissionError(
            "User is not a member of this household"
        )

    return member


def require_household_role(
    member: HouseholdMember | None,
    *allowed_roles: HouseholdRole,
) -> None:
    if member is None or member.role not in allowed_roles:
        raise HouseholdPermissionError(
            "You do not have permission to perform this action"
        )


def get_target_member(
    db: Session,
    household_id: int,
    target_user_id: int,
) -> HouseholdMember:
    member = get_household_member(
        db,
        household_id,
        target_user_id,
    )

    if member is None:
        raise HouseholdMemberNotFoundError(
            "Member not found"
        )

    return member
