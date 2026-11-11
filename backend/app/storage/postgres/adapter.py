from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import UserResponse
from app.storage.contracts import RefreshTokenState
from app.schemas.auth import UserResponse
from app.schemas.household import HouseholdResponse, HouseholdMemberResponse
from app.schemas.inventory_item import InventoryItemResponse
from app.schemas.product import ProductResponse
from app.schemas.tracked_product import TrackedProductResponse
from app.enums.household import HouseholdRole
from app.schemas.auth import RegisterRequest
from app.schemas.household import HouseholdCreate, HouseholdMemberAdd
from app.schemas.inventory_item import InventoryItemCreate, InventoryItemUpdate
from app.schemas.product import ProductCreate
from app.schemas.tracked_product import TrackedProductCreate, TrackedProductUpdate
from app.storage.postgres import auth_service, household_service, inventory_service, tracked_product_service, product_service, product_matching, auxiliary_functions


class PostgresStorage:
    def __init__(self, session: Session):
        self.session = session

    '''Так бы мог выглядеть ручной код для юзера
    def get_user(self, user_id: int) -> UserResponse | None:
        statement = text('SELECT id, email, username FROM "user" WHERE id = :user_id')
        row = self.session.execute(statement, {"user_id": user_id}).mappings().one_or_none()
        return UserResponse.model_validate(dict(row)) if row is not None else None'''

    def get_user(self, user_id: int) -> UserResponse | None:
        user = self.session.get(User, user_id)
        return UserResponse.model_validate(user) if user is not None else None

    def get_refresh_token(self, token_hash: str) -> RefreshTokenState | None:
        statement = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        row = self.session.scalar(statement)
        return RefreshTokenState(row.expires_at, row.revoked_at) if row is not None else None

    def commit(self) -> None:
        self.session.commit()

    def register_user(self, user_data: RegisterRequest):
        row = auth_service.register_user(self.session, user_data)
        return UserResponse.model_validate(row)

    def authenticate_user(self, email: str, password: str):
        row = auth_service.authenticate_user(self.session, email, password)
        return UserResponse.model_validate(row) if row is not None else None

    def save_refresh_token(self, user_id: int, refresh_token: str):
        auth_service.save_refresh_token(self.session, user_id, refresh_token)

    def revoke_refresh_token(self, refresh_token: str):
        return auth_service.revoke_refresh_token(self.session, refresh_token)

    def cleanup_refresh_tokens(self):
        return auth_service.cleanup_refresh_tokens(self.session)

    def create_household(self, household_data: HouseholdCreate, user_id: int):
        row = household_service.create_household(self.session, household_data, user_id)
        return HouseholdResponse.model_validate(row)

    def get_user_households(self, user_id: int):
        return [HouseholdResponse.model_validate(row) for row in household_service.get_user_households(self.session, user_id)]

    def get_household_for_user(self, household_id: int, user_id: int):
        row = household_service.get_household_for_user(self.session, household_id, user_id)
        return HouseholdResponse.model_validate(row) if row is not None else None

    def get_household_members(self, household_id: int, user_id: int):
        return [HouseholdMemberResponse.model_validate(row) for row in household_service.get_household_members(self.session, household_id, user_id)]

    def add_household_member(self, household_id: int, current_user_id: int, member_data: HouseholdMemberAdd):
        row = household_service.add_household_member(self.session, household_id, current_user_id, member_data)
        return HouseholdMemberResponse.model_validate(row)

    def update_household_member_role(self, household_id: int, current_user_id: int, target_user_id: int, new_role: HouseholdRole):
        row = household_service.update_household_member_role(self.session, household_id, current_user_id, target_user_id, new_role)
        return HouseholdMemberResponse.model_validate(row)

    def remove_household_member(self, household_id: int, current_user_id: int, target_user_id: int):
        return household_service.remove_household_member(self.session, household_id, current_user_id, target_user_id)

    def leave_household(self, household_id: int, user_id: int):
        return household_service.leave_household(self.session, household_id, user_id)

    def get_inventory_item(self, household_id: int, product_id: int):
        row = inventory_service.get_inventory_item(self.session, household_id, product_id)
        return InventoryItemResponse.model_validate(row) if row is not None else None

    def get_household_inventory(self, household_id: int):
        return [InventoryItemResponse.model_validate(row) for row in inventory_service.get_household_inventory(self.session, household_id)]

    def create_inventory_item(self, household_id: int, user_id: int, item_data: InventoryItemCreate):
        row = inventory_service.create_inventory_item(self.session, household_id, user_id, item_data)
        return InventoryItemResponse.model_validate(row)

    def update_inventory_item(self, household_id: int, user_id: int, product_id: int, item_data: InventoryItemUpdate):
        row = inventory_service.update_inventory_item(self.session, household_id, user_id, product_id, item_data)
        return InventoryItemResponse.model_validate(row)

    def delete_inventory_item(self, household_id: int, user_id: int, product_id: int):
        return inventory_service.delete_inventory_item(self.session, household_id, user_id, product_id)

    def change_inventory_quantity(self, household_id, user_id, product_id, delta):
        row = inventory_service.change_inventory_quantity(self.session, household_id, user_id, product_id, delta)
        return InventoryItemResponse.model_validate(row)

    def get_household_tracked_products(self, household_id: int):
        return [TrackedProductResponse.model_validate(row) for row in tracked_product_service.get_household_tracked_products(self.session, household_id)]

    def create_tracked_product(self, household_id: int, user_id: int, data: TrackedProductCreate):
        row = tracked_product_service.create_tracked_product(self.session, household_id, user_id, data)
        return TrackedProductResponse.model_validate(row)

    def update_tracked_product(self, household_id: int, user_id: int, product_id: int, data: TrackedProductUpdate):
        row = tracked_product_service.update_tracked_product(self.session, household_id, user_id, product_id, data)
        return TrackedProductResponse.model_validate(row)

    def delete_tracked_product(self, household_id: int, user_id: int, product_id: int):
        return tracked_product_service.delete_tracked_product(self.session, household_id, user_id, product_id)

    def get_low_stock_products(self, household_id: int):
        return [(TrackedProductResponse.model_validate(row), qty) for row, qty in tracked_product_service.get_low_stock_products(self.session, household_id)]

    def create_product(self, product_data: ProductCreate):
        row = product_service.create_product(self.session, product_data)
        return ProductResponse.model_validate(row)

    def get_product(self, product_id: int):
        row = product_service.get_product(self.session, product_id)
        return ProductResponse.model_validate(row) if row is not None else None

    def find_product_candidates(self, receipt_item: dict, limit: int=3, min_score: float=45.0):
        return product_matching.find_product_candidates(self.session, receipt_item, limit, min_score)

    def search_catalog_products(self, query: str, limit: int=20, offset: int=0):
        return [ProductResponse.model_validate(row) for row in product_matching.search_catalog_products(self.session, query, limit, offset)]

    def require_household_access(self, household_id: int, user_id: int):
        auxiliary_functions.require_household_access(self.session, household_id, user_id)
