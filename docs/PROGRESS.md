# Журнал выполнения AutoMAX AI v2.0

## 2026-12-18 — Шаг 1
- ТЗ скопировано в `docs/requirements/AutoMAX_AI_TZ_v2.0.docx`.
- Извлечён текстовый вариант для поиска: `docs/requirements/AutoMAX_AI_TZ_v2.0.txt` (517 абзацев).
- Перед исправлениями проверена чистота Git: ветка `main` синхронизирована с `origin/main`.

## 2026-12-18 — Шаг 2
- Сверено ТЗ: особо проверены разделы multi-tenant, транзакционное бронирование, совместимость ресурсов, Outbox и API.
- Найдено критическое несоответствие: `BookingEngine` был in-memory proof-of-concept и не использовался API, поэтому не обеспечивал корректность production-записей.
- Найдены дополнительные блокеры: API выдавал пустые списки; tenant context не устанавливался проверенной аутентификацией.

## 2026-12-18 — Шаг 3–5
- In-memory Booking Engine заменён на SQLAlchemy DB-backed транзакционный сервис.
- В одной транзакции выполняются membership/tenant проверки, блокировка ресурса, проверка конфликтов с учётом service buffers, создание записи, audit log и notification outbox.
- Добавлена ревизия `0006` с persisted reserved intervals и индексами по ресурсам.
- Интеграционные тесты на SQLite подтверждают успешное бронирование, конфликт мастера/поста, outbox atomicity и межорганизационный запрет.
- Полный набор: 51 passed. Alembic с чистой базы: `0006 (head)`.

## 2026-12-18 — Шаг 6–9
- Добавлена JWT-аутентификация с PBKDF2-HMAC-SHA256 паролями.
- Tenant API context теперь передаётся явно из проверенного JWT + membership; `X-Organization-ID`/`X-Branch-ID` принимаются только после проверки membership.
- `GET /organizations` и `GET /branches` читают реальные данные, добавлены `POST /bookings`, `GET /bookings`, `GET /overview`.
- Главная панель использует реальные агрегаты API; статические демонстрационные нули удалены.
- Добавлен one-time CLI bootstrap первой организации/филиала/owner с закрытым вводом пароля.
- Обновлены README и инструкции запуска.
- Полный backend suite: 55 passed.

## 2026-12-18 — Шаг 10
- Добавлена проверка EmployeeSchedule и ScheduleException при создании и переносе.
- Добавлена сущность BookingHistory и миграция `0007` для сохранения причин отмены и истории интервалов.
- Реализованы транзакционные перенос и отмена; старый интервал сохраняется при конфликте.
- Добавлены API endpoints `/bookings/{id}/reschedule` и `/bookings/{id}/cancel`.
- Исправлены последовательные SQLAlchemy-транзакции через `_begin_if_needed`.
- Полный набор тестов: 59 passed.

## 2026-12-18 — Шаг 11–12
- Добавлены CRUD API услуг, сотрудников и постов с tenant/RBAC-проверками.
- Добавлен Outbox worker: до 50 событий за проход, exponential backoff с jitter, максимум 5 попыток и статусы доставки.
- Добавлен scheduler CLI для повторного запуска outbox.
- Добавлена миграция `0008` с уникальностью webhook replay protection.
- Outbox/webhook тесты: 3 passed.
- Исправлена миграция `0008` для SQLite через batch-alter table.
- Чистая Alembic-миграция прошла до `0008 (head)`.
- Полный набор тестов после всех изменений: 64 passed.

