"""Экран «Отметиться»: выбор статуса дня.

Сохранение «День выполнен» — шаг 10, Chill и Больничный — шаг 11.
Здесь экран, навигация и запрет повторной отметки за день.
"""

import logging
from dataclasses import dataclass
from datetime import date

from bot import texts
from bot.flows.common import set_state
from bot.keyboard import report_keyboard
from bot.models import DayMark, ParticipantPeriod, Period
from bot.services.clock import reporting_date
from bot.services.periods import current_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")

STATUS_BUTTONS = {texts.BTN_DAY_DONE, texts.BTN_DAY_CHILL, texts.BTN_DAY_SICK}


@dataclass(frozen=True)
class ReportContext:
    period: Period | None
    participation: ParticipantPeriod | None
    day: date
    mark: DayMark | None


def get_context(participant, day: date | None = None) -> ReportContext:
    day = day or reporting_date()
    period = current_period(day)

    if period is None:
        return ReportContext(period=None, participation=None, day=day, mark=None)

    participation = ParticipantPeriod.objects.filter(
        participant=participant,
        period=period,
    ).first()

    if participation is None:
        return ReportContext(period=period, participation=None, day=day, mark=None)

    mark = DayMark.objects.filter(participant_period=participation, date=day).first()
    return ReportContext(period=period, participation=participation, day=day, mark=mark)


def show_report_menu(vk, participant) -> None:
    context = get_context(participant)

    if context.period is None:
        send_message(vk, participant.vk_id, texts.REPORT_NO_SEASON)
        return

    if context.participation is None or not context.participation.has_goals:
        send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        return

    if context.mark is not None:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_ALREADY.format(
                date=f"{context.day:%d.%m.%Y}",
                status=context.mark.get_status_display(),
            ),
            keyboard=report_keyboard(),
        )
        return

    set_state(participant, DialogState.REPORT_MENU)
    send_message(
        vk,
        participant.vk_id,
        texts.REPORT_ASK,
        keyboard=report_keyboard(),
    )


def handle_report_menu(vk, participant, text: str) -> None:
    if text not in STATUS_BUTTONS:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    # Повторная проверка: день мог быть закрыт, пока пользователь думал.
    context = get_context(participant)
    if context.mark is not None:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_ALREADY.format(
                date=f"{context.day:%d.%m.%Y}",
                status=context.mark.get_status_display(),
            ),
            keyboard=report_keyboard(),
        )
        return

    logger.info("Выбран статус дня: vk_id=%s status=%r", participant.vk_id, text)
    send_message(vk, participant.vk_id, texts.COMING_SOON.format(title=text))
