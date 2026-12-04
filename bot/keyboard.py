"""Клавиатуры VK. Вёрстка кнопок — здесь, логика — в сценариях."""

from vk_api.keyboard import VkKeyboard, VkKeyboardColor

from bot import texts


def consent_keyboard() -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_CONSENT_YES, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_CONSENT_NO, color=VkKeyboardColor.SECONDARY)
    return keyboard


def back_keyboard() -> VkKeyboard:
    """Клавиатура вложенных экранов: только «Назад»."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_BACK, color=VkKeyboardColor.SECONDARY)
    return keyboard


def report_keyboard() -> VkKeyboard:
    """Экран «Отметиться»: статус дня + назад."""
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_DAY_DONE, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_DAY_CHILL, color=VkKeyboardColor.NEGATIVE)
    keyboard.add_line()
    keyboard.add_button(texts.BTN_DAY_SICK, color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()
    keyboard.add_button(texts.BTN_BACK, color=VkKeyboardColor.SECONDARY)
    return keyboard


def chill_keyboard() -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_CONFIRM, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_BACK, color=VkKeyboardColor.SECONDARY)
    return keyboard


def sick_keyboard() -> VkKeyboard:
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button(texts.BTN_SICK_NOTIFIED, color=VkKeyboardColor.POSITIVE)
    keyboard.add_button(texts.BTN_BACK, color=VkKeyboardColor.SECONDARY)
    return keyboard


def main_menu_keyboard(*, goals_open: bool, has_goals: bool) -> VkKeyboard:
    """Главное меню.

    goals_open — сейчас открыто окно целей (29–04);
    has_goals  — цели на сезон уже заданы.

    Неактивные кнопки остаются на месте, но серые: нажатие обрабатывается
    сценарием и отвечает «появится в следующей версии».
    """
    keyboard = VkKeyboard(one_time=False, inline=False)

    keyboard.add_button(
        texts.BTN_REPORT,
        color=VkKeyboardColor.POSITIVE if has_goals else VkKeyboardColor.SECONDARY,
    )
    keyboard.add_button(texts.BTN_ACTIVITY, color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    goals_title = texts.BTN_GOALS_EDIT if has_goals else texts.BTN_GOALS
    keyboard.add_button(
        goals_title,
        color=VkKeyboardColor.PRIMARY if goals_open else VkKeyboardColor.SECONDARY,
    )
    keyboard.add_button(texts.BTN_PAUSE, color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    keyboard.add_button(texts.BTN_CALENDAR, color=VkKeyboardColor.SECONDARY)
    keyboard.add_button(texts.BTN_INFO, color=VkKeyboardColor.PRIMARY)
    return keyboard
