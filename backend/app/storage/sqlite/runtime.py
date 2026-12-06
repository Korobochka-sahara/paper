from collections.abc import Iterator
from contextlib import contextmanager

from app.storage.contracts import Storage


def prepare() -> None:
    from app.storage.sqlite.init_db import main

    main()


@contextmanager
def open_storage() -> Iterator[Storage]:
    from app.storage.sqlite.adapter import SQLiteStorage
    from app.storage.sqlite.database import SQLiteSessionLocal

    with SQLiteSessionLocal() as session:
        yield SQLiteStorage(session)
