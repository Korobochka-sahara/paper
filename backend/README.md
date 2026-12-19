# Backend — запуск приложения

Реализованы `postgres`, `sqlite`, `mongo` (псевдоним `mongodb`) и `neo4j`. Здесь описан ручной запуск. [Нагрузочный тест](../experiments/README.md) сам запускает API и временные базы.

## 1. Окружение Python

Все команды ниже рассчитаны на PowerShell. Корень проекта — `C:\Users\korobochka_sahara\projects\paper`.

Если `backend/.venv` уже установлен, достаточно его активировать. Создание окружения нужно при первоначальной настройке:

```powershell
cd C:\Users\korobochka_sahara\projects\paper
python -m venv backend/.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
```

Если PowerShell запрещает активацию, можно выполнять команды через полный путь `.\backend\.venv\Scripts\python.exe` из корня. Для `run_local.ps1` нужен выбранный Python в PATH, поэтому обычно используется активированное окружение.

Для первой настройки скопируйте `backend/.env.example` в `backend/.env`. Существующий `.env` сохраните и дополните недостающими параметрами.

```powershell
Copy-Item backend/.env.example backend/.env
```

В `.env` задаются:

```dotenv
SECRET_KEY=<случайная строка минимум 32 байта>
DATABASE_URL=postgresql://smart_pantry:smart_pantry_password@127.0.0.1:5533/smart_pantry
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=<пароль вашего контейнера Neo4j>
NEO4J_DATABASE=neo4j
MONGO_URI=mongodb://127.0.0.1:27017/?replicaSet=rs0&directConnection=true
MONGO_DATABASE=smart_pantry_mongo
MINERU_BASE_URL=http://127.0.0.1:8001
```

Для генерации SECRET_KEY можно выполнить `python -c "import secrets; print(secrets.token_hex(32))"` и записать результат в `.env`.

Параметры хранилищ задаются один раз. После этого выбор выполняется `-Storage`. Переменные текущего процесса PowerShell имеют приоритет над `.env`.

## 2. SQLite

Из корня с активным окружением:

```powershell
cd backend
.\run_local.ps1 -Storage sqlite -Port 8000
```

Docker для SQLite не требуется. Файл по умолчанию — `backend/data/pantry.sqlite3`. Подготовка создаёт отсутствующие таблицы. Для старого файла она также удаляет служебные даты вне refresh-токенов и добавляет joined_at участникам, если этого столбца ещё нет.

Для отдельной базы экспериментов задайте перед запуском:

```powershell
$env:SQLITE_PATH = 'data/coursework-check.sqlite3'
.\run_local.ps1 -Storage sqlite -Port 8000
```

Относительный SQLITE_PATH отсчитывается от `backend`. Для возврата к файлу из `.env` или значению по умолчанию выполните `Remove-Item Env:SQLITE_PATH -ErrorAction SilentlyContinue` перед следующим запуском.

## 3. PostgreSQL

Запустите Docker Desktop. Из корня проекта:

```powershell
docker compose up -d --wait postgres
```

Сервер доступен на `127.0.0.1:5533`. DATABASE_URL должен соответствовать пользователю, паролю и имени базы контейнера. Затем:

```powershell
cd backend
.\run_local.ps1 -Storage postgres -Port 8000
```

При запуске применяются миграции Alembic к базе из DATABASE_URL.

## 4. Neo4j

Если контейнер `paper-neo4j` уже создан:

```powershell
docker start paper-neo4j
```

Если контейнера ещё нет, создайте его один раз. Пароль замените своим и укажите тот же пароль в backend/.env:

```powershell
docker run -d --name paper-neo4j `
  -p 127.0.0.1:7474:7474 `
  -p 127.0.0.1:7687:7687 `
  -e NEO4J_AUTH=neo4j/your-local-password `
  -v paper_neo4j_data:/data `
  neo4j:5.26
```

Дождитесь готовности сервера. Browser доступен по адресу `http://127.0.0.1:7474`. Python использует Bolt на порту 7687. Пароль NEO4J_AUTH задаётся при первой инициализации данных, его изменение в команде не меняет пароль существующей базы.

