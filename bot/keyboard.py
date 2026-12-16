"""Клавиатуры VK. Вёрстка кнопок — здесь, логика — в сценариях.

Правило: где есть «Назад», рядом всегда есть «Главное меню».
"""

from vk_api.keyboard import VkKeyboard, VkKeyboardColor

from bot import constants, texts


def _back_row(keyboard: VkKeyboard) -> None:
    """Пара кнопок навигации: «Назад» + «Главное меню»."""
    keyboard.add_button(texts.BTN_BACK, color=VkKeyboardColor.SECONDARY)
    keyboard.add_button(texts.BTN_MAIN_MENU, color=VkKeyboardColor.SECONDARY)


def _confirm_keyboard(title: str) -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(title, color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def consent_keyboard() -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_CONSENT_YES, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_CONSENT_NO, color=VkKeyboardColor.SECONDARY)
    return keyboard


def back_keyboard() -> VkKeyboard:
    """Клавиатура вложенных экранов: «Назад» и «Главное меню»."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    _back_row(keyboard)
    return keyboard


def report_keyboard() -> VkKeyboard:
    """Экран «Отметиться»: статус дня + навигация."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_DAY_DONE, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_DAY_CHILL, color=VkKeyboardColor.NEGATIVE)
    keyboard.add_line()
    keyboard.add_button(texts.BTN_DAY_SICK, color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def done_keyboard() -> VkKeyboard:
    """Экран «День выполнен»: отправить + навигация."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_FINISH, color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def chill_keyboard() -> VkKeyboard:
    return _confirm_keyboard(texts.BTN_CONFIRM)


def sick_keyboard() -> VkKeyboard:
    return _confirm_keyboard(texts.BTN_SICK_NOTIFIED)


def pause_keyboard() -> VkKeyboard:
    return _confirm_keyboard(texts.BTN_CONFIRM)


def cancel_pause_keyboard() -> VkKeyboard:
    return _confirm_keyboard(texts.BTN_RETURN)


def activity_keyboard(*, self_available: bool) -> VkKeyboard:
    """Экран «Активность»: Буст и Встреча сверху, День для себя отдельным рядом."""
    keyboard = VkKeyboard(one_time=False, inline=False)

    keyboard.add_button(texts.BTN_ACT_BOOST, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_ACT_MEETING, color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()

    keyboard.add_button(
        texts.BTN_ACT_SELF,
        color=VkKeyboardColor.POSITIVE if self_available else VkKeyboardColor.SECONDARY,
    )
    keyboard.add_line()

    _back_row(keyboard)
    return keyboard


def calendar_weeks_keyboard(weeks: list[tuple[int, int, int]]) -> VkKeyboard:
    """Недели сезона: (номер, первый день, последний день)."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    for n, a, b in weeks:
        keyboard.add_button(
            texts.BTN_WEEK.format(n=n, a=a, b=b),
            color=VkKeyboardColor.PRIMARY,
        )
        keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def calendar_days_keyboard(days: list[tuple[int, bool, bool]]) -> VkKeyboard:
    """Дни недели: (число, доступен, редактируемый). 4 кнопки в ряд.

    Недоступные — серые; вчера и сегодня (редактируемые) — зелёные; остальные — синие.
    """
    keyboard = VkKeyboard(one_time=False, inline=False)
    for i, (day, enabled, editable) in enumerate(days):
        if i and i % 4 == 0:
            keyboard.add_line()
        if not enabled:
            color = VkKeyboardColor.SECONDARY
        elif editable:
            color = VkKeyboardColor.POSITIVE
        else:
            color = VkKeyboardColor.PRIMARY
        keyboard.add_button(f"{day:02d}", color=color)
    keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def calendar_day_keyboard(*, editable: bool) -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    if editable:
        keyboard.add_button(texts.BTN_CALENDAR_EDIT, color=VkKeyboardColor.POSITIVE)
        keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def main_menu_keyboard(
    *,
    goals_open: bool,
    has_goals: bool,
    is_paused: bool = False,
    pause_months: int = 0,
    return_open: bool = False,
) -> VkKeyboard:
    """Главное меню.

    goals_open — открыто окно целей (29–04);
    has_goals  — цели на сезон заданы;
    is_paused  — участник на паузе: отметки недоступны, можно только отменить.
    """
    keyboard = VkKeyboard(one_time=False, inline=False)

    active_color = VkKeyboardColor.POSITIVE if has_goals and not is_paused else VkKeyboardColor.SECONDARY

    keyboard.add_button(texts.BTN_REPORT, color=active_color)
    keyboard.add_button(texts.BTN_ACTIVITY, color=active_color)
    keyboard.add_line()

    if is_paused:
        if pause_months >= constants.MAX_PAUSE_MONTHS:
            if return_open:
                keyboard.add_button(texts.BTN_CONSENT_YES, color=VkKeyboardColor.POSITIVE)
                if pause_months == constants.MAX_PAUSE_MONTHS:
                    keyboard.add_button(texts.BTN_PAUSE, color=VkKeyboardColor.SECONDARY)
                keyboard.add_line()
        elif goals_open:
            keyboard.add_button(texts.BTN_CANCEL_PAUSE, color=VkKeyboardColor.PRIMARY)
            keyboard.add_line()
    elif goals_open:
        goals_title = texts.BTN_GOALS_EDIT if has_goals else texts.BTN_GOALS
        keyboard.add_button(goals_title, color=VkKeyboardColor.PRIMARY)
        keyboard.add_button(texts.BTN_PAUSE, color=VkKeyboardColor.SECONDARY)
        keyboard.add_line()

    keyboard.add_button(texts.BTN_CALENDAR, color=VkKeyboardColor.PRIMARY)
    keyboard.add_button(texts.BTN_INFO, color=VkKeyboardColor.PRIMARY)
    return keyboard
