"""Главное меню: состояние экрана и обработка кнопок."""

import logging
from dataclasses import dataclass
from datetime import date

from django.conf import settings
from django.utils import timezone

from bot import texts
from bot.flows.common import reset_to_menu
from bot.flows.activity import show_activity_menu
from bot.flows.calendar import show_calendar
from bot.flows.goals import start_goals
from bot.flows.pause import handle_return_from_pause, show_cancel_confirm, show_pause_confirm
from bot.flows.info import show_instruction
from bot.flows.report import show_report_menu
from bot.keyboard import main_menu_keyboard
from bot.models import DayMark, ParticipantPeriod, Period
from bot.services.clock import reporting_date
from bot.services.participants import start_participation
from bot.services.periods import join_period, next_goals_period
from bot.vk import send_message

logger = logging.getLogger("bot")

# Кнопки главного меню: работают из любого состояния.
MENU_BUTTONS = {
    texts.BTN_REPORT,
    texts.BTN_ACTIVITY,
    texts.BTN_GOALS,
    texts.BTN_GOALS_EDIT,
    texts.BTN_PAUSE,
    texts.BTN_CANCEL_PAUSE,
    texts.BTN_CALENDAR,
    texts.BTN_INFO,
}


@dataclass(frozen=True)
class MenuContext:
    """Что нужно знать, чтобы нарисовать меню."""

    period: Period | None
    has_goals: bool
    goals_open: bool
    next_goals_from: date | None = None
    next_goals_to: date | None = None
    today_mark: DayMark | None = None
    is_paused: bool = False
    pause_months: int = 0
    return_open: bool = False

    def next_window(self) -> tuple[date, date]:
        """Ближайшее будущее окно целей; если данных нет — окно текущего сезона."""
        if self.next_goals_from and self.next_goals_to:
            return self.next_goals_from, self.next_goals_to
        return self.period.goals_from, self.period.goals_to


def get_context(participant, today: date | None = None) -> MenuContext:
    today = today or timezone.localdate()
    period = join_period(today)

    if period is None:
        return MenuContext(period=None, has_goals=False, goals_open=False)

    participation, _ = start_participation(participant, period)

    has_goals = ParticipantPeriod.objects.filter(
        participant=participant,
        period=period,
        goals_set_at__isnull=False,
    ).exists()

    goals_open = period.goals_from <= today <= period.goals_to
    if settings.FULL_MENU:
        # Отладочный режим: окно целей всегда «открыто».
        goals_open = True
    upcoming = next_goals_period(today)

    today_mark = DayMark.objects.filter(
        participant_period=participation,
        date=reporting_date(),
    ).first()

    is_paused = participation.status == ParticipantPeriod.Status.PAUSED
    return_open = period.goals_from <= today <= period.starts_on

    return MenuContext(
        period=period,
        has_goals=has_goals,
        goals_open=goals_open,
        next_goals_from=upcoming.goals_from if upcoming else None,
        next_goals_to=upcoming.goals_to if upcoming else None,
        today_mark=today_mark,
        is_paused=is_paused,
        pause_months=participation.pause_months,
        return_open=return_open,
    )


def show_menu(vk, participant, prefix: str = "") -> None:
    """Показать главное меню (или экран ожидания сезона)."""
    context = get_context(participant)

    if context.period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    if context.is_paused:
        body = texts.PAUSED_TEXT.format(period=context.period.label)
    elif context.today_mark is not None:
        body = texts.MENU_ALREADY_TODAY.format(status=context.today_mark.get_status_display())
    elif context.has_goals or context.goals_open:
        body = texts.MENU_TEXT
    else:
        goals_from, goals_to = context.next_window()
        body = texts.WAITING_SEASON.format(
            period=context.period.label,
            goals_from=f"{goals_from:%d.%m}",
            goals_to=f"{goals_to:%d.%m}",
        )

    text = f"{prefix}\n\n{body}" if prefix else body

    reset_to_menu(participant)
    send_message(
        vk,
        participant.vk_id,
        text,
        keyboard=main_menu_keyboard(
            goals_open=context.goals_open,
            has_goals=context.has_goals,
            is_paused=context.is_paused,
            pause_months=context.pause_months,
            return_open=context.return_open,
        ),
    )


def handle_menu(vk, participant, text: str) -> None:
    """Нажатия в главном меню."""
    context = get_context(participant)

    if text == texts.BTN_PAUSE:
        show_pause_confirm(vk, participant)
        return

    if text == texts.BTN_CONSENT_YES and context.is_paused:
        handle_return_from_pause(vk, participant)
        return

    if text in {texts.BTN_GOALS, texts.BTN_GOALS_EDIT} and context.is_paused:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return

    if text == texts.BTN_CANCEL_PAUSE:
        show_cancel_confirm(vk, participant)
        return

    if text in {texts.BTN_REPORT, texts.BTN_ACTIVITY} and context.is_paused:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return

    if text == texts.BTN_REPORT:
        if not context.has_goals:
            send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        else:
            show_report_menu(vk, participant)
        return

    if text in {texts.BTN_GOALS, texts.BTN_GOALS_EDIT}:
        if context.period and context.goals_open:
            start_goals(vk, participant)
        elif context.period:
            goals_from, goals_to = context.next_window()
            send_message(
                vk,
                participant.vk_id,
                texts.GOALS_CLOSED.format(
                    goals_from=f"{goals_from:%d.%m}",
                    goals_to=f"{goals_to:%d.%m}",
                ),
            )
        else:
            send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    if text == texts.BTN_INFO:
        show_instruction(vk, participant)
        return

    if text == texts.BTN_ACTIVITY:
        if not context.has_goals:
            send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        else:
            show_activity_menu(vk, participant)
        return

    if text == texts.BTN_CALENDAR:
        show_calendar(vk, participant)
        return

    send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
