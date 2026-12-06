"""SQLite catalog loading with shared product ranking."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.storage import product_matching as matching
from app.storage.sqlite.models import SQLiteProduct
# Keep existing imports used by callers working.
from app.storage.product_matching import (
    normalize_name, enum_value, normalized_brand, to_base_quantity,
    package_score, score_product,
)

CANDIDATE_POOL_SIZE = 200


def catalog_candidates(db: Session) -> list[SQLiteProduct]:
    return list(db.scalars(select(SQLiteProduct).order_by(SQLiteProduct.id)).all())


def find_product_candidates(db, receipt_item, limit=3, min_score=45.0):
    return matching.find_product_candidates(
        catalog_candidates(db), receipt_item, limit, min_score,
    )


def search_catalog_products(db, query, limit=20, offset=0):
    if not matching.normalize_name(query):
        return []
    return matching.search_catalog_products(
        catalog_candidates(db), query, limit, offset,
    )
