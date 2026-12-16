"""Закрытие дней: Chill для пропусков, Пауза для тех, кто не начал сезон.

Правила (по решениям заказчика):

- Постановка целей = заявление «я участвую». Нет целей — человек на паузе.
- Цели поставлены до 5-го числа: прошедшие дни без отметок → Chill
  (так заполняются «дыры» за 01…(N−1)).
- Цели не поставлены к 5-му: все дни рабочего периода → Пауза.
- Если цели всё-таки появились позже (правка организатора), Пауза снимается,
  а прошедшие дни закрываются как Chill.
- День D закрыт, когда наступило D+1 01:00 МСК, то есть ``reporting_date() > D``.
"""

import logging
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from bot import constants
from bot.models import DayMark, ParticipantPeriod, Period
from bot.services.clock import reporting_date
from bot.services.periods import current_period

logger = logging.getLogger("bot")


def day_deadline(day: date) -> datetime:
    """Момент, когда день окончательно закрывается: day + 1 в 01:00 МСК."""
    naive = datetime.combine(day + timedelta(days=1), time(hour=constants.DAY_DEADLINE_HOUR))
    return timezone.make_aware(naive, timezone.get_current_timezone())


def close_days(today: date | None = None) -> int:
    """Привести дни всех участий в актуальное состояние. Идемпотентно."""
    today = today or reporting_date()
    created_total = 0

    participations = ParticipantPeriod.objects.select_related("period").filter(
        status=ParticipantPeriod.Status.PARTICIPATING,
    )

    apply_three_pause_rule(today)

    for participation in participations:
        created_total += close_participation(participation, today)

    return created_total


def close_participation(participation: ParticipantPeriod, today: date | None = None) -> int:
    """Закрыть дни одного участия. Возвращает количество созданных отметок."""
    today = today or reporting_date()
    period = participation.period

    if not participation.has_goals:
        # Решение ещё не принято — окно целей идёт, пауза не ставится.
        if today <= period.goals_to:
            return 0
        _auto_pause(participation)
        return _fill_paused(participation)

    # Цели есть: человек участвует, пауза больше не нужна.
    removed, _ = participation.day_marks.filter(status=constants.DAY_PAUSED).delete()
    if removed:
        logger.info(
            "Снята пауза: vk_id=%s period=%s дней=%s",
            participation.participant.vk_id,
            period.label,
            removed,
        )

    return _fill_chill(participation, today)


def apply_three_pause_rule(today: date | None = None) -> int:
    """Правило трёх пауз: с 4-го числа не вернувшийся получает статус X.

    Смотрим прошлый сезон: если участник был на паузе 3+ месяца подряд и в новом
    сезоне не выбрал «Участвую» — исключаем (X), все дни сезона — «Пауза».
    Явная 4-я пауза (с предупреждением) остаётся паузой.
    """
    today = today or reporting_date()
    period = current_period(today)
    if period is None:
        return 0

    if today < period.starts_on + timedelta(days=3):
        return 0

    previous = Period.objects.filter(ends_on__lt=period.starts_on).order_by("-ends_on").first()
    if previous is None:
        return 0

    candidates = ParticipantPeriod.objects.filter(
        period=previous,
        status=ParticipantPeriod.Status.PAUSED,
        pause_months__gte=constants.MAX_PAUSE_MONTHS,
    ).select_related("participant")

    excluded = 0
    for old in candidates:
        current = ParticipantPeriod.objects.filter(
            participant=old.participant,
            period=period,
        ).first()

        if current is None:
            current = ParticipantPeriod.objects.create(
                participant=old.participant,
                period=period,
                status=ParticipantPeriod.Status.EXCLUDED,
                pause_months=old.pause_months,
            )
        elif current.status == ParticipantPeriod.Status.PARTICIPATING:
            continue  # вернулся в сезон
        elif current.status == ParticipantPeriod.Status.EXCLUDED:
            continue
        elif (
            current.status == ParticipantPeriod.Status.PAUSED
            and current.pause_months > constants.MAX_PAUSE_MONTHS
        ):
            continue  # явно подтвердил 4-ю паузу, предупреждён
        else:
            current.status = ParticipantPeriod.Status.EXCLUDED
            current.save(update_fields=("status",))

        _fill_paused(current)
        excluded += 1
        logger.info(
            "Статус X: vk_id=%s период=%s",
            old.participant.vk_id,
            period.label,
        )

    return excluded


def _auto_pause(participation: ParticipantPeriod) -> None:
    """Пятое число, цели так и не поставлены: перевести участие в паузу.

    Идемпотентно: счётчик месяцев растёт только при смене статуса,
    поэтому повторные запуски close_days ничего не меняют.
    """
    if participation.status == ParticipantPeriod.Status.PAUSED:
        return

    participation.status = ParticipantPeriod.Status.PAUSED
    participation.pause_months += 1
    participation.save(update_fields=("status", "pause_months"))

    logger.info(
        "Авто-пауза: vk_id=%s период=%s месяцев=%s",
        participation.participant.vk_id,
        participation.period.label,
        participation.pause_months,
    )


def _fill_chill(participation: ParticipantPeriod, today: date) -> int:
    """Проставить Chill за прошедшие дни без отметок."""
    period = participation.period
    last_closed = min(period.ends_on, today - timedelta(days=1))

    if last_closed < period.starts_on:
        return 0

    existing = set(
        participation.day_marks.filter(
            date__range=(period.starts_on, last_closed),
        ).values_list("date", flat=True)
    )

    missing = []
    day = period.starts_on
    while day <= last_closed:
        if day not in existing:
            missing.append(
                DayMark(
                    participant_period=participation,
                    date=day,
                    status=constants.DAY_CHILL,
                    source=DayMark.Source.BOT,
                    marked_at=day_deadline(day),
                )
            )
        day += timedelta(days=1)

    if missing:
        # ignore_conflicts: гонка с отметкой, пришедшей в тот же момент.
        DayMark.objects.bulk_create(missing, ignore_conflicts=True)
        logger.info(
            "Авто-chill: vk_id=%s period=%s дней=%s",
            participation.participant.vk_id,
            period.label,
            len(missing),
        )

    return len(missing)


def _fill_paused(participation: ParticipantPeriod) -> int:
    """Поставить Паузу на весь рабочий период (где ещё нет отметок)."""
    period = participation.period

    existing = set(
        participation.day_marks.filter(date__range=(period.starts_on, period.ends_on)).values_list(
            "date", flat=True
        )
    )

    now = timezone.now()
    missing = []
    day = period.starts_on
    while day <= period.ends_on:
        if day not in existing:
            missing.append(
                DayMark(
                    participant_period=participation,
                    date=day,
                    status=constants.DAY_PAUSED,
                    source=DayMark.Source.BOT,
                    marked_at=now,
                )
            )
        day += timedelta(days=1)

    if missing:
        DayMark.objects.bulk_create(missing, ignore_conflicts=True)
        logger.info(
            "Пауза на сезон: vk_id=%s period=%s дней=%s",
            participation.participant.vk_id,
            period.label,
            len(missing),
        )

    return len(missing)
