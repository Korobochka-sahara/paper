import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pwdlib import PasswordHash
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
from pymongo.client_session import ClientSession

from app.security import REFRESH_TOKEN_EXPIRE_DAYS
from app.storage.contracts import RefreshTokenState
from app.storage.errors import (
    HouseholdConflictError,
    HouseholdNotFoundError,
    HouseholdPermissionError,
    ProductConflictError,
    RefreshTokenConflictError,
    HouseholdMemberNotFoundError,
    InventoryConflictError,
    InventoryNotFoundError,
    ProductNotFoundError,
    TrackedProductConflictError,
    TrackedProductNotFoundError
)
from app.schemas.auth import RegisterRequest, UserResponse
from app.schemas.product import ProductCreate, ProductResponse
from app.schemas.household import (
    HouseholdCreate,
    HouseholdMemberAdd,
    HouseholdMemberResponse,
    HouseholdResponse,
)
from app.schemas.inventory_item import (
    InventoryItemCreate,
    InventoryItemResponse,
    InventoryItemUpdate,
)
from app.schemas.tracked_product import (   
    TrackedProductCreate,
    TrackedProductResponse,
    TrackedProductUpdate,
)
from app.storage import product_matching
from app.enums.household import HouseholdRole


password_hash = PasswordHash.recommended()
MAX_STOCK_MILLI = 9_999_999_999


