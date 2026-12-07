"""Служебные view: проверка живости для мониторинга."""

from django.db import connection
from django.http import JsonResponse

from bot.models import Participant


def health(request):
    """200 — приложение и база живы. Используется внешним монитором."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_ok = True
    except Exception:
        db_ok = False

    last_seen = (
        Participant.objects.order_by("-last_seen_at")
        .values_list("last_seen_at", flat=True)
        .first()
    )

    return JsonResponse(
        {
            "status": "ok" if db_ok else "error",
            "db": db_ok,
            "last_activity": last_seen.isoformat() if last_seen else None,
        },
        status=200 if db_ok else 503,
    )
