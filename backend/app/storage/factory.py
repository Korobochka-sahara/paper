import os
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from types import ModuleType

from app.storage.contracts import Storage


STORAGE_BACKENDS = ("postgres", "sqlite", "mongo", "neo4j")


def storage_backend() -> str:
    backend = os.getenv("PANTRY_STORAGE", "postgres").strip().lower()
    if backend == "mongodb":
        backend = "mongo"
    if backend not in STORAGE_BACKENDS:
        raise RuntimeError(
            f"Unknown storage {backend!r}. Choices: {', '.join(STORAGE_BACKENDS)}."
        )
    return backend


def storage_runtime() -> ModuleType:
    backend = storage_backend()
    module_name = f"app.storage.{backend}.runtime"
    try:
        return import_module(module_name)
    except ModuleNotFoundError as error:
        if error.name not in (module_name, f"app.storage.{backend}"):
            raise
        raise RuntimeError(
            f"Storage {backend!r} is not implemented yet. "
            f"Add {module_name} with prepare() and open_storage()."
        ) from error


@contextmanager
def open_storage() -> Iterator[Storage]:
    with storage_runtime().open_storage() as storage:
        yield storage


def get_storage() -> Iterator[Storage]:
    with open_storage() as storage:
        yield storage
