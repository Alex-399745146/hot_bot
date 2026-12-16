"""Экраны паузы: подтверждение и отмена."""

import logging

from django.utils import timezone

from bot import texts
from bot.flows.common import set_state
from bot.keyboard import cancel_pause_keyboard, pause_keyboard
from bot.services.participants import start_participation
from bot import constants
from bot.services.pause import cancel_pause, return_to_season, start_pause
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

    if participation.status == participation.Status.EXCLUDED:
        send_message(vk, participant.vk_id, texts.EXCLUDED_NOTICE.format(period=period.label))
        return

    if (
        participation.status == participation.Status.PAUSED
        and participation.pause_months != constants.MAX_PAUSE_MONTHS
    ):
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

    set_state(participant, DialogState.PAUSE_MENU)
    if participation.pause_months >= constants.MAX_PAUSE_MONTHS:
        text = texts.PAUSE_CONFIRM_OVER.format(number=participation.pause_months + 1)
    else:
        text = texts.PAUSE_CONFIRM.format(number=participation.pause_months + 1)

    send_message(vk, participant.vk_id, text, keyboard=pause_keyboard())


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

    if participation.pause_months > constants.MAX_PAUSE_MONTHS:
        done = texts.PAUSE_DONE_OVER.format(period=period.label, number=participation.pause_months)
    else:
        done = texts.PAUSE_DONE.format(period=period.label)

    _finish(vk, participant, done)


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


def handle_return_from_pause(vk, participant) -> None:
    """«Участвую» после трёх пауз: вернуть в сезон (окно 29–01)."""
    period, participation, _ = _context(participant)

    if period is None or participation is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    today = timezone.localdate()
    return_open = period.goals_from <= today <= period.starts_on

    if (
        participation.status != participation.Status.PAUSED
        or participation.pause_months < constants.MAX_PAUSE_MONTHS
        or not return_open
    ):
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    return_to_season(participation)
    _finish(
        vk,
        participant,
        texts.PAUSE_RETURNED.format(
            period=period.label,
            goals_to=f"{period.goals_to:%d.%m}",
        ),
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
