from sqlalchemy import inspect

from app.storage.sqlite.database import DB_PATH, engine
from app.storage.sqlite.models import SQLiteBase


def main() -> None:
    with engine.begin() as connection:
        # Keep schema changes together, including on older sqlite3 transaction modes.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        SQLiteBase.metadata.create_all(connection)
        inspector = inspect(connection)
        for table in SQLiteBase.metadata.sorted_tables:
            if table.name == "refresh_token":
                continue
            columns = {column["name"] for column in inspector.get_columns(table.name)}
            if table.name == "household_member" and "joined_at" not in columns:
                # SQLite ADD COLUMN requires a constant default on existing tables.
                # Use the upgrade time for memberships whose original dates were removed.
                joined_at = connection.exec_driver_sql(
                    "SELECT quote(CURRENT_TIMESTAMP)"
                ).scalar_one()
                connection.exec_driver_sql(
                    'ALTER TABLE "household_member" ADD COLUMN '
                    f'"joined_at" DATETIME NOT NULL DEFAULT {joined_at}'
                )

            for column in ("created_at", "updated_at", "joined_at"):
                if table.name == "household_member" and column == "joined_at":
                    continue
                if column in columns:
                    connection.exec_driver_sql(
                        f'ALTER TABLE "{table.name}" DROP COLUMN "{column}"'
                    )



if __name__ == "__main__":
    main()
