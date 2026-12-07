"""Точка входа для VPS: бот + веб-админка в одном процессе.

waitress поднимает HTTP в отдельном потоке (админка на PORT),
в основном потоке работает бот через LongPoll.

На Bothost веб-часть невозможна: платформа сама занимает PORT своим
сервером-заглушкой. Там используйте bot_main.py.

Локально можно проверить только веб: `SKIP_BOT=1 python web_main.py`.
"""

import os
import threading

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.core.management import call_command  # noqa: E402
from waitress import serve  # noqa: E402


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


def _run_web(application, port: int) -> None:
    try:
        serve(application, host="0.0.0.0", port=port, threads=4)
    except OSError as exc:
        # На Bothost порт уже занят сервером платформы — это нормально.
        print(f"Веб-сервер не запущен: порт {port} занят ({exc})")


def start_web() -> None:
    # Импорт внутри функции: WhiteNoise сканирует STATIC_ROOT при создании
    # WSGI-приложения, поэтому collectstatic должен пройти раньше.
    from config.wsgi import application

    port = int(os.getenv("PORT", "3000"))
    threading.Thread(target=_run_web, args=(application, port), daemon=True).start()
    print(f"Веб-админка на порту {port}")


if __name__ == "__main__":
    call_command("migrate", interactive=False, verbosity=0)
    # На хостинге статики в репозитории нет: собираем при старте.
    call_command("collectstatic", interactive=False, verbosity=0)
    ensure_superuser()
    start_web()

    if os.getenv("SKIP_BOT") != "1":
        call_command("run_bot")
    else:
        # Для локальной проверки веба: держим процесс живым.
        threading.Event().wait()
