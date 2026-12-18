# AutoMAX AI v2.0

Платформа многофилиальной онлайн-записи для автосервисов через Telegram, MAX и веб-панель администратора.

## Текущий статус

- Backend: FastAPI с моделями модульного монолитa и Booking Engine.
- Миграции: Alembic, ревизия `0006 (head)` проверена.
- Тесты: 55 backend-тестов проходят.
- Docker: Compose-конфигурация для PostgreSQL, backend, frontend и nginx готова.
- Frontend: React/TypeScript/Vite админ-панель собрана через Docker Node build stage.
- Секреты: `.env` исключён из Git; пример доступен в `.env.example`.

## Быстрый запуск

```bash
cp .env.example .env
# Укажите реальные POSTGRES_PASSWORD, SECRET_KEY и PII-ключи.
docker compose up -d --build
# Создайте первую организацию, филиал и owner (пароль вводится скрыто):
docker compose exec backend python -m app.auth.bootstrap_cli
```

Health check:

```text
http://localhost/api/v1/health
```

## Локальные проверки

```bash
cd backend
PYTHONPATH=. .venv/bin/python -m pytest -q
DATABASE_URL=sqlite:///./automax.db PYTHONPATH=. .venv/bin/alembic -c alembic.ini upgrade head
```

## Структура

- `backend/app/core` — исходное ядро слотов и бронирования.
- `backend/app/bookings` — Booking Engine.
- `backend/app/tenants`, `organizations`, `branches` — multi-tenant.
- `backend/app/services`, `employees`, `resources`, `schedules` — каталог и расписание.
- `backend/app/integrations` — Telegram, MAX и messenger connections.
- `backend/app/notifications`, `auth`, `audit` — Outbox, RBAC и журнал действий.
- `frontend` — административная панель.
- `deploy` — nginx, backup/restore и HTTPS-инструкции.
- `docs` — архитектура и развёртывание.

## Перед production

1. Настройте домен и TLS.
2. Укажите реальные Telegram/MAX-токены.
3. Проверьте PostgreSQL backup/restore на VPS.
4. Настройте резервное копирование и ротацию секретов.
5. Подключите реальный репозиторий через SSH или HTTPS.
