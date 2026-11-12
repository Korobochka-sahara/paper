from sqlite3 import SQLITE_CONSTRAINT_PRIMARYKEY

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.enums.household import HouseholdRole
from app.models.household_member import HouseholdMember
from app.models.user import User
from app.schemas.household import HouseholdMemberAdd

from app.storage.postgres.auxiliary_functions import (
    HouseholdNotFoundError,
    HouseholdConflictError,
    get_household_member,
    require_household_role,
)
from app.storage.postgres.household_service import MAX_HOUSEHOLD_MEMBERS

def add_household_member(
    db: Session,
    household_id: int,
    current_user_id: int,
    member_data: HouseholdMemberAdd,
) -> HouseholdMember:
    
    current_member = get_household_member(
        db,
        household_id,
        current_user_id,
    )
    
    if current_member is None:
        raise HouseholdNotFoundError(
            "Household not found"
        )

    require_household_role(
        current_member,
        HouseholdRole.OWNER,
        HouseholdRole.ADMIN,
    )

    members_count = db.scalar(
        select(func.count())
        .select_from(HouseholdMember)
        .where(
            HouseholdMember.household_id == household_id,
        )
    )

    if members_count >= MAX_HOUSEHOLD_MEMBERS:
        raise HouseholdConflictError(
            "Household can have a maximum of 20 members"
        )

    user = db.get(User, member_data.user_id)

    if user is None:
        raise HouseholdNotFoundError("User not found")

    existing_member = db.scalar(
        select(HouseholdMember).where(
            HouseholdMember.household_id == household_id,
            HouseholdMember.user_id == user.id,
        )
    )

    if existing_member is not None:
        raise HouseholdConflictError(
            "User is already a member of this household"
        )

    member = HouseholdMember(
        household_id=household_id,
        user_id=user.id,
        role=HouseholdRole.MEMBER,
    )

    db.add(member)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_PRIMARYKEY:
            raise HouseholdConflictError("User is already a member of this household") from error
        raise
    db.refresh(member)

    return member