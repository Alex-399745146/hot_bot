"""Постановка и изменение целей сезона.

Физ. активность не спрашиваем: она есть всегда (constants.PHYSICAL_GOAL_TEXT).
Пользователь вводит две цели по очереди: привычка и отказ.
"""

import logging

from django.utils import timezone

from bot import constants, texts
from bot.flows.common import clear_payload, set_state, update_payload
from bot.keyboard import back_keyboard
from bot.models import ParticipantPeriod
from bot.services.participants import start_participation
from bot.services.periods import join_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")


def start_goals(vk, participant) -> None:
    """Начать сценарий: спросить первую цель."""
    period = join_period()

    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    participation, _ = start_participation(participant, period)

    if participation.status == ParticipantPeriod.Status.EXCLUDED:
        send_message(vk, participant.vk_id, texts.EXCLUDED_NOTICE.format(period=period.label))
        return

    set_state(participant, DialogState.GOAL_HABIT)
    update_payload(participant, goal_habit="")

    send_message(
        vk,
        participant.vk_id,
        texts.GOALS_INTRO,
        keyboard=back_keyboard(),
    )
    send_message(
        vk,
        participant.vk_id,
        texts.GOAL_ASK_HABIT,
        keyboard=back_keyboard(),
    )


def handle_goal_habit(vk, participant, text: str) -> None:
    value = _clean(text)

    if not _valid(vk, participant, value):
        return

    update_payload(participant, goal_habit=value)
    set_state(participant, DialogState.GOAL_QUIT)

    send_message(
        vk,
        participant.vk_id,
        texts.GOAL_ASK_QUIT,
        keyboard=back_keyboard(),
    )


def handle_goal_quit(vk, participant, text: str) -> None:
    value = _clean(text)

    if not _valid(vk, participant, value):
        return

    habit = (participant.dialog_payload or {}).get("goal_habit", "")
    if not habit:
        # Черновик потерялся (например, бот перезапускался) — начинаем заново.
        start_goals(vk, participant)
        return

    period = join_period()
    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    participation, _ = start_participation(participant, period)

    if participation.status == ParticipantPeriod.Status.EXCLUDED:
        send_message(vk, participant.vk_id, texts.EXCLUDED_NOTICE.format(period=period.label))
        return

    participation.goal_habit = habit
    participation.goal_quit = value
    participation.goals_set_at = timezone.now()
    # Участвует — серия пауз подряд прервана.
    participation.pause_months = 0
    participation.save(update_fields=("goal_habit", "goal_quit", "goals_set_at", "pause_months"))

    # Постановка целей = участие: снимаем Паузу и закрываем пропущенные дни.
    from bot.services.closing import close_participation

    close_participation(participation)

    logger.info(
        "Цели сохранены: vk_id=%s period=%s habit=%r quit=%r",
        participant.vk_id,
        period.label,
        habit,
        value,
    )

    clear_payload(participant)

    # Локальный импорт, чтобы не было циклической зависимости flows/menu ↔ flows/goals.
    from bot.flows.menu import show_menu

    show_menu(
        vk,
        participant,
        prefix=texts.GOALS_SAVED.format(goals_to=f"{period.goals_to:%d.%m}"),
    )


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _valid(vk, participant, value: str) -> bool:
    if not value:
        send_message(vk, participant.vk_id, texts.GOAL_EMPTY, keyboard=back_keyboard())
        return False

    if len(value) > constants.MAX_GOAL_LENGTH:
        send_message(
            vk,
            participant.vk_id,
            texts.GOAL_TOO_LONG.format(limit=constants.MAX_GOAL_LENGTH),
            keyboard=back_keyboard(),
        )
        return False

    return True
