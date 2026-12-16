"""Диспетчер входящих сообщений.

Маршрутизация: команда → состояние диалога → обработчик экрана.
Сценарии живут в bot/flows/, здесь только развилка.
"""

import logging

from bot import texts
from bot.flows.activity import handle_activity_input, handle_activity_menu, show_activity_menu
from bot.flows.calendar import (
    back_to_days,
    handle_calendar_days,
    handle_calendar_view,
    handle_calendar_weeks,
    show_calendar,
)
from bot.flows.consent import handle_consent, show_consent
from bot.flows.common import reset_to_menu
from bot.flows.goals import handle_goal_habit, handle_goal_quit
from bot.flows.info import handle_info, show_instruction
from bot.flows.menu import MENU_BUTTONS, handle_menu, show_menu
from bot.flows.pause import handle_cancel_confirm, handle_pause_confirm
from bot.flows.report import (
    handle_chill_confirm,
    handle_done_report,
    handle_report_menu,
    handle_sick_confirm,
    show_report_menu,
)
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")

START_TEXTS = {"/start", "начать", "начать общение"}
HELP_TEXTS = {"/help", "помощь"}

# Какое состояние → какой обработчик. Пока экран один; дальше добавятся
# GOAL_HABIT, REPORT_MENU и остальные.
MESSAGE_HANDLERS = {
    # Этим состояниям нужен весь объект сообщения (вложения), а не только текст.
    DialogState.REPORT_DONE: handle_done_report,
    DialogState.ACTIVITY_INPUT: handle_activity_input,
}

BACK_TARGETS = {
    DialogState.REPORT_CHILL: show_report_menu,
    DialogState.REPORT_SICK: show_report_menu,
    DialogState.ACTIVITY_INPUT: show_activity_menu,
    DialogState.CALENDAR_DAYS: show_calendar,
    DialogState.CALENDAR_VIEW: back_to_days,
}

HANDLERS = {
    DialogState.IDLE: handle_menu,
    DialogState.GOAL_HABIT: handle_goal_habit,
    DialogState.GOAL_QUIT: handle_goal_quit,
    DialogState.REPORT_MENU: handle_report_menu,
    DialogState.REPORT_CHILL: handle_chill_confirm,
    DialogState.REPORT_SICK: handle_sick_confirm,
    DialogState.INFO: handle_info,
    DialogState.ACTIVITY_MENU: handle_activity_menu,
    DialogState.PAUSE_MENU: handle_pause_confirm,
    DialogState.PAUSE_CANCEL: handle_cancel_confirm,
    DialogState.CALENDAR_WEEKS: handle_calendar_weeks,
    DialogState.CALENDAR_DAYS: handle_calendar_days,
    DialogState.CALENDAR_VIEW: handle_calendar_view,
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
    # Только в меню и на согласии: во время ввода текста пустое сообщение —
    # это пустой ответ, его должен обработать сценарий экрана.
    if (
        not text
        and not message.get("attachments")
        and participant.dialog_state in {DialogState.IDLE, DialogState.CONSENT}
    ):
        text = texts.BTN_START

    # Команды работают из любого состояния.
    if text.lower() in START_TEXTS:
        if participant.is_consented:
            show_menu(vk, participant)
        else:
            show_consent(vk, participant)
        return

    if text == texts.BTN_BACK:
        if not participant.is_consented:
            show_consent(vk, participant)
            return
        # «Назад» поднимается на один экран, а не всегда в меню.
        browser = BACK_TARGETS.get(participant.dialog_state, show_menu)
        browser(vk, participant)
        return

    if text == texts.BTN_MAIN_MENU:
        if participant.is_consented:
            show_menu(vk, participant)
        else:
            show_consent(vk, participant)
        return

    if text.lower() in HELP_TEXTS:
        if participant.is_consented:
            show_instruction(vk, participant)
        else:
            show_consent(vk, participant)
        return

    # Без согласия дальше не пускаем.
    if not participant.is_consented:
        handle_consent(vk, participant, text)
        return

    if participant.dialog_state in MESSAGE_HANDLERS:
        MESSAGE_HANDLERS[participant.dialog_state](vk, participant, message)
        return

    # Кнопка меню, нажатая на вложенном экране, возвращает в меню.
    if text in MENU_BUTTONS and participant.dialog_state != DialogState.IDLE:
        reset_to_menu(participant)
        handle_menu(vk, participant, text)
        return

    handler = HANDLERS.get(participant.dialog_state, handle_menu)
    handler(vk, participant, text)
