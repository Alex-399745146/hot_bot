# Деплой на Bothost: бот + админка

Один контейнер запускает два процесса:

- **uvicorn** (+ a2wsgi для Django) — HTTP, админка по `/admin/`;
- **бот** — LongPoll в основном потоке.

Точка входа — `web_main.py`. Важно: платформа считает проект веб-сервисом только если видит знакомый HTTP-сервер (uvicorn/fastapi/aiohttp/flask). Поэтому здесь uvicorn, а не waitress: иначе Bothost добавит свою обёртку на порт и админка не поднимется.

## Что нужно

- тариф **Basic 99 ₽** (1 ГБ RAM, 5 ГБ диск, env-переменные).
- репозиторий `github.com/Alex-399745146/hot_bot`, ветка `develop`.

## 1. Создать бота

1. bothost.ru → «Создать бота» → тип **VK**, язык Python **3.11**.
2. Bot Token — токен сообщества (уйдёт в `BOT_TOKEN`, код его понимает).
3. Git URL: `https://github.com/Alex-399745146/hot_bot.git`, ветка `develop`.
4. Включить **«Использовать домен»** — платформа выдаст `botNNNN.bothost.tech` и SSL.
5. Главный файл: **`web_main.py`**.

## 2. Переменные окружения

```
DJANGO_SECRET_KEY=<случайная строка>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=*
VK_GROUP_ID=242958752
DATA_DIR=/app/data
LOG_LEVEL=INFO
FULL_MENU=0
DJANGO_SUPERUSER_USERNAME=admin@mail.ru
DJANGO_SUPERUSER_PASSWORD=<пароль>
DJANGO_SUPERUSER_EMAIL=admin@mail.ru
```

Секрет: `python -c "import secrets; print(secrets.token_urlsafe(50))"`.

`DATA_DIR=/app/data` обязателен: там база, `media/` и логи. Иначе всё стирается при перезапуске.

Администратор создаётся автоматически при первом старте, если его ещё нет.

## 3. После деплоя

- Логи: `LongPoll запущен, группа ...`, `Веб-админка на порту ...`.
- Админка: `https://botNNNN.bothost.tech/admin/`.
- Вход: логин и пароль из `DJANGO_SUPERUSER_*`.

## 4. Как устроено

- Статика админки — whitenoise, без отдельного сервера.
- Медиа (`/media/...`) отдаётся **только после входа** в админку: аноним получает редирект на логин.
- Бот и веб работают в одном контейнере, база одна (SQLite в `/app/data`).
- Одновременно локального бота не запускать: один токен — один LongPoll.

## 5. Ограничения

- SQLite и два процесса: при активной работе админки возможны короткие блокировки записи. Для теста и 30–100 участников нормально.
- Память: waitress + Django ≈ 150 МБ, бот ≈ 150 МБ. На Basic (1 ГБ) с запасом.
- Если процесс падает по памяти (код 137) — тариф мал.

## 6. Обновление

Пуш в `develop` → Bothost пересобирает контейнер и перезапускает.

## Текущий деплой (тест)

- Панель: bothost.ru, тариф Basic
- Бот: `bot_1796673293_4580_actek`, платформа VK, ветка `develop`
- Домен: https://hotbot.bothost.tech
- Админка: https://hotbot.bothost.tech/admin/
- Сборка и логи: панель Bothost → карточка бота → «Логи»
