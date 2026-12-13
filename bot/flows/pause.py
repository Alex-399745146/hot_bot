"""Экраны паузы: подтверждение и отмена."""

import logging

from django.utils import timezone

from bot import texts
from bot.flows.common import set_state
from bot.keyboard import cancel_pause_keyboard, pause_keyboard
from bot.services.participants import start_participation
from bot.services.pause import cancel_pause, start_pause
from bot.services.periods import join_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")


def _context(participant):
    period = join_period()
    if period is None:
        return None, None, False

    participation, _ = start_participation(participant, period)
    today = timezone.localdate()
    goals_open = period.goals_from <= today <= period.goals_to
    return period, participation, goals_open


def show_pause_confirm(vk, participant) -> None:
    period, participation, goals_open = _context(participant)

    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    if participation.status == participation.Status.PAUSED:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return

    if not goals_open:
        send_message(
            vk,
            participant.vk_id,
            texts.GOALS_CLOSED.format(
                goals_from=f"{period.goals_from:%d.%m}",
                goals_to=f"{period.goals_to:%d.%m}",
            ),
        )
        return

    if participation.pause_months >= 3:
        send_message(vk, participant.vk_id, texts.PAUSE_MAX_NOTICE)
        return

    set_state(participant, DialogState.PAUSE_MENU)
    send_message(
        vk,
        participant.vk_id,
        texts.PAUSE_CONFIRM.format(number=participation.pause_months + 1),
        keyboard=pause_keyboard(),
    )


def handle_pause_confirm(vk, participant, text: str) -> None:
    if text != texts.BTN_CONFIRM:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    period, participation, goals_open = _context(participant)

    if period is None or participation is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    if not goals_open:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return

    start_pause(participation)
    _finish(vk, participant, texts.PAUSE_DONE.format(period=period.label))


def show_cancel_confirm(vk, participant) -> None:
    period, participation, goals_open = _context(participant)

    if period is None or participation is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    if participation.status != participation.Status.PAUSED:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    if not goals_open:
        send_message(
            vk,
            participant.vk_id,
            texts.GOALS_CLOSED.format(
                goals_from=f"{period.goals_from:%d.%m}",
                goals_to=f"{period.goals_to:%d.%m}",
            ),
        )
        return

    set_state(participant, DialogState.PAUSE_CANCEL)
    send_message(
        vk,
        participant.vk_id,
        texts.PAUSE_CANCEL_CONFIRM,
        keyboard=cancel_pause_keyboard(),
    )


def handle_cancel_confirm(vk, participant, text: str) -> None:
    if text != texts.BTN_RETURN:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    period, participation, _ = _context(participant)

    if period is None or participation is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    if participation.status != participation.Status.PAUSED:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    cancel_pause(participation)
    _finish(vk, participant, texts.PAUSE_CANCELLED.format(period=period.label))


def _finish(vk, participant, prefix: str) -> None:
    from bot.flows.menu import show_menu

    show_menu(vk, participant, prefix=prefix)
