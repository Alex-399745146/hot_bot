"""Работа с «сутками бота».

Граница — 01:00 МСК: отчёт за день D принимается до 01:00 дня D+1.
Значит с 00:00 до 00:59 отчитываемся ещё за вчерашний день.
"""

from datetime import date, datetime, timedelta

from django.utils import timezone

from bot import constants


def reporting_date(moment: datetime | None = None) -> date:
    """За какой день сейчас принимается отчёт."""
    moment = moment or timezone.localtime()
    if moment.hour < constants.DAY_DEADLINE_HOUR:
        return moment.date() - timedelta(days=1)
    return moment.date()