## 2026-12-18 — Шаг 13–14
- Добавлен HMAC webhook helper и Fernet-шифрование messenger secrets.
- Добавлен `GET /api/v1/integrations/status` без раскрытия токенов/секретов.
- Telegram webhook использует официальный secret-token header; replay защищён уникальными event_id.
- MAX webhook не реализован как заявленная функция до проверки актуальной официальной документации.
- Integration secret/webhook тесты прошли.
- Добавлен reminder scheduler для окон 24/3/1 часа с ±5 минут и дедупликацией Outbox payload.
- Scheduler объединён с delivery worker в один проход.
- Полный набор тестов: 69 passed.
## 2026-12-18 — Шаг 15–16
- Добавлен RBAC CRUD пользователей, membership и branch create/update.
- Добавлены integration configure/activate/deactivate endpoints с Fernet secret.
- Добавлен GET `/availability` с timezone филиала, графиком сотрудника/поста и конфликтами записей.
- Frontend разделы Записи/Календарь/Услуги/Сотрудники/Филиалы/Посты/Пользователи/Интеграции подключены к реальным API клиентам.
- Полный набор тестов: 72 passed.

## 2026-12-18 — Шаг 17
- Добавлен scheduler Compose-сервис для Outbox/reminders.
- Добавлен backup Compose-сервис с daily loop и отдельным volume для dump-файлов.
- Добавлен PostgreSQL-concurrency test marker; он корректно skips when TEST_POSTGRES_URL absent.
- Полный suite: 73 passed, 1 skipped.

## 2026-12-18 — Финальная E2E и backup проверка
- Реализован HTTP E2E flow: login, overview, create, reschedule, cancel.
- Добавлен backup archive verification script и restore procedure.
- Добавлены Docker scheduler/backup loop services.
- Реальный Docker PostgreSQL/VPS запуск заблокирован overlay mount ограничением текущей среды.
- PostgreSQL concurrency test выполняется при TEST_POSTGRES_URL; локально skip.
- Полный набор тестов: 74 passed, 1 skipped.

## 2026-12-18 — Полный календарь
- Добавлен backend `/api/v1/calendar` с филиалом, фильтрами и свободными слотами.
- Добавлен frontend календарь: month/week/day modes, filters по филиалу/услуге/сотруднику/посту.
- Исправлен синтаксис FastAPI calendar params и восстановлена production frontend build.
- React/TypeScript/Vite build проходит успешно.
- Full suite: 77 passed на PostgreSQL.

## 2026-12-18 — Повторный аудит
- Создан `docs/AUDIT_REPORT.md` с действительными открытыми блокерами.
- Telegram webhook больше не принимает произвольный organization header; tenant определяется по совпадающему server-side webhook secret.
- MAX webhook честно отвечает 501 до актуальной official API проверки.
- Добавлен rate limiter и security headers.
- Повторный full suite на PostgreSQL: 76 passed.

## 2026-12-18 — PostgreSQL/VPS выполнение
- Установлен PostgreSQL 18 локально на Ubuntu.
- Созданы test БД и пользователь, Alembic миграции 0001-0008 выполнены на PostgreSQL.
- Реальный `TEST_POSTGRES_URL` concurrency test прошёл: 75 тестов full suite.
- Создан `pg_dump` custom archive, checksum/pg_restore listing проверены.
- Отдельная БД восстановлена и проверена контрольной строкой `automax-backup-smoke`.

## Остальные блокеры
- Реальные Telegram/MAX сценарии требуют credentials, official API verification и production webhook settings.
- Нужны реальный PostgreSQL concurrency test и backup/restore на VPS.
- Требуется финальный календарь/E2E frontend и удаление оставшихся неработающих разделов.

## Исправления по повторной проверке
- Чтение записей ограничено действующим доступом сотрудника к организации и филиалам, включая поиск по учётной записи в мессенджере.
- Календарь с выбранной услугой снова возвращает свободные слоты.
- Telegram webhook проверяет секрет и идемпотентно сохраняет факт получения события в текущей транзакции. Это не выполнение команды бронирования: диспетчер бота в этом маршруте ещё не подключён.
- Пока транспорт уведомлений не подключён, отправка откладывается без отметки о доставке и без расходования попыток. Ранее помеченные `DELIVERED` записи автоматически не пересылаются.
