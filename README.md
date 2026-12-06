# Paper — Smart Pantry

Курсовой проект сравнивает хранение одних данных через общий FastAPI API. Реализованы PostgreSQL, SQLite и Neo4j. MongoDB предусмотрен фабрикой, его адаптер пока отсутствует. Android-клиент находится в `android/`.

Приложение хранит пользователей, семьи, каталог товаров, запасы и пороги пополнения. Поддерживает роли участников, JWT access/refresh-токены и обработку чеков.

## Устройство

```text
Android / Swagger / общий HTTP-тест
                 |
             FastAPI
                 |
          контракт Storage
          /      |       \
 PostgreSQL   SQLite    Neo4j
```

Для распознавания чеков backend также обращается к MinerU-сервису и Ollama/Qwen. Обычные операции и общий тест хранилищ работают без запущенных ML и Ollama. После распознавания добавление в запасы выполняется отдельным подтверждённым запросом.

| Каталог или файл | Назначение |
| --- | --- |
| `backend/` | FastAPI, конфигурация и зависимости Python. |
| `backend/app/storage/` | Контракт, фабрика, запуск и адаптеры трёх СУБД. |
| `backend/alembic/` | Миграции PostgreSQL. |
| `experiments/run.py` | Единый HTTP-тест для всех хранилищ. |
| `android/` | Android-клиент и его инструкции сборки. |
| `ml/ocr_service/` | MinerU-сервис и парсер чека через Ollama. |
| `ml/ocr/`, `ml/results/`, `ml/tests/` | Отдельные эксперименты и проверки OCR. |
| `docker-compose.yaml` | PostgreSQL, отдельный тестовый PostgreSQL, ML и backend с PostgreSQL. |

## Запуск и проверка

Подробные команды настройки окружения, запуска каждой СУБД, переключения и остановки находятся в [инструкции backend](backend/README.md). Состав и запуск общего теста описаны в [experiments/README.md](experiments/README.md).

После настройки `backend/.env`, с активным окружением backend:

```powershell
cd backend
.\run_local.ps1 -Storage sqlite
```

Другие реализованные варианты — `-Storage postgres` и `-Storage neo4j`. Сервер соответствующей СУБД должен быть запущен заранее. SQLite использует локальный файл.

Swagger доступен по адресу `http://127.0.0.1:8000/docs`. Параметр `-Port` меняет порт API.

В другом терминале из корня проекта:

```powershell
.\backend\.venv\Scripts\python.exe -m experiments.run --base-url http://127.0.0.1:8000
```

Сценарий создаёт пользователей и товары. Семьи, созданные успешно завершившимся прогоном, удаляются через API. Для повторных запусков используются уникальные email и штрихкоды.

## Docker Compose

Из корня проекта:

```powershell
docker compose up -d --wait postgres
```

Это запускает PostgreSQL на `127.0.0.1:5533`. Полный стек запускается `docker compose up --build` и использует PostgreSQL. Neo4j в текущий Compose не включён, его запуск описан в инструкции backend. Compose не запускает Ollama.

## Android и OCR

Команды сборки и настройки адреса API находятся в [android/README.md](android/README.md). Для Android Emulator используется `http://10.0.2.2:8000/`.

ML-сервис можно запустить командой `docker compose up -d --build ml`. Для парсинга должен работать Ollama с моделью `qwen2.5:7b-instruct`. Локальный backend использует `MINERU_BASE_URL=http://127.0.0.1:8001`. [Устройство ML](ml/README.md).

OCR-проверки из `ml/tests/` и Android unit-тесты относятся к своим компонентам. Общий тест СУБД не запускает OCR, Android и измерение производительности.
