"""Активности: День для себя, Буст, Встреча.

Каждая активность — отдельная запись и 1 балл. Комментарий обязателен,
файл (один) — по желанию. «День для себя» не больше 4 раз за период.
"""

import logging

from django.db import transaction
from django.utils import timezone

from bot import constants, texts
from bot.flows.common import clear_payload, set_state, update_payload
from bot.flows.report import _download_photo
from bot.keyboard import activity_keyboard, back_keyboard
from bot.models import Activity, ActivityAttachment, ParticipantPeriod
from bot.services.clock import reporting_date
from bot.services.periods import current_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")

BUTTON_TO_KIND = {
    texts.BTN_ACT_BOOST: Activity.Kind.BOOST,
    texts.BTN_ACT_MEETING: Activity.Kind.MEETING,
    texts.BTN_ACT_SELF: Activity.Kind.SELF_DAY,
}

PROMPTS = {
    Activity.Kind.BOOST: texts.ACTIVITY_BOOST,
    Activity.Kind.MEETING: texts.ACTIVITY_MEETING,
    Activity.Kind.SELF_DAY: texts.ACTIVITY_SELF,
}


def _context(participant):
    day = reporting_date()
    period = current_period(day)
    if period is None:
        return None, None, day
    participation = ParticipantPeriod.objects.filter(
        participant=participant,
        period=period,
    ).first()
    return period, participation, day


def self_days_used(participation: ParticipantPeriod) -> int:
    return participation.activities.filter(kind=Activity.Kind.SELF_DAY).count()


def show_activity_menu(vk, participant) -> None:
    _, participation, _ = _context(participant)

    if participation is None or not participation.has_goals:
        send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        return

    if participation.status == ParticipantPeriod.Status.PAUSED:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return

    set_state(participant, DialogState.ACTIVITY_MENU)
    send_message(
        vk,
        participant.vk_id,
        texts.ACTIVITY_ASK,
        keyboard=activity_keyboard(
            self_available=self_days_used(participation) < constants.MAX_SELF_DAYS_PER_PERIOD
        ),
    )


def handle_activity_menu(vk, participant, text: str) -> None:
    kind = BUTTON_TO_KIND.get(text)
    if kind is None:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    _, participation, _ = _context(participant)
    if participation is None or not participation.has_goals:
        send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        return

    if participation.status == ParticipantPeriod.Status.PAUSED:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return

    if (
        kind == Activity.Kind.SELF_DAY
        and self_days_used(participation) >= constants.MAX_SELF_DAYS_PER_PERIOD
    ):
        send_message(vk, participant.vk_id, texts.ACTIVITY_SELF_LIMIT, keyboard=back_keyboard())
        return

    set_state(participant, DialogState.ACTIVITY_INPUT)
    update_payload(participant, activity_kind=str(kind))

    send_message(
        vk,
        participant.vk_id,
        PROMPTS[kind],
        keyboard=back_keyboard(),
    )


def handle_activity_input(vk, participant, message: dict) -> None:
    payload = participant.dialog_payload or {}
    kind = payload.get("activity_kind")
    if not kind:
        show_activity_menu(vk, participant)
        return

    text = (message.get("text") or "").strip()
    if not text:
        send_message(vk, participant.vk_id, texts.ACTIVITY_COMMENT_REQUIRED, keyboard=back_keyboard())
        return

    attachments = message.get("attachments") or []
    if len(attachments) > constants.MAX_ACTIVITY_ATTACHMENTS:
        send_message(vk, participant.vk_id, texts.ACTIVITY_ONE_FILE, keyboard=back_keyboard())
        return

    _, participation, day = _context(participant)
    if participation is None or not participation.has_goals:
        send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        return

    upload = None
    content = None
    if attachments:
        item = attachments[0]
        if item.get("type") not in {"photo", "video"}:
            send_message(vk, participant.vk_id, texts.REPORT_BAD_TYPE, keyboard=back_keyboard())
            return
        if item.get("type") == "photo":
            content = _download_photo(vk, participant, item.get("photo") or {})
            if content is None:
                return
        upload = item

    _save(participation, day, kind, text, upload, content)

    logger.info("Активность: vk_id=%s kind=%s date=%s", participant.vk_id, kind, day)

    clear_payload(participant)
    _finish(vk, participant)


def _save(participation, day, kind, comment, upload, content) -> Activity:
    from django.core.files.base import ContentFile

    with transaction.atomic():
        activity = Activity.objects.create(
            participant_period=participation,
            date=day,
            kind=kind,
            comment=comment,
        )
        if upload is not None:
            attachment = ActivityAttachment(
                activity=activity,
                kind=(
                    ActivityAttachment.Kind.PHOTO
                    if upload.get("type") == "photo"
                    else ActivityAttachment.Kind.VIDEO
                ),
                vk_attachment=_vk_string(upload),
            )
            if content is not None:
                attachment.file.save("photo.jpg", ContentFile(content), save=False)
            attachment.save()
        return activity


def _vk_string(item: dict) -> str:
    obj = item.get(item.get("type")) or {}
    base = f"{item.get('type')}{obj.get('owner_id')}_{obj.get('id')}"
    access_key = obj.get("access_key")
    return f"{base}_{access_key}" if access_key else base


def _finish(vk, participant) -> None:
    # Локальный импорт, чтобы не плодить циклы между flows.
    from bot.flows.menu import show_menu

    show_menu(vk, participant, prefix=texts.ACTIVITY_SAVED)
