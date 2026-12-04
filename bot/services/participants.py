"""Профили участников: получение из VK и обновление служебных полей."""

import logging

from django.utils import timezone

from bot.models import Participant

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
