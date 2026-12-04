"""Работа с периодами: расчёт границ, окно целей, автозаполнение."""

from datetime import date, timedelta

from django.utils import timezone

from bot import constants
from bot.models import Period


def month_shift(year: int, month: int, delta: int) -> tuple[int, int]:
    """Сдвиг года и месяца на delta месяцев."""
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def build_period(year: int, month: int) -> Period:
    """Собрать период в памяти, без сохранения в БД.

    Окно целей начинается на следующий день после конца предыдущего периода:
    для января это 29 декабря, для марта в невисокосный год — 1 марта.
    """
    prev_year, prev_month = month_shift(year, month, -1)
    prev_ends_on = date(prev_year, prev_month, constants.PERIOD_END_DAY)

    return Period(
        year=year,
        month=month,
        starts_on=date(year, month, constants.PERIOD_START_DAY),
        ends_on=date(year, month, constants.PERIOD_END_DAY),
        goals_from=prev_ends_on + timedelta(days=1),
        goals_to=date(year, month, constants.GOALS_WINDOW_END_DAY),
    )


def get_or_create_period(year: int, month: int) -> tuple[Period, bool]:
    period = Period.objects.filter(year=year, month=month).first()
    if period is not None:
        return period, False

    period = build_period(year, month)
    period.save()
    return period, True


def ensure_periods(today: date | None = None, months_ahead: int = 1) -> list[Period]:
    """Создать периоды на текущий месяц и несколько вперёд. Возвращает созданные."""
    today = today or timezone.localdate()
    created: list[Period] = []

    for delta in range(months_ahead + 1):
        year, month = month_shift(today.year, today.month, delta)
        period, was_created = get_or_create_period(year, month)
        if was_created:
            created.append(period)

    return created


def period_for_date(day: date) -> Period | None:
    return Period.objects.filter(starts_on__lte=day, ends_on__gte=day).first()


def current_period(today: date | None = None) -> Period | None:
    return period_for_date(today or timezone.localdate())


def goals_period(today: date | None = None) -> Period | None:
    """Период, в окно целей которого попадает дата (цели ставятся на будущий месяц)."""
    today = today or timezone.localdate()
    return Period.objects.filter(goals_from__lte=today, goals_to__gte=today).first()


def join_period(today: date | None = None) -> Period | None:
    """Сезон, в который вступает человек.

    В окне целей (29–04) это будущий сезон, иначе — текущий.
    """
    today = today or timezone.localdate()
    return goals_period(today) or current_period(today)


def next_goals_period(today: date | None = None) -> Period | None:
    """Ближайший сезон, окно целей которого ещё не началось."""
    today = today or timezone.localdate()
    return Period.objects.filter(goals_from__gt=today).order_by("goals_from").first()
