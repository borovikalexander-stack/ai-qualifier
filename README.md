# AI Qualifier — MVP

Сервис ИИ-агента-квалификатора. На текущем этапе реализованы базовый каркас, CRUD по сущности «Агент», база знаний на markdown-файлах и тестовый чат агента.

## Стек

- Python 3.12
- FastAPI + Uvicorn
- SQLAlchemy 2.x + Alembic
- PostgreSQL 16
- Jinja2 для HTML-админки
- Pydantic Settings
- Docker Compose

## Структура проекта

```
ai-qualifier/
  app/
    main.py              # точка входа FastAPI
    core/                # конфигурация и подключение к БД
    models/              # ORM-модели SQLAlchemy
    schemas/             # Pydantic-схемы
    services/            # бизнес-логика
    routers/             # HTTP-роуты (admin + REST API)
    templates/           # Jinja2-шаблоны
    static/              # CSS и JS
  migrations/            # миграции Alembic
  docker-compose.yml
  Dockerfile
  requirements.txt
  .env.example
```

## Быстрый старт локально

1. Скопируйте файл переменных окружения:
   ```bash
   cp .env.example .env
   ```
2. Активируйте виртуальное окружение и установите зависимости:
   ```powershell
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Примените миграции и запустите backend:
   ```powershell
   alembic upgrade head
   uvicorn app.main:app --reload
   ```
4. Откройте админку: <http://localhost:8000/admin/agents>

На Windows можно запустить локальный режим через `start-local.bat`.

Тесты из активного `.venv`:

```powershell
pytest -q
```

На Windows можно запустить тесты через `test-local.bat`.

## Быстрый старт через Docker Compose

1. Скопируйте файл переменных окружения:
   ```bash
   cp .env.example .env
   ```
2. Соберите и запустите проект:
   ```bash
   docker compose up --build
   ```
   Контейнер `backend` автоматически выполнит `alembic upgrade head` при старте.

3. Откройте админку: <http://localhost:8000/admin/agents>

## Применение миграций вручную

Внутри запущенного контейнера:

```bash
docker compose exec backend alembic upgrade head
```

Создать новую миграцию (с автогенерацией по моделям):

```bash
docker compose exec backend alembic revision --autogenerate -m "сообщение"
```

## REST API

| Метод  | Путь                       | Описание                  |
|--------|----------------------------|---------------------------|
| GET    | `/api/agents`              | список агентов            |
| GET    | `/api/agents/{agent_id}`   | получить агента           |
| POST   | `/api/agents`              | создать агента            |
| PATCH  | `/api/agents/{agent_id}`   | частичное обновление      |
| DELETE | `/api/agents/{agent_id}`   | удалить агента            |

Интерактивная документация: <http://localhost:8000/docs>

## HTML-админка

- `/admin/agents` — список агентов
- `/admin/agents/new` — форма создания
- `/admin/agents/{agent_id}/edit` — форма редактирования
- `/admin/agents/{agent_id}/knowledge` — база знаний агента

## База знаний агента

База знаний хранит содержимое markdown-файлов в PostgreSQL. Файлы не сохраняются на диск: при загрузке backend читает `.md`, нормализует текст, считает хеш содержимого и создает chunks в таблице `knowledge_chunks`.

### Загрузка через HTML-админку

1. Откройте `/admin/agents`.
2. Создайте агента или откройте существующего.
3. Перейдите по ссылке `База знаний`.
4. Выберите markdown-файл и нажмите `Загрузить`.

Ограничения загрузки:

- только `.md`;
- кодировка UTF-8;
- размер не больше 2 MiB.

### Chunking

Алгоритм учитывает markdown-заголовки H1-H3:

- `#`, `##`, `###` формируют путь `heading_path`;
- формат пути: `H1 > H2 > H3`;
- текст до первого заголовка считается отдельным блоком без `heading_path`;
- блоки до 4000 символов сохраняются одним chunk;
- большие блоки режутся по 3000 символов;
- overlap между соседними chunk — 300 символов.

Повторная загрузка одинакового содержимого для одного агента запрещена: дубль отбивается по `sha256` нормализованного текста и ограничению `UniqueConstraint(agent_id, content_hash)`.

### API базы знаний

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/api/agents/{agent_id}/knowledge/files` | список файлов базы знаний |
| POST | `/api/agents/{agent_id}/knowledge/files` | загрузить `.md` через multipart/form-data, поле `file` |
| DELETE | `/api/agents/{agent_id}/knowledge/files/{file_id}` | удалить файл и его chunks |
| POST | `/api/agents/{agent_id}/knowledge/files/{file_id}/reindex` | пересоздать chunks из сохраненного markdown |
| GET | `/api/agents/{agent_id}/knowledge/chunks` | получить chunks агента |

## Тестовый чат агента

Тестовый чат позволяет проверить поведение агента прямо из админки: откройте `/admin/agents/{agent_id}/test` или нажмите `Тестировать` в списке агентов.

Для LLM нужны переменные `.env`:

- `LLM_API_KEY` — API-ключ провайдера. Не выводится в интерфейсе и не возвращается через API.
- `LLM_BASE_URL` — OpenAI-compatible endpoint, например `https://api.openai.com/v1`.
- `LLM_MODEL` — модель, например `gpt-4o-mini`.
- `LLM_JSON_MODE` — если `true`, backend передает `response_format: {"type": "json_object"}`.

Runtime работает так:

1. Берет `role_prompt` агента.
2. Ищет релевантные chunks базы знаний простым keyword-поиском без стемминга.
3. Собирает system prompt с ролью, фрагментами базы знаний, правилами и JSON-форматом ответа.
4. Отправляет историю тестового диалога в LLM.
5. Парсит JSON-ответ, сохраняет сообщения и обновляет `conversation.lead_data`.

Ограничения этапа:

- поиск keyword-based, embeddings будут добавлены позже;
- Telegram пока не подключен;
- полноценной авторизации пока нет;
- в production админка доступна только с localhost.

API тестового чата:

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/api/agents/{agent_id}/test-chat` | отправить тестовое сообщение агенту |
| POST | `/api/agents/{agent_id}/test-chat/reset` | сбросить тестовый диалог |
| GET | `/api/llm/health` | проверить LLM в development-окружении |

Тесты запускаются из активного `.venv`:

```bash
pytest -q
```

## Переменные окружения

| Переменная     | Описание                                      |
|----------------|-----------------------------------------------|
| `APP_NAME`     | Имя приложения                                |
| `APP_ENV`      | `development` или `production`                |
| `DATABASE_URL` | Строка подключения к PostgreSQL               |
| `SECRET_KEY`   | Секретный ключ приложения                     |
| `LLM_API_KEY` | API-ключ LLM-провайдера |
| `LLM_BASE_URL` | Базовый URL OpenAI-compatible API |
| `LLM_MODEL` | Модель для тестового чата |
| `LLM_JSON_MODE` | Включает JSON response format для совместимых провайдеров |

## Что не входит в текущий MVP

- Интеграция с Telegram
- Подключение к ИИ-провайдерам
- Embeddings и векторный поиск
- Сохранение исходных markdown-файлов на диск

Эти модули будут добавлены отдельно на следующих этапах.
