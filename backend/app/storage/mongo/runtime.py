from collections.abc import Iterator
from contextlib import contextmanager

from pymongo import MongoClient

from app.storage.mongo.adapter import MongoStorage
from app.storage.mongo.database import create_client, database_name
from app.storage.mongo.schema import prepare_schema


_client: MongoClient | None = None


def prepare() -> None:
    with create_client() as client:
        client.admin.command("ping")
        prepare_schema(client[database_name()])


def startup() -> None:
    global _client

    if _client is not None:
        return

    client = create_client()
    try:
        client.admin.command("ping")
    except Exception:
        client.close()
        raise

    _client = client


def shutdown() -> None:
    global _client

    if _client is not None:
        _client.close()
        _client = None


@contextmanager
def open_storage() -> Iterator[MongoStorage]:
    if _client is None:
        raise RuntimeError("MongoDB runtime has not started")

    yield MongoStorage(_client[database_name()])