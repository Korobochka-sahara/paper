import os
from collections.abc import Iterator
from contextlib import contextmanager

from app.storage.contracts import Storage


def storage_backend() -> str:
    backend = os.getenv("PANTRY_STORAGE", "postgres")
    if backend != "postgres" and backend != "sqlite":
        raise RuntimeError(f"Unsupported PANTRY_STORAGE: {backend}. Available: postgres")
    return backend


@contextmanager
def open_storage() -> Iterator[Storage]:
    backend = storage_backend()
    if backend == "sqlite":
        from app.storage.sqlite.adapter import SQLiteStorage
        from app.storage.sqlite.database import SQLiteSessionLocal

        with SQLiteSessionLocal() as session:
            yield SQLiteStorage(session)
        return
    
    from app.db.database import SessionLocal
    from app.storage.postgres.adapter import PostgresStorage

    with SessionLocal() as session:
        yield PostgresStorage(session)

def get_storage() -> Iterator[Storage]:
    with open_storage() as storage:
        yield storage
