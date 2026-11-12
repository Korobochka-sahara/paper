from sqlite3 import SQLITE_CONSTRAINT_UNIQUE

from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.schemas.product import ProductCreate, ProductResponse
from app.storage.sqlite.models import SQLiteProduct
from app.storage.sqlite import inventory_service as sqlite_inventory_service
from app.storage.sqlite import tracked_product_service as sqlite_tracked_product_service
from app.storage.errors import ProductConflictError
from app.models.user import User
from app.schemas.auth import RegisterRequest, UserResponse
from app.storage.sqlite import auth_service as sqlite_auth_service
from app.storage.postgres import auth_service as postgres_auth_service
from app.storage.contracts import RefreshTokenState
from app.models.refresh_token import RefreshToken
from app.schemas.household import HouseholdCreate, HouseholdMemberAdd, HouseholdMemberResponse, HouseholdResponse
from app.storage.postgres import household_service as postgres_household_service
from app.storage.sqlite import household_service as sqlite_household_service
from app.enums.household import HouseholdRole
from app.schemas.inventory_item import InventoryItemCreate, InventoryItemResponse, InventoryItemUpdate
from app.schemas.tracked_product import TrackedProductCreate, TrackedProductResponse, TrackedProductUpdate
from app.storage.postgres import auxiliary_functions, inventory_service, tracked_product_service
from app.storage.sqlite import product_matching


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

