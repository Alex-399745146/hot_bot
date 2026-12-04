"""Согласие на участие и вход в сезон."""

import logging

from bot import texts
from bot.flows.common import set_state
from bot.flows.menu import show_menu
from bot.keyboard import consent_keyboard
from bot.services.participants import give_consent, start_participation
from bot.services.periods import join_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")


def show_consent(vk, participant) -> None:
    set_state(participant, DialogState.CONSENT)
    send_message(vk, participant.vk_id, texts.CONSENT, keyboard=consent_keyboard())


def handle_consent(vk, participant, text: str) -> None:
    if text == texts.BTN_CONSENT_NO:
        set_state(participant, DialogState.IDLE)
        send_message(vk, participant.vk_id, texts.CONSENT_LATER)
        return

    if text == texts.BTN_CONSENT_YES:
        join_season(vk, participant)
        return

    # Любой другой текст на экране согласия — показать согласие ещё раз.
    show_consent(vk, participant)


def join_season(vk, participant) -> None:
    """Согласие → участие в сезоне → главное меню."""
    period = join_period()

    if period is None:
        logger.warning("Нет сезона для вступления: vk_id=%s", participant.vk_id)
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    give_consent(participant)
    _, created = start_participation(participant, period)

    logger.info(
        "Вход в сезон: vk_id=%s period=%s created=%s",
        participant.vk_id,
        period.label,
        created,
    )

    welcome = texts.CONSENT_DONE.format(
        period=period.label,
        goals_to=f"{period.goals_to:%d.%m.%Y}",
    )
    show_menu(vk, participant, prefix=welcome)
