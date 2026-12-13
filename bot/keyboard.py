"""Клавиатуры VK. Вёрстка кнопок — здесь, логика — в сценариях.

Правило: где есть «Назад», рядом всегда есть «Главное меню».
"""

from vk_api.keyboard import VkKeyboard, VkKeyboardColor

from bot import texts


def _back_row(keyboard: VkKeyboard) -> None:
    """Пара кнопок навигации: «Назад» + «Главное меню»."""
    keyboard.add_button(texts.BTN_BACK, color=VkKeyboardColor.SECONDARY)
    keyboard.add_button(texts.BTN_MAIN_MENU, color=VkKeyboardColor.SECONDARY)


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


def done_keyboard() -> VkKeyboard:
    """Экран «День выполнен»: отправить + навигация."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_FINISH, color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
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


def chill_keyboard() -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_CONFIRM, color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    _back_row(keyboard)
    return keyboard


def sick_keyboard() -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_SICK_NOTIFIED, color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    _back_row(keyboard)
    return keyboard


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


def main_menu_keyboard(*, goals_open: bool, has_goals: bool) -> VkKeyboard:
    """Главное меню.

    goals_open — сейчас открыто окно целей (29–04);
    has_goals  — цели на сезон уже заданы.

    После 04 числа этаж целей и паузы скрывается целиком: остаются
    «Отметиться», «Активность», «Календарь», «Инструкция».
    Неактивные кнопки остаются на месте, но серые: нажатие обрабатывается
    сценарием и отвечает «появится в следующей версии».
    """
    keyboard = VkKeyboard(one_time=False, inline=False)

    keyboard.add_button(
        texts.BTN_REPORT,
        color=VkKeyboardColor.POSITIVE if has_goals else VkKeyboardColor.SECONDARY,
    )
    keyboard.add_button(
        texts.BTN_ACTIVITY,
        color=VkKeyboardColor.POSITIVE if has_goals else VkKeyboardColor.SECONDARY,
    )
    keyboard.add_line()

    if goals_open:
        goals_title = texts.BTN_GOALS_EDIT if has_goals else texts.BTN_GOALS
        keyboard.add_button(goals_title, color=VkKeyboardColor.PRIMARY)
        keyboard.add_button(texts.BTN_PAUSE, color=VkKeyboardColor.SECONDARY)
        keyboard.add_line()

    keyboard.add_button(texts.BTN_CALENDAR, color=VkKeyboardColor.SECONDARY)
    keyboard.add_button(texts.BTN_INFO, color=VkKeyboardColor.PRIMARY)
    return keyboard
