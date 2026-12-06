"""Закрытие дней: если отметки нет, день становится Chill.

День D закрыт, когда наступил день D+1 01:00 МСК. Это ровно условие
``reporting_date() > D`` (см. bot/services/clock.py).

Правила:
- закрываем только дни, где истёк срок (не сегодняшний и не будущие);
- отметки организатора и любые существующие статусы не трогаем;
- если цели поставлены не 1-го числа, дни до постановки целей остаются
  без отметок и автоматически становятся Chill — отдельная логика не нужна;
- участники без целей не закрываются: они ещё не участвуют в сезоне.
"""

import logging
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from bot import constants
from bot.models import DayMark, ParticipantPeriod
from bot.services.clock import reporting_date

logger = logging.getLogger("bot")


def day_deadline(day: date) -> datetime:
    """Момент, когда день окончательно закрывается: day + 1 в 01:00 МСК."""
    naive = datetime.combine(day + timedelta(days=1), time(hour=constants.DAY_DEADLINE_HOUR))
    return timezone.make_aware(naive, timezone.get_current_timezone())


def close_days(today: date | None = None) -> int:
    """Проставить Chill за все просроченные дни. Идемпотентно.

    Возвращает количество созданных отметок.
    """
    today = today or reporting_date()
    last_closed = today - timedelta(days=1)
    created_total = 0

    participations = ParticipantPeriod.objects.select_related("period").filter(
        status=ParticipantPeriod.Status.PARTICIPATING,
        goals_set_at__isnull=False,
    )

    for participation in participations:
        period = participation.period
        start = period.starts_on
        end = min(period.ends_on, last_closed)

        if end < start:
            continue

        existing = set(
            DayMark.objects.filter(
                participant_period=participation,
                date__range=(start, end),
            ).values_list("date", flat=True)
        )

        missing = []
        day = start
        while day <= end:
            if day not in existing:
                missing.append(
                    DayMark(
                        participant_period=participation,
                        date=day,
                        status=DayMark.Status.CHILL,
                        source=DayMark.Source.BOT,
                        marked_at=day_deadline(day),
                    )
                )
            day += timedelta(days=1)

        if missing:
            # ignore_conflicts: гонка с отметкой, пришедшей в тот же момент.
            DayMark.objects.bulk_create(missing, ignore_conflicts=True)
            created_total += len(missing)
            logger.info(
                "Авто-chill: vk_id=%s period=%s дней=%s",
                participation.participant.vk_id,
                period.label,
                len(missing),
            )

    return created_total
