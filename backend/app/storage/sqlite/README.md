# SQLite

`adapter.py` реализует контракт Storage и возвращает Pydantic-ответы API. `models.py` описывает таблицы SQLite. `database.py` создаёт движок и сессии, `init_db.py` подготавливает таблицы. `runtime.py` предоставляет prepare() и open_storage() фабрике.

`auth_service.py` отвечает за пользователей и токены. `household_service.py` реализует семьи и роли. `inventory_service.py` изменяет запасы, `tracked_product_service.py` управляет порогами. `auxiliary_functions.py` содержит проверки членства и ролей и доступ к общим исключениям.

`product_matching.py` загружает товары в порядке ID через SQLAlchemy, затем вызывает общий `storage/product_matching.py`. Нормализация, оценки RapidFuzz и пагинация после ранжирования общие с Neo4j. Старые импорты вспомогательных функций сохранены.

Запуск из backend выполняется командой `./run_local.ps1 -Storage sqlite`. Файл базы задаётся SQLITE_PATH, по умолчанию backend/data/pantry.sqlite3. Относительный путь отсчитывается от backend. Общий HTTP-сценарий описан в `experiments/README.md`.
