import os
from collections.abc import Iterator
from contextlib import contextmanager

from app.storage.contracts import Storage


def storage_backend() -> str:
    backend = os.getenv("PANTRY_STORAGE", "postgres")
    if backend != "postgres":
        raise RuntimeError(f"Unsupported PANTRY_STORAGE: {backend}. Available: postgres")
    return backend


@contextmanager
def open_storage() -> Iterator[Storage]:
    storage_backend()
    from app.db.database import SessionLocal
    from app.storage.postgres.adapter import PostgresStorage

    with SessionLocal() as session:
        yield PostgresStorage(session)


def get_storage() -> Iterator[Storage]:
    with open_storage() as storage:
        yield storage
