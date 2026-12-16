"""Пауза: оформление и отмена.

Правила:
- пауза оформляется в окне целей (29–04);
- все дни сезона закрываются статусом «Пауза» (0 баллов, в Chill не идут);
- пауза увеличивает счётчик месяцев подряд;
- отмена до 4-го возвращает в сезон, счётчик откатывается,
  прошедшие дни закрываются как Chill.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from bot import constants
from bot.models import DayMark, ParticipantPeriod
from bot.services.clock import reporting_date
from bot.services.closing import day_deadline

logger = logging.getLogger("bot")


def _drop_marks(participation: ParticipantPeriod) -> None:
    """Удалить отметки периода вместе с файлами вложений."""
    for mark in participation.day_marks.prefetch_related("attachments"):
        for attachment in mark.attachments.all():
            if attachment.file:
                attachment.file.delete(save=False)
        mark.delete()


def start_pause(participation: ParticipantPeriod) -> None:
    """Перевести участие в паузу и закрыть весь период статусом «Пауза»."""
    if participation.status == ParticipantPeriod.Status.PAUSED and (
        participation.pause_months != constants.MAX_PAUSE_MONTHS
    ):
        return

    with transaction.atomic():
        _drop_marks(participation)

        now = timezone.now()
        period = participation.period
        days = []
        day = period.starts_on
        while day <= period.ends_on:
            days.append(
                DayMark(
                    participant_period=participation,
                    date=day,
                    status=constants.DAY_PAUSED,
                    source=DayMark.Source.BOT,
                    marked_at=now,
                )
            )
            day += timedelta(days=1)

        DayMark.objects.bulk_create(days, ignore_conflicts=True)

        participation.status = ParticipantPeriod.Status.PAUSED
        participation.pause_months += 1
        participation.save(update_fields=("status", "pause_months"))

    logger.info(
        "Пауза оформлена: vk_id=%s период=%s месяцев=%s",
        participation.participant.vk_id,
        participation.period.label,
        participation.pause_months,
    )


def return_to_season(participation: ParticipantPeriod) -> None:
    """Вернуться в сезон («Участвую» после 3 пауз): статус участия, серия пауз — 0."""
    if participation.status != ParticipantPeriod.Status.PAUSED:
        return

    participation.status = ParticipantPeriod.Status.PARTICIPATING
    participation.pause_months = 0
    participation.save(update_fields=("status", "pause_months"))

    logger.info(
        "Возврат в сезон: vk_id=%s период=%s",
        participation.participant.vk_id,
        participation.period.label,
    )


def cancel_pause(participation: ParticipantPeriod) -> None:
    """Вернуть в сезон: снять паузу, откатить счётчик, прошедшие дни → Chill."""
    if participation.status != ParticipantPeriod.Status.PAUSED:
        return

    with transaction.atomic():
        _drop_marks(participation)

        participation.status = ParticipantPeriod.Status.PARTICIPATING
        # Участвует — серия пауз подряд прервана.
        participation.pause_months = 0
        participation.save(update_fields=("status", "pause_months"))

        period = participation.period
        yesterday = reporting_date() - timedelta(days=1)
        last_closed = min(period.ends_on, yesterday)

        days = []
        day = period.starts_on
        while day <= last_closed:
            days.append(
                DayMark(
                    participant_period=participation,
                    date=day,
                    status=constants.DAY_CHILL,
                    source=DayMark.Source.BOT,
                    marked_at=day_deadline(day),
                )
            )
            day += timedelta(days=1)

        DayMark.objects.bulk_create(days, ignore_conflicts=True)

    logger.info(
        "Пауза отменена: vk_id=%s период=%s месяцев=%s",
        participation.participant.vk_id,
        participation.period.label,
        participation.pause_months,
    )
