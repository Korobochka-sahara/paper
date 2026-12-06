
from contextlib import contextmanager

from app.storage.neo4j.adapter import Neo4jStorage
from app.storage.neo4j.database import create_driver, database_name
from app.storage.neo4j.schema import prepare_schema

_driver = None


def prepare():
    with create_driver() as driver:
        driver.verify_connectivity()
        prepare_schema(driver)


def startup():
    global _driver
    if _driver is not None:
        return
    _driver = create_driver()
    try:
        _driver.verify_connectivity()
    except Exception:
        shutdown()
        raise


def shutdown():
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


@contextmanager
def open_storage():
    if _driver is None:
        raise RuntimeError('Neo4j runtime has not started')
    with _driver.session(database=database_name()) as session:
        storage = Neo4jStorage(session)
        try:
            yield storage
        finally:
            storage.close()