class SQLiteStorage:
    def __init__(self, session: Session):
        self.session = session

    def get_product(self, product_id:int) -> ProductResponse | None:
        product = self.session.get(SQLiteProduct, product_id)
        return(ProductResponse.model_validate(product) if product is not None else None)

    def create_product(self, product_data: ProductCreate) -> ProductResponse:
        product = SQLiteProduct(**product_data.model_dump())
        self.session.add(product)

        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            if getattr(error.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_UNIQUE:
                raise ProductConflictError("Product with this barcode already exists") from error
            raise
        self.session.refresh(product)
        return ProductResponse.model_validate(product)

    def get_user(self, user_id: int) -> UserResponse | None:
        user = self.session.get(User, user_id)
        return UserResponse.model_validate(user) if user is not None else None

    def register_user(self, user_data: RegisterRequest):
        row = sqlite_auth_service.register_user(self.session, user_data)
        return UserResponse.model_validate(row)

    def authenticate_user(self, email: str, password: str):
        row = postgres_auth_service.authenticate_user(self.session, email, password)
        return UserResponse.model_validate(row) if row is not None else None

    def get_refresh_token(self, token_hash: str) -> RefreshTokenState | None:
        #защищает от двух одновременных запросов
        self.session.execute(text("BEGIN IMMEDIATE"))
        statement = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .execution_options(populate_existing=True)
        )
        row = self.session.scalar(statement)
        if row is None:
            return None
        return RefreshTokenState(
            expires_at=as_utc(row.expires_at),
            revoked_at=as_utc(row.revoked_at) if row.revoked_at is not None else None,
        )

    def commit(self) -> None:
        self.session.commit()

    def save_refresh_token(self, user_id: int, refresh_token: str):
        postgres_auth_service.save_refresh_token(self.session, user_id, refresh_token)
    
    def revoke_refresh_token(self, refresh_token: str):
        return postgres_auth_service.revoke_refresh_token(self.session, refresh_token)
    
    def cleanup_refresh_tokens(self):
        return postgres_auth_service.cleanup_refresh_tokens(self.session)
    
    def create_household(self, household_data: HouseholdCreate, user_id: int):
        row = postgres_household_service.create_household(self.session, household_data, user_id)
        return HouseholdResponse.model_validate(row)

    def get_user_households(self, user_id: int):
        return [HouseholdResponse.model_validate(row) for row in postgres_household_service.get_user_households(self.session, user_id)]

    def get_household_for_user(self, household_id: int, user_id: int):
        row = postgres_household_service.get_household_for_user(self.session, household_id, user_id)
        return HouseholdResponse.model_validate(row) if row is not None else None

    def get_household_members(self, household_id: int, user_id: int):
        return [HouseholdMemberResponse.model_validate(row) for row in postgres_household_service.get_household_members(self.session, household_id, user_id)]

    def add_household_member(self, household_id: int, current_user_id: int, member_data: HouseholdMemberAdd):
        row = sqlite_household_service.add_household_member(self.session, household_id, current_user_id, member_data)
        return HouseholdMemberResponse.model_validate(row)
    
    def update_household_member_role(self, household_id: int, current_user_id: int, target_user_id: int, new_role: HouseholdRole):
        row = postgres_household_service.update_household_member_role(self.session, household_id, current_user_id, target_user_id, new_role)
        return HouseholdMemberResponse.model_validate(row)

    def remove_household_member(self, household_id: int, current_user_id: int, target_user_id: int):
        return postgres_household_service.remove_household_member(self.session, household_id, current_user_id, target_user_id)

    def leave_household(self, household_id: int, user_id: int):
        return postgres_household_service.leave_household(self.session, household_id, user_id)

    def get_inventory_item(self, household_id: int, product_id: int):
        row = inventory_service.get_inventory_item(self.session, household_id, product_id)
        return InventoryItemResponse.model_validate(row) if row is not None else None

    def get_household_inventory(self, household_id: int):
        return [InventoryItemResponse.model_validate(row) for row in inventory_service.get_household_inventory(self.session, household_id)]

    def create_inventory_item(self, household_id: int, user_id: int, item_data: InventoryItemCreate):
        row = sqlite_inventory_service.create_inventory_item(self.session, household_id, user_id, item_data)
        return InventoryItemResponse.model_validate(row)

    def update_inventory_item(self, household_id: int, user_id: int, product_id: int, item_data: InventoryItemUpdate):
        row = sqlite_inventory_service.update_inventory_item(self.session, household_id, user_id, product_id, item_data)
        return InventoryItemResponse.model_validate(row)

    def delete_inventory_item(self, household_id: int, user_id: int, product_id: int):
        return inventory_service.delete_inventory_item(self.session, household_id, user_id, product_id)

    def change_inventory_quantity(self, household_id, user_id, product_id, delta):
        row = sqlite_inventory_service.change_inventory_quantity(self.session, household_id, user_id, product_id, delta)
        return InventoryItemResponse.model_validate(row)

    def get_household_tracked_products(self, household_id: int):
        return [TrackedProductResponse.model_validate(row) for row in tracked_product_service.get_household_tracked_products(self.session, household_id)]
    
    def create_tracked_product(self, household_id: int, user_id: int, data: TrackedProductCreate):
        row = sqlite_tracked_product_service.create_tracked_product(self.session, household_id, user_id, data)
        return TrackedProductResponse.model_validate(row)

    def update_tracked_product(self, household_id: int, user_id: int, product_id: int, data: TrackedProductUpdate):
        row = tracked_product_service.update_tracked_product(self.session, household_id, user_id, product_id, data)
        return TrackedProductResponse.model_validate(row)

    def delete_tracked_product(self, household_id: int, user_id: int, product_id: int):
        return tracked_product_service.delete_tracked_product(self.session, household_id, user_id, product_id)

    def get_low_stock_products(self, household_id: int):
        return [(TrackedProductResponse.model_validate(row), qty) for row, qty in sqlite_tracked_product_service.get_low_stock_products(self.session, household_id)]

    def find_product_candidates(self, receipt_item: dict, limit: int=3, min_score: float=45.0):
        return product_matching.find_product_candidates(self.session, receipt_item, limit, min_score)

    def search_catalog_products(self, query: str, limit: int=20, offset: int=0):
        return [ProductResponse.model_validate(row) for row in product_matching.search_catalog_products(self.session, query, limit, offset)]

    def require_household_access(self, household_id: int, user_id: int):
        auxiliary_functions.require_household_access(self.session, household_id, user_id)
