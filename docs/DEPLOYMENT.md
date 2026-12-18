# Развертывание AutoMAX AI

## Требования
- Docker Engine и Docker Compose
- PostgreSQL 16 в compose-сервисе
- Домен и HTTPS/TLS для production
- Секреты Telegram/MAX вне Git

## Запуск
```bash
cp .env.example .env
# заполнить POSTGRES_PASSWORD, SECRET_KEY и токены
# создать реальные значения ключей PII
docker compose up -d --build
# Backend runs Alembic migrations during startup.
docker compose exec backend python -m app.auth.bootstrap_cli
```

## Проверка
- HTTP: `http://SERVER/api/v1/health`
- Backend healthcheck запускается Docker автоматически.

## HTTPS
Для публичного сервера установите Certbot или используйте существующий reverse proxy:

```bash
deploy/scripts/setup-https.sh example.com
```

Затем настройте nginx/прокси на 443 и перенаправление 80 → 443. Не используйте HTTP для production-секретов и webhook-интеграций.

## Резервное копирование
```bash
BACKUP_DIR=/backups docker compose exec postgres sh /scripts/backup.sh
```

Фактический backup-монтаж и расписание Cron должны быть настроены на VPS отдельно.

## Восстановление
```bash
docker compose exec postgres sh /scripts/restore.sh /backups/FILE.dump
```

Восстановление выполняется только после остановки записи и подтверждения оператора.

## Проверка archive backup

```bash
deploy/scripts/verify-backup.sh /backups/FILE.dump
```

Проверка должна отображать SHA-256 и подтверждать читаемость каталога архива через `pg_restore --list`.

## PostgreSQL concurrency check

На отдельной PostgreSQL тестовой базе:

```bash
TEST_POSTGRES_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/DB' \
  PYTHONPATH=. .venv/bin/python -m pytest -q tests/test_concurrent_postgres.py
```

Этот тест должен выполняться с реальной PostgreSQL и двумя конкурентными сессиями. Локальный skipped marker не является доказательством production-защиты.
