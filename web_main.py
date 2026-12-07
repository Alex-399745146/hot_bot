"""Точка входа для хостинга: бот + веб-админка в одном процессе.

Uvicorn поднимает HTTP (Django через a2wsgi) на PORT, бот работает
в фоновом потоке через LongPoll.

Почему uvicorn, а не waitress: Bothost считает приложение веб-сервисом
только если видит знакомый HTTP-сервер (uvicorn/fastapi/aiohttp/flask).
Иначе он добавляет свою обёртку на PORT и запускает бота подпроцессом —
и наша админка остаётся за бортом.

Локальная проверка только веба: `SKIP_BOT=1 python web_main.py`.
"""

import os
import threading

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

import uvicorn  # noqa: E402
from a2wsgi import WSGIMiddleware  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.core.management import call_command  # noqa: E402


def ensure_superuser() -> None:
    """Создать админа из переменных окружения, если его ещё нет."""
    username = os.getenv("DJANGO_SUPERUSER_USERNAME")
    password = os.getenv("DJANGO_SUPERUSER_PASSWORD")
    if not username or not password:
        return

    User = get_user_model()
    if User.objects.filter(username=username).exists():
        return

    User.objects.create_superuser(
        username=username,
        email=os.getenv("DJANGO_SUPERUSER_EMAIL", ""),
        password=password,
    )
    print(f"Создан администратор {username}")


def run_bot() -> None:
    try:
        call_command("run_bot")
    except Exception:
        import traceback

        traceback.print_exc()


def main() -> None:
    call_command("migrate", interactive=False, verbosity=0)
    # Статики в репозитории нет: собираем при старте.
    call_command("collectstatic", interactive=False, verbosity=0)
    ensure_superuser()

    if os.getenv("SKIP_BOT") != "1":
        threading.Thread(target=run_bot, daemon=True).start()

    # Импорт после collectstatic: WhiteNoise сканирует STATIC_ROOT при создании
    # WSGI-приложения.
    from config.wsgi import application

    port = int(os.getenv("PORT", "3000"))
    print(f"Веб-админка на порту {port}")
    uvicorn.run(WSGIMiddleware(application), host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    main()