class MongoStorage:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._token_to_save: dict | None = None
        self._token_hash_to_revoke: str | None = None

    def _next_id(self, counter_name: str) -> int:
        counter = self.db.counters.find_one_and_update(
            {"_id": counter_name},
            {"$inc": {"value": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int(counter["value"])

    @staticmethod
    def _user_response(document: dict) -> UserResponse:
        return UserResponse(
            id=document["_id"],
            email=document["email"],
            username=document["username"],
        )

    def register_user(self, user_data: RegisterRequest) -> UserResponse:
        document = {
            "_id": self._next_id("users"),
            "email": str(user_data.email),
            "username": user_data.username,
            "password_hash": password_hash.hash(user_data.password),
        }

        try:
            self.db.users.insert_one(document)
        except DuplicateKeyError as error:
            if (error.details or {}).get("keyPattern") == {"email": 1}:
                raise ValueError("Email already registered") from error
            raise

        return self._user_response(document)

    def get_user(self, user_id: int) -> UserResponse | None:
        document = self.db.users.find_one({"_id": user_id})
        if document is None:
            return None
        return self._user_response(document)

    def authenticate_user(self, email: str, password: str) -> UserResponse | None:
        document = self.db.users.find_one({"email": email})
        if document is None:
            return None
        if not password_hash.verify(password, document["password_hash"]):
            return None
        return self._user_response(document)
    
    def get_refresh_token(self, token_hash: str) -> RefreshTokenState | None:
        document = self.db.refresh_tokens.find_one({"_id": token_hash})
        if document is None:
            return None

        return RefreshTokenState(
            expires_at=document["expires_at"],
            revoked_at=document.get("revoked_at"),
        )

    def save_refresh_token(self, user_id: int, refresh_token: str) -> None:
        now = datetime.now(timezone.utc)
        self._token_to_save = {
            "_id": hashlib.sha256(refresh_token.encode()).hexdigest(),
            "user_id": user_id,
            "created_at": now,
            "expires_at": now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            "revoked_at": None,
        }

    def revoke_refresh_token(self, refresh_token: str) -> None:
        self._token_hash_to_revoke = hashlib.sha256(
            refresh_token.encode()
        ).hexdigest()

    def cleanup_refresh_tokens(self) -> int:
        now = datetime.now(timezone.utc)
        result = self.db.refresh_tokens.delete_many(
            {
                "$or": [
                    {"expires_at": {"$lt": now}},
                    {"revoked_at": {"$lt": now - timedelta(days=7)}},
                ]
            }
        )
        return result.deleted_count

    def commit(self) -> None:
        token_to_save = self._token_to_save
        token_hash_to_revoke = self._token_hash_to_revoke
        tokens = self.db.refresh_tokens

        if token_to_save is not None and token_hash_to_revoke is not None:
            with self.db.client.start_session() as session:
                session.with_transaction(
                    lambda transaction: self._rotate_refresh_token(
                        transaction,
                        token_hash_to_revoke,
                        token_to_save,
                    )
                )
        elif token_to_save is not None:
            tokens.insert_one(token_to_save)
        elif token_hash_to_revoke is not None:
            tokens.update_one(
                {"_id": token_hash_to_revoke, "revoked_at": None},
                {"$set": {"revoked_at": datetime.now(timezone.utc)}},
            )

        self._token_to_save = None
        self._token_hash_to_revoke = None

    def _rotate_refresh_token(
        self,
        session: ClientSession,
        old_token_hash: str,
        new_token: dict,
    ) -> None:
        now = datetime.now(timezone.utc)
        tokens = self.db.refresh_tokens

        result = tokens.update_one(
            {
                "_id": old_token_hash,
                "revoked_at": None,
                "expires_at": {"$gt": now},
            },
            {"$set": {"revoked_at": now}},
            session=session,
        )
        if result.matched_count == 0:
            raise RefreshTokenConflictError("Refresh token is no longer active")

        tokens.insert_one(new_token, session=session)

    @staticmethod
    def _product_response(document: dict) -> ProductResponse:
        return ProductResponse(
            id=document["_id"],
            barcode=document.get("barcode"),
            name=document["name"],
            brand=document.get("brand"),
            category=document["category"],
            unit=document["unit"],
            package_quantity=Decimal(document["package_quantity_milli"]).scaleb(-3),
            package_unit=document.get("package_unit"),
        )

    def create_product(self, product_data: ProductCreate) -> ProductResponse:
        document = product_data.model_dump(
            mode="json",
            exclude={"package_quantity"},
        )
        document["_id"] = self._next_id("products")
        document["package_quantity_milli"] = int(
            product_data.package_quantity * 1000
        )

        try:
            self.db.products.insert_one(document)
        except DuplicateKeyError as error:
            if (error.details or {}).get("keyPattern") == {"barcode": 1}:
                raise ProductConflictError(
                    "Product with this barcode already exists"
                ) from error
            raise

        return self._product_response(document)

    def get_product(self, product_id: int) -> ProductResponse | None:
        document = self.db.products.find_one({"_id": product_id})
        if document is None:
            return None
        return self._product_response(document)

    def _catalog(self) -> list[ProductResponse]:
        documents = self.db.products.find().sort("_id", 1)
        return [self._product_response(document) for document in documents]

    def search_catalog_products(
        self,
        query: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[ProductResponse]:
        if not product_matching.normalize_name(query):
            return []

        return product_matching.search_catalog_products(
            self._catalog(),
            query,
            limit=limit,
            offset=offset,
        )

    def find_product_candidates(
        self,
        receipt_item: dict,
        limit: int = 3,
        min_score: float = 45.0,
    ) -> list[dict]:
        return product_matching.find_product_candidates(
            self._catalog(),
            receipt_item,
            limit=limit,
            min_score=min_score,
        )

    @staticmethod
    def _household_response(document: dict) -> HouseholdResponse:
        return HouseholdResponse(
            id=document["_id"],
            name=document["name"],
        )

    def create_household(
        self,
        household_data: HouseholdCreate,
        user_id: int,
    ) -> HouseholdResponse:
        document = {
            "_id": self._next_id("households"),
            "name": household_data.name,
            "members": [
                {
                    "user_id": user_id,
                    "role": HouseholdRole.OWNER.value,
                    "joined_at": datetime.now(timezone.utc),
                }
            ],
        }

        with self.db.client.start_session() as session:
            session.with_transaction(
                lambda transaction: self._insert_household(
                    transaction,
                    document,
                    user_id,
                )
            )

        return self._household_response(document)

    def _insert_household(
        self,
        session: ClientSession,
        document: dict,
        user_id: int,
    ) -> None:
        owner = self.db.users.update_one(
            {"_id": user_id},
            {"$inc": {"household_revision": 1}},
            session=session,
        )
        if owner.matched_count == 0:
            raise HouseholdNotFoundError("User not found")

        owned_count = self.db.households.count_documents(
            {
                "members": {
                    "$elemMatch": {
                        "user_id": user_id,
                        "role": HouseholdRole.OWNER.value,
                    }
                }
            },
            session=session,
        )
        if owned_count >= 5:
            raise HouseholdConflictError(
                "You can create a maximum of 5 households"
            )

        self.db.households.insert_one(document, session=session)

    def get_user_households(self, user_id: int) -> list[HouseholdResponse]:
        documents = self.db.households.find(
            {"members.user_id": user_id},
            {"name": 1},
        ).sort("_id", 1)
        return [self._household_response(document) for document in documents]

    def get_household_for_user(
        self,
        household_id: int,
        user_id: int,
    ) -> HouseholdResponse | None:
        document = self.db.households.find_one(
            {"_id": household_id, "members.user_id": user_id},
            {"name": 1},
        )
        if document is None:
            return None
        return self._household_response(document)

    def require_household_access(self, household_id: int, user_id: int) -> None:
        document = self.db.households.find_one(
            {"_id": household_id, "members.user_id": user_id},
            {"_id": 1},
        )
        if document is None:
            raise HouseholdPermissionError(
                "User is not a member of this household"
            )

    def get_household_members(
        self,
        household_id: int,
        user_id: int,
    ) -> list[HouseholdMemberResponse]:
        document = self.db.households.find_one(
            {"_id": household_id, "members.user_id": user_id},
            {"members": 1},
        )
        if document is None:
            raise HouseholdNotFoundError("Household not found")

        members = sorted(
            document["members"],
            key=lambda member: (member["joined_at"], member["user_id"]),
        )
        user_ids = [member["user_id"] for member in members]
        users = {
            user["_id"]: user
            for user in self.db.users.find(
                {"_id": {"$in": user_ids}},
                {"email": 1, "username": 1},
            )
        }
        return [
            self._member_response(member, users[member["user_id"]])
            for member in members
        ]

    def _lock_household(
        self,
        session: ClientSession,
        household_id: int,
    ) -> dict | None:
        return self.db.households.find_one_and_update(
            {"_id": household_id},
            {"$inc": {"revision": 1}},
            return_document=ReturnDocument.AFTER,
            session=session,
        )

    @staticmethod
    def _find_member(household: dict | None, user_id: int) -> dict | None:
        if household is None:
            return None
        return next(
            (member for member in household["members"] if member["user_id"] == user_id),
            None,
        )

    @staticmethod
    def _require_member_manager(member: dict | None) -> None:
        if member is None or member["role"] not in (
            HouseholdRole.OWNER.value,
            HouseholdRole.ADMIN.value,
        ):
            raise HouseholdPermissionError(
                "You do not have permission to perform this action"
            )

    @staticmethod
    def _member_response(member: dict, user: dict) -> HouseholdMemberResponse:
        return HouseholdMemberResponse.model_validate(
            {
                "user_id": member["user_id"],
                "role": member["role"],
                "joined_at": member["joined_at"],
                "user": user,
            }
        )

    def add_household_member(
        self,
        household_id: int,
        current_user_id: int,
        member_data: HouseholdMemberAdd,
    ) -> HouseholdMemberResponse:
        def add(session: ClientSession) -> HouseholdMemberResponse:
            household = self._lock_household(session, household_id)
            current = self._find_member(household, current_user_id)
            if household is None or current is None:
                raise HouseholdNotFoundError("Household not found")

            self._require_member_manager(current)
            if len(household["members"]) >= 20:
                raise HouseholdConflictError(
                    "Household can have a maximum of 20 members"
                )

            user = self.db.users.find_one(
                {"_id": member_data.user_id},
                {"email": 1, "username": 1},
                session=session,
            )
            if user is None:
                raise HouseholdNotFoundError("User not found")

            if self._find_member(household, member_data.user_id) is not None:
                raise HouseholdConflictError(
                    "User is already a member of this household"
                )

            joined_at = datetime.now(timezone.utc)
            joined_at = joined_at.replace(
                microsecond=(joined_at.microsecond // 1000) * 1000,
            )
            member = {
                "user_id": member_data.user_id,
                "role": HouseholdRole.MEMBER.value,
                "joined_at": joined_at,
            }
            self.db.households.update_one(
                {"_id": household_id},
                {"$push": {"members": member}},
                session=session,
            )
            return self._member_response(member, user)

        with self.db.client.start_session() as session:
            return session.with_transaction(add)
   
    def _managed_target(
        self,
        session: ClientSession,
        household_id: int,
        current_user_id: int,
        target_user_id: int,
    ) -> tuple[dict, dict]:
        household = self._lock_household(session, household_id)
        current = self._find_member(household, current_user_id)
        if current is None:
            raise HouseholdPermissionError(
                "You do not have permission to perform this action"
            )
        self._require_member_manager(current)

        target = self._find_member(household, target_user_id)
        if target is None:
            raise HouseholdMemberNotFoundError("Member not found")

        return current, target

    def update_household_member_role(
        self,
        household_id: int,
        current_user_id: int,
        target_user_id: int,
        new_role: HouseholdRole,
    ) -> HouseholdMemberResponse:
        def update(session: ClientSession) -> HouseholdMemberResponse:
            current, target = self._managed_target(
                session, household_id, current_user_id, target_user_id
            )

            if new_role == HouseholdRole.OWNER:
                raise HouseholdConflictError("Owner role cannot be assigned this way")
            if target["role"] == HouseholdRole.OWNER.value:
                raise HouseholdPermissionError("Owner role cannot be changed this way")
            if (
                current["role"] == HouseholdRole.ADMIN.value
                and target["role"] != HouseholdRole.MEMBER.value
            ):
                raise HouseholdPermissionError("Admin can only change roles of members")

            self.db.households.update_one(
                {"_id": household_id, "members.user_id": target_user_id},
                {"$set": {"members.$.role": new_role.value}},
                session=session,
            )
            user = self.db.users.find_one(
                {"_id": target_user_id},
                {"email": 1, "username": 1},
                session=session,
            )
            if user is None:
                raise HouseholdNotFoundError("User not found")

            return self._member_response(
                {**target, "role": new_role.value},
                user,
            )

        with self.db.client.start_session() as session:
            return session.with_transaction(update)

    def remove_household_member(
        self,
        household_id: int,
        current_user_id: int,
        target_user_id: int,
    ) -> None:
        def remove(session: ClientSession) -> None:
            current, target = self._managed_target(
                session, household_id, current_user_id, target_user_id
            )

            if current_user_id == target_user_id:
                raise HouseholdConflictError(
                    "You cannot remove yourself from the household"
                )
            if target["role"] == HouseholdRole.OWNER.value:
                raise HouseholdPermissionError("Owner cannot be removed")
            if (
                current["role"] == HouseholdRole.ADMIN.value
                and target["role"] == HouseholdRole.ADMIN.value
            ):
                raise HouseholdPermissionError("Admin cannot remove another admin")

            self.db.households.update_one(
                {"_id": household_id},
                {"$pull": {"members": {"user_id": target_user_id}}},
                session=session,
            )

        with self.db.client.start_session() as session:
            session.with_transaction(remove)

    def leave_household(self, household_id: int, user_id: int) -> None:
        def leave(session: ClientSession) -> None:
            household = self._lock_household(session, household_id)
            current = self._find_member(household, user_id)
            if household is None or current is None:
                raise HouseholdNotFoundError("Household not found")

            remaining = [
                member for member in household["members"]
                if member["user_id"] != user_id
            ]

            if not remaining:
                linked = {"household_id": household_id}
                self.db.inventory_items.delete_many(linked, session=session)
                self.db.tracked_products.delete_many(linked, session=session)
                self.db.households.delete_one({"_id": household_id}, session=session)
                return

            if current["role"] == HouseholdRole.OWNER.value:
                self._promote_successor(session, remaining)

            self.db.households.update_one(
                {"_id": household_id},
                {"$set": {"members": remaining}},
                session=session,
            )

        with self.db.client.start_session() as session:
            session.with_transaction(leave)

    def _promote_successor(
        self,
        session: ClientSession,
        members: list[dict],
    ) -> None:
        user_ids = [member["user_id"] for member in members]
        usernames = {
            user["_id"]: user["username"]
            for user in self.db.users.find(
                {"_id": {"$in": user_ids}},
                {"username": 1},
                session=session,
            )
        }

        successor = min(
            members,
            key=lambda member: (
                member["role"] != HouseholdRole.ADMIN.value,
                usernames[member["user_id"]],
                member["user_id"],
            ),
        )
        successor["role"] = HouseholdRole.OWNER.value

    @staticmethod
    def _inventory_response(document: dict) -> InventoryItemResponse:
        return InventoryItemResponse(
            household_id=document["household_id"],
            product_id=document["product_id"],
            quantity=Decimal(document["quantity_milli"]).scaleb(-3),
        )

    def _require_household_write_access(
        self,
        session: ClientSession,
        household_id: int,
        user_id: int,
    ) -> None:
        household = self._lock_household(session, household_id)
        if self._find_member(household, user_id) is None:
            raise HouseholdPermissionError(
                "User is not a member of this household"
            )

    @staticmethod
    def _check_stock_maximum(quantity_milli: int) -> None:
        if quantity_milli > MAX_STOCK_MILLI:
            raise InventoryConflictError(
                "Quantity exceeds maximum 9999999.999"
            )

    def get_inventory_item(
        self,
        household_id: int,
        product_id: int,
    ) -> InventoryItemResponse | None:
        document = self.db.inventory_items.find_one(
            {"household_id": household_id, "product_id": product_id}
        )
        if document is None:
            return None
        return self._inventory_response(document)

    def get_household_inventory(
        self,
        household_id: int,
    ) -> list[InventoryItemResponse]:
        documents = self.db.inventory_items.find(
            {"household_id": household_id}
        ).sort("product_id", 1)
        return [self._inventory_response(document) for document in documents]

    def create_inventory_item(
        self,
        household_id: int,
        user_id: int,
        item_data: InventoryItemCreate,
    ) -> InventoryItemResponse:
        key = {
            "household_id": household_id,
            "product_id": item_data.product_id,
        }
        amount_milli = int(item_data.quantity * 1000)

        def top_up(session: ClientSession) -> InventoryItemResponse:
            self._require_household_write_access(session, household_id, user_id)

            product = self.db.products.find_one(
                {"_id": item_data.product_id},
                {"_id": 1},
                session=session,
            )
            if product is None:
                raise ProductNotFoundError("Product not found")

            items = self.db.inventory_items
            current = items.find_one(key, session=session)
            current_milli = current["quantity_milli"] if current is not None else 0
            new_milli = current_milli + amount_milli
            self._check_stock_maximum(new_milli)

            items.update_one(
                key,
                {"$set": {"quantity_milli": new_milli}},
                upsert=True,
                session=session,
            )
            return self._inventory_response({**key, "quantity_milli": new_milli})

        with self.db.client.start_session() as session:
            return session.with_transaction(top_up)

    def change_inventory_quantity(
        self,
        household_id: int,
        user_id: int,
        product_id: int,
        delta: Decimal,
    ) -> InventoryItemResponse:
        key = {"household_id": household_id, "product_id": product_id}
        delta_milli = int(delta * 1000)

        def adjust(session: ClientSession) -> InventoryItemResponse:
            self._require_household_write_access(session, household_id, user_id)

            items = self.db.inventory_items
            current = items.find_one(key, session=session)
            if current is None:
                raise InventoryNotFoundError("Inventory item not found")

            new_milli = max(0, current["quantity_milli"] + delta_milli)
            self._check_stock_maximum(new_milli)

            items.update_one(
                key,
                {"$set": {"quantity_milli": new_milli}},
                session=session,
            )
            return self._inventory_response({**key, "quantity_milli": new_milli})

        with self.db.client.start_session() as session:
            return session.with_transaction(adjust)

    def update_inventory_item(
        self,
        household_id: int,
        user_id: int,
        product_id: int,
        item_data: InventoryItemUpdate,
    ) -> InventoryItemResponse:
        key = {"household_id": household_id, "product_id": product_id}

        def update(session: ClientSession) -> InventoryItemResponse:
            self._require_household_write_access(session, household_id, user_id)

            items = self.db.inventory_items
            current = items.find_one(key, session=session)
            if current is None:
                raise InventoryNotFoundError("Inventory item not found")

            if item_data.quantity is None:
                return self._inventory_response(current)

            if item_data.expected_quantity is not None:
                expected_milli = int(item_data.expected_quantity * 1000)
                if current["quantity_milli"] != expected_milli:
                    raise InventoryConflictError(
                        "Stock changed; reload before setting quantity"
                    )

            new_milli = int(item_data.quantity * 1000)
            items.update_one(
                key,
                {"$set": {"quantity_milli": new_milli}},
                session=session,
            )
            return self._inventory_response({**key, "quantity_milli": new_milli})

        with self.db.client.start_session() as session:
            return session.with_transaction(update)

    def delete_inventory_item(
        self,
        household_id: int,
        user_id: int,
        product_id: int,
    ) -> None:
        key = {"household_id": household_id, "product_id": product_id}

        def delete(session: ClientSession) -> None:
            self._require_household_write_access(session, household_id, user_id)

            result = self.db.inventory_items.delete_one(key, session=session)
            if result.deleted_count == 0:
                raise InventoryNotFoundError("Inventory item not found")

        with self.db.client.start_session() as session:
            session.with_transaction(delete)

    @staticmethod
    def _tracked_product_response(document: dict) -> TrackedProductResponse:
        return TrackedProductResponse(
            household_id=document["household_id"],
            product_id=document["product_id"],
            minimum_quantity=Decimal(
                document["minimum_quantity_milli"]
            ).scaleb(-3),
        )

    def get_household_tracked_products(
        self,
        household_id: int,
    ) -> list[TrackedProductResponse]:
        documents = self.db.tracked_products.find(
            {"household_id": household_id}
        ).sort("product_id", 1)
        return [
            self._tracked_product_response(document)
            for document in documents
        ]

    def create_tracked_product(
        self,
        household_id: int,
        user_id: int,
        data: TrackedProductCreate,
    ) -> TrackedProductResponse:
        key = {"household_id": household_id, "product_id": data.product_id}

        def create(session: ClientSession) -> TrackedProductResponse:
            self._require_household_write_access(session, household_id, user_id)

            product = self.db.products.find_one(
                {"_id": data.product_id},
                {"_id": 1},
                session=session,
            )
            if product is None:
                raise ProductNotFoundError("Product not found")

            tracked = self.db.tracked_products
            if tracked.find_one(key, {"_id": 1}, session=session) is not None:
                raise TrackedProductConflictError(
                    "Product is already being tracked"
                )

            document = {
                **key,
                "minimum_quantity_milli": int(data.minimum_quantity * 1000),
            }
            tracked.insert_one(document, session=session)
            return self._tracked_product_response(document)

        with self.db.client.start_session() as session:
            return session.with_transaction(create)

    def update_tracked_product(
        self,
        household_id: int,
        user_id: int,
        product_id: int,
        data: TrackedProductUpdate,
    ) -> TrackedProductResponse:
        key = {"household_id": household_id, "product_id": product_id}
        minimum_milli = int(data.minimum_quantity * 1000)

        def update(session: ClientSession) -> TrackedProductResponse:
            self._require_household_write_access(session, household_id, user_id)

            document = self.db.tracked_products.find_one_and_update(
                key,
                {"$set": {"minimum_quantity_milli": minimum_milli}},
                return_document=ReturnDocument.AFTER,
                session=session,
            )
            if document is None:
                raise TrackedProductNotFoundError("Tracked product not found")

            return self._tracked_product_response(document)

        with self.db.client.start_session() as session:
            return session.with_transaction(update)

    def delete_tracked_product(
        self,
        household_id: int,
        user_id: int,
        product_id: int,
    ) -> None:
        key = {"household_id": household_id, "product_id": product_id}

        def delete(session: ClientSession) -> None:
            self._require_household_write_access(session, household_id, user_id)

            result = self.db.tracked_products.delete_one(key, session=session)
            if result.deleted_count == 0:
                raise TrackedProductNotFoundError("Tracked product not found")

        with self.db.client.start_session() as session:
            session.with_transaction(delete)

    def get_low_stock_products(
        self,
        household_id: int,
    ) -> list[tuple[TrackedProductResponse, Decimal]]:
        pipeline = [
            # берём только нужную семью
            {"$match": {"household_id": household_id}},

            # для каждого порога ищем остаток того же товара в той же семье
            {
                "$lookup": {
                    "from": "inventory_items",
                    "localField": "product_id",
                    "foreignField": "product_id",
                    "pipeline": [
                        # проверка на семью
                        {"$match": {"household_id": household_id}},
                        # берём только количество остатка
                        {"$project": {"_id": 0, "quantity_milli": 1}},
                    ],
                    # результат записывается в массив stock
                    "as": "stock",
                }
            },
            {
                "$set": {
                    "current_quantity_milli": {
                        "$ifNull": [ # если остаток ещё не записан, считаем его равным нулю
                            {"$arrayElemAt": ["$stock.quantity_milli", 0]}, # берём количество из первой записи
                            0,
                        ]
                    }
                }
            },
            {
                "$match": {
                    "$expr": { # сравниваем два поля
                        "$lt": [ # оставляем товары, у которых остаток строго меньше (lt) порога
                            "$current_quantity_milli",
                            "$minimum_quantity_milli",
                        ]
                    }
                }
            },
            {"$sort": {"product_id": 1}},
        ]
        # выполняем все шаги агрегации
        documents = self.db.tracked_products.aggregate(pipeline)
        # возвращаем пары из порога и текущего остатка
        return [
            (
                self._tracked_product_response(document),
                Decimal(document["current_quantity_milli"]).scaleb(-3),
            )
            for document in documents
        ]