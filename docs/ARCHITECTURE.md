# Архитектура AutoMAX AI v2.0

## Modular Monolith
- `app/core` — проверенное ядро слотов и бронирования исходного проекта
- `app/tenants` — серверный tenant context
- `app/organizations`, `app/branches` — организации и филиалы
- `app/services` — каталог услуг
- `app/employees` — сотрудники
- `app/resources` — посты обслуживания
- `app/schedules` — расписания и исключения
- `app/bookings` — Booking Engine
- `app/clients` — минимальные профили клиентов
- `app/integrations/telegram` и `max` — тонкие канальные адаптеры
- `app/notifications` — Outbox и delivery
- `app/audit` — журнал критических действий

## Критические правила
- `tenant_id` не принимается как самостоятельный признак безопасности из произвольного запроса.
- Organization и Branch должны выбираться из проверенного авторизованного membership.
- Доступность слотов проверяется внутри транзакции создания/переноса записи.
- Мастер и пост должны быть доступны одновременно.
- Время хранится UTC, отображается в timezone филиала.
