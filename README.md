# Paper — Smart Pantry

Курсовой проект сравнивает PostgreSQL, SQLite, MongoDB и Neo4j через единый HTTP API на FastAPI. Android-клиент находится в `android/`.

Приложение хранит пользователей, семьи, каталог товаров, запасы и пороги пополнения. Поддерживает роли участников, JWT access/refresh-токены и обработку чеков.

## Устройство

```text
Android / Swagger / общий HTTP-тест
                 |
             FastAPI
                 |
          контракт Storage
       /     |      |      \
 PostgreSQL SQLite MongoDB Neo4j
```

Для распознавания чеков backend также обращается к MinerU-сервису и Ollama/Qwen. Обычные операции и общий тест хранилищ работают без запущенных ML и Ollama. После распознавания добавление в запасы выполняется отдельным подтверждённым запросом. Работает только на PostgreSQL.

| Каталог или файл | Назначение |
| --- | --- |
| `backend/` | FastAPI, конфигурация и зависимости Python. |
| `backend/app/storage/` | Контракт, фабрика, запуск и адаптеры четырёх СУБД. |
| `experiments/study.ps1` | Последовательный запуск трёх профилей нагрузки. |
| `experiments/results/` | Замеры, журналы и сводки по профилям. |
| `backend/alembic/` | Миграции PostgreSQL. |
| `experiments/run.py` | Единый HTTP-тест для всех хранилищ. |
| `android/` | Android-клиент и его инструкции сборки. |
| `ml/ocr_service/` | MinerU-сервис и парсер чека через Ollama. |
| `ml/ocr/`, `ml/results/`, `ml/tests/` | Отдельные эксперименты и проверки OCR. |
| `docker-compose.yaml` | Локальные PostgreSQL, ML и backend. Для замеров используется отдельный `experiments/compose.yaml`. |

## Запуск и проверка

Подробные команды настройки окружения, запуска каждой СУБД, переключения и остановки находятся в [инструкции backend](backend/README.md). Состав и запуск общего теста описаны в [experiments/README.md](experiments/README.md).

После настройки `backend/.env`, с активным окружением backend:

```powershell
cd backend
.\run_local.ps1 -Storage sqlite
```

Доступны также `-Storage postgres`, `-Storage mongo` и `-Storage neo4j`. Сервер соответствующей СУБД должен быть запущен заранее. SQLite использует локальный файл.

Swagger доступен по адресу `http://127.0.0.1:8000/docs`. Параметр `-Port` меняет порт API.

В другом терминале из корня проекта:

```powershell
.\backend\.venv\Scripts\python.exe -m experiments.run --base-url http://127.0.0.1:8000
```

Проверка получает тип хранилища через `GET /` и запускает отдельный API с временной базой того же типа. После проверки база удаляется. Без запущенного API используйте `python -m experiments.run --db sqlite` в окружении backend.

## Нагрузочные эксперименты

Запустите Docker Desktop и установите зависимости в `backend/.venv`. Из корня проекта в PowerShell выполните

```powershell
.\experiments\study.ps1 -OutputDir experiments/repeat-01
```

Скрипт самостоятельно поднимает API и временные базы по очереди. Рабочее приложение, Android и OCR в замерах не участвуют. Не запускайте две копии стенда одновременно. См. [устройство тестов и параметры](experiments/README.md) и [сохранённые результаты](experiments/results/).

## Docker Compose

Из корня проекта:

```powershell
docker compose up -d --wait postgres
```

Это запускает PostgreSQL на `127.0.0.1:5533`. Полный стек запускается `docker compose up --build` и использует PostgreSQL. MongoDB и Neo4j запускаются отдельно. Локальная настройка описана в инструкции backend. Compose не запускает Ollama.

## Android и OCR

Команды сборки и настройки адреса API находятся в [android/README.md](android/README.md). Для Android Emulator используется `http://10.0.2.2:8000/`.

ML-сервис можно запустить командой `docker compose up -d --build ml`. Для парсинга должен работать Ollama с моделью `qwen2.5:7b-instruct`. Локальный backend использует `MINERU_BASE_URL=http://127.0.0.1:8001`. [Устройство ML](ml/README.md).

OCR-проверки из `ml/tests/` и Android unit-тесты относятся к своим компонентам. Общий тест СУБД не запускает OCR, Android и измерение производительности.