Затем из backend:

```powershell
.\run_local.ps1 -Storage neo4j -Port 8000
```

Подготовка создаёт ограничения и счётчики ID. FastAPI открывает драйвер на время работы приложения и сессию на каждый запрос. Количества хранятся целыми тысячными, в API преобразуются в Decimal. [Устройство файлов Neo4j](app/storage/neo4j/README.md).

## MongoDB

Адаптер использует транзакции. Для локальной разработки можно создать одноузловой replica set на свободном порту 27017. Выполните из корня при активном виртуальном окружении

```powershell
docker run -d --name paper-mongo -p 127.0.0.1:27017:27017 -v paper_mongo_data:/data/db mongo:8.0 mongod --replSet rs0 --bind_ip_all
# После запуска mongod однократно инициализируйте набор
docker exec paper-mongo mongosh --quiet --eval 'rs.initiate({_id:"rs0",members:[{_id:0,host:"localhost:27017"}]})'
docker exec paper-mongo mongosh --quiet --eval 'db.hello().isWritablePrimary'
# Когда проверка вернула true
.\backend\run_local.ps1 -Storage mongo
```

Для существующего контейнера достаточно `docker start paper-mongo`. После остановки API используйте `docker stop paper-mongo`. Том сохраняется. В этом локальном примере нет аутентификации. Не публикуйте порт во внешнюю сеть.

## 5. Проверка приложения

При успешном запуске API работает по адресу `http://127.0.0.1:8000/`, Swagger — `http://127.0.0.1:8000/docs`. Консоль сервера обычно пуста. В ней выводятся HTTP-ошибки 400–599, включая ожидаемые отрицательные проверки теста.

Откройте второй PowerShell. Из корня проекта:

```powershell
cd C:\Users\korobochka_sahara\projects\paper
.\backend\.venv\Scripts\python.exe -m experiments.run --base-url http://127.0.0.1:8000
```

Успех обозначается `Common HTTP scenario passed`, код завершения 0. Ошибка обозначается `Common HTTP scenario failed` с методом, адресом, ожидаемым и фактическим HTTP-кодом. [Полный состав сценария](../experiments/README.md).

Параметр `--base-url` используется только для определения типа СУБД по заголовку `X-Pantry-Storage` ответа на `GET /`. Сам тест выполняется на отдельном API с временной базой. Можно сразу выбрать СУБД командой `python -m experiments.run --db sqlite` из корня в окружении backend.

Для переключения остановите API через Ctrl+C, запустите нужную СУБД и повторите `run_local.ps1 -Storage ...`. Можно запускать несколько API в разных терминалах с разными портами.

## 6. Остановка

Остановите API через Ctrl+C. Серверы баз при необходимости останавливаются отдельно из корня проекта:

```powershell
docker compose stop postgres
docker stop paper-neo4j
```

## 7. Android и OCR

Android использует адрес API из настроек сборки. Для эмулятора стандартный адрес — `http://10.0.2.2:8000/`. [Сборка Android](../android/README.md).

Для реального OCR запустите ML-сервис `docker compose up -d --build ml` из корня и Ollama с моделью `qwen2.5:7b-instruct`. Обычный API и общий тест хранилищ работают без этих запущенных сервисов. Импортируемые библиотеки парсера должны быть установлены через requirements.txt.

## Как устроен запуск

`run_local.ps1` задаёт рабочую папку и PYTHONPATH, передаёт аргументы в `app.storage.launch`. `launch.py` выбирает runtime, вызывает prepare() и запускает Uvicorn с reload. Lifespan FastAPI вызывает startup()/shutdown(), если они есть у runtime. При выборе SQLite сервер PostgreSQL не используется.

## Файлы

`app/api/` содержит HTTP-маршруты, `app/schemas/` — контракты запросов и ответов, `app/storage/` — адаптеры, `app/security.py` — JWT, `app/tasks/` — очистку токенов, `app/services/` — OCR. `app/models/` и `alembic/` относятся к PostgreSQL. Список зависимостей backend находится в requirements.txt.
