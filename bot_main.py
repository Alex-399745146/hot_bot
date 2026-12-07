"""Точка входа для хостингов, которые запускают один файл (Bothost).

Запускает то же, что `python manage.py run_bot`, но без manage.py.
"""

import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.core.management import call_command  # noqa: E402

if __name__ == "__main__":
    # На хостинге нет отдельного шага деплоя: схему обновляем при старте.
    call_command("migrate", interactive=False, verbosity=0)
    call_command("run_bot")
