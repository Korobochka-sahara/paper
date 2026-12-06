from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.storage.contracts import Storage


def prepare() -> None:
    from alembic import command
    from alembic.config import Config

    backend_dir = Path(__file__).resolve().parents[3]
    command.upgrade(Config(str(backend_dir / "alembic.ini")), "head")


@contextmanager
def open_storage() -> Iterator[Storage]:
    from app.db.database import SessionLocal
    from app.storage.postgres.adapter import PostgresStorage

    with SessionLocal() as session:
        yield PostgresStorage(session)
