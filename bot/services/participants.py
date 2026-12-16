"""Профили участников: получение из VK и обновление служебных полей."""

import logging
from datetime import timedelta

from django.utils import timezone

from bot import constants
from bot.models import DayMark, Participant, ParticipantPeriod, Period

logger = logging.getLogger("bot")

PROFILE_FIELDS = "sex,photo_200,photo_id"


def fetch_profile(vk, vk_id: int) -> dict:
    try:
        users = vk.method("users.get", {"user_ids": vk_id, "fields": PROFILE_FIELDS})
    except Exception:
        logger.exception("Не удалось получить профиль VK %s", vk_id)
        return {}
    return users[0] if users else {}


def _full_name(first_name: str, last_name: str) -> str:
    return " ".join(part for part in (last_name, first_name) if part).strip()


def touch_participant(vk, vk_id: int) -> Participant:
    """Найти участника, создать при первом контакте и обновить last_seen_at."""
    participant = Participant.objects.filter(vk_id=vk_id).first()

    if participant is None:
        profile = fetch_profile(vk, vk_id)
        first_name = profile.get("first_name", "")
        last_name = profile.get("last_name", "")
        participant = Participant.objects.create(
            vk_id=vk_id,
            first_name=first_name,
            last_name=last_name,
            full_name=_full_name(first_name, last_name),
            sex=int(profile.get("sex", 0) or 0),
            photo_id=str(profile.get("photo_id", "") or ""),
            photo_url=profile.get("photo_200", "") or "",
        )
        logger.info("Новый участник vk_id=%s (%s)", vk_id, participant.full_name)

    participant.last_seen_at = timezone.now()
    participant.save(update_fields=("last_seen_at", "updated_at"))
    return participant


def give_consent(participant: Participant) -> Participant:
    """Зафиксировать согласие на обработку данных (один раз)."""
    if participant.consented_at is None:
        participant.consented_at = timezone.now()
        participant.save(update_fields=("consented_at", "updated_at"))
        logger.info("Согласие получено: vk_id=%s", participant.vk_id)
    return participant


def start_participation(participant: Participant, period: Period) -> tuple[ParticipantPeriod, bool]:
    """Завести участие в сезоне, если его ещё нет. Повторный вызов не дублирует.

    Если прошлый сезон был на паузе, статус паузы переносится:
    серия растёт на 1, кроме случая, когда уже набрано 3 — тогда сезон
    «под вопросом» (ждём «Участвую» с 29 по 1, иначе X 4-го).
    """
    participation, created = ParticipantPeriod.objects.get_or_create(
        participant=participant,
        period=period,
    )
    if not created:
        return participation, created

    previous = (
        ParticipantPeriod.objects.filter(
            participant=participant,
            period__ends_on__lt=period.starts_on,
        )
        .order_by("-period__ends_on")
        .first()
    )
    if previous is None or previous.status != ParticipantPeriod.Status.PAUSED:
        return participation, created

    participation.status = ParticipantPeriod.Status.PAUSED
    if previous.pause_months < constants.MAX_PAUSE_MONTHS:
        participation.pause_months = previous.pause_months + 1
    else:
        participation.pause_months = previous.pause_months
    participation.save(update_fields=("status", "pause_months"))

    # Дни сезона закрываем паузой сразу.
    now = timezone.now()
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

    return participation, created
