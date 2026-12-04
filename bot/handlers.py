"""Сценарии диалога.

Шаг 5: согласие и вход в сезон.
Кнопки меню пока отвечают заглушкой — их логика появится на шагах 6–10.
"""

import logging

from django.utils import timezone

from bot import texts
from bot.keyboard import consent_keyboard, main_menu_keyboard
from bot.models import ParticipantPeriod
from bot.services.participants import give_consent, start_participation
from bot.services.periods import join_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")

MENU_BUTTONS = {
    texts.BTN_REPORT,
    texts.BTN_ACTIVITY,
    texts.BTN_GOALS,
    texts.BTN_GOALS_EDIT,
    texts.BTN_PAUSE,
    texts.BTN_CALENDAR,
    texts.BTN_INFO,
}


def handle_message(vk, participant, message: dict) -> None:
    text = (message.get("text") or "").strip()

    logger.debug(
        "Обработка: vk_id=%s state=%r text=%r attachments=%s",
        participant.vk_id,
        participant.dialog_state,
        text,
        [item.get("type") for item in message.get("attachments", [])],
    )

    # Пустое сообщение без вложений = нажали «Начать общение».
    if not text and not message.get("attachments"):
        text = texts.BTN_START

    # --- Согласие ---
    if not participant.is_consented:
        if text == texts.BTN_CONSENT_NO:
            send_message(vk, participant.vk_id, texts.CONSENT_LATER)
            return

        if text == texts.BTN_CONSENT_YES:
            _join_season(vk, participant)
            return

        send_message(vk, participant.vk_id, texts.CONSENT, keyboard=consent_keyboard())
        return

    # --- Дальше работает только согласившийся участник ---
    if text == texts.BTN_CONSENT_NO:
        send_message(vk, participant.vk_id, texts.CONSENT_LATER)
        return

    if text == texts.BTN_START:
        _show_menu(vk, participant)
        return

    if text in MENU_BUTTONS:
        send_message(vk, participant.vk_id, texts.COMING_SOON.format(title=text))
        return

    send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)


def _join_season(vk, participant) -> None:
    """Согласие → участие в сезоне → главное меню."""
    period = join_period()

    if period is None:
        logger.warning("Нет сезона для вступления: vk_id=%s", participant.vk_id)
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    give_consent(participant)
    _, created = start_participation(participant, period)

    participant.dialog_state = DialogState.IDLE
    participant.save(update_fields=("dialog_state", "updated_at"))

    logger.info(
        "Вход в сезон: vk_id=%s period=%s created=%s",
        participant.vk_id,
        period.label,
        created,
    )

    welcome = texts.CONSENT_DONE.format(
        period=period.label,
        goals_to=period.goals_to.strftime("%d.%m.%Y"),
    )
    _show_menu(vk, participant, prefix=welcome)


def _show_menu(vk, participant, prefix: str = "") -> None:
    period = join_period()

    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    # Согласившийся участник всегда должен иметь запись участия.
    start_participation(participant, period)

    has_goals = ParticipantPeriod.objects.filter(
        participant=participant,
        period=period,
        goals_set_at__isnull=False,
    ).exists()

    today = timezone.localdate()
    goals_open = period.goals_from <= today <= period.goals_to

    text = f"{prefix}\n\n{texts.MENU_TEXT}" if prefix else texts.MENU_TEXT
    send_message(
        vk,
        participant.vk_id,
        text,
        keyboard=main_menu_keyboard(goals_open=goals_open, has_goals=has_goals),
    )
