from app.models.base import Base
from app.models.household import Household
from app.models.household_member import HouseholdMember
from app.models.inventory_item import InventoryItem
from app.models.product import Product
from app.models.refresh_token import RefreshToken
from app.models.tracked_product import TrackedProduct
from app.models.user import User
from app.storage.sqlite.database import DB_PATH, engine
from app.storage.sqlite.models import SQLiteProduct


def main() -> None:
    # создаём таблицы
    assert Product.__table__.name == SQLiteProduct.__table__.name

    SQLiteProduct.__table__.create(engine, checkfirst=True)

    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Household.__table__,
            HouseholdMember.__table__,
            RefreshToken.__table__,
            InventoryItem.__table__,
            TrackedProduct.__table__,
        ],
    )

    print(f"SQLite initialized: {DB_PATH}")


if __name__ == "__main__":
    main()