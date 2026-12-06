import os
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[3]
# путь к файлу базы
DB_PATH = Path(os.getenv('SQLITE_PATH', str(BACKEND_DIR / 'data' / 'pantry.sqlite3')))
if not DB_PATH.is_absolute():
    DB_PATH = BACKEND_DIR / DB_PATH
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# настраивает SQLAlchemy для SQLite
engine = create_engine(
    URL.create("sqlite+pysqlite", database=str(DB_PATH))
)

@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, _conection_record):
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = ON")
    finally:
        cursor.close()

# создаёт сессию
SQLiteSessionLocal = sessionmaker(bind=engine)