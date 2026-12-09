from pymongo import ASCENDING
from pymongo.database import Database


def prepare_schema(db: Database) -> None:
    db.users.create_index("email", unique=True, name="users_email_unique")

    db.households.create_index(
        "members.user_id",
        name="households_member_user",
    )

    db.products.create_index(
        "barcode",
        unique=True,
        partialFilterExpression={"barcode": {"$type": "string"}},
        name="products_barcode_unique",
    )

    household_product = [
        ("household_id", ASCENDING),
        ("product_id", ASCENDING),
    ]
    db.inventory_items.create_index(
        household_product,
        unique=True,
        name="inventory_household_product_unique",
    )
    db.tracked_products.create_index(
        household_product,
        unique=True,
        name="tracked_household_product_unique",
    )

    db.refresh_tokens.create_index(
        "expires_at",
        name="refresh_tokens_expires_at",
    )