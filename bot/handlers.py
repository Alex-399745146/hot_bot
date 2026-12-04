"""Обработка входящих сообщений.

Шаг 4: каркас. Настоящие сценарии появятся на шагах 5–10,
диспетчер по participant.dialog_state подключим там же.
"""

import logging

from bot.vk import send_message

logger = logging.getLogger("bot")

HELLO = (
    "Привет, {name}! Я на связи.\n"
    "Следующий шаг — главное меню и постановка целей."
)


def handle_message(vk, participant, message: dict) -> None:
    text = (message.get("text") or "").strip()

    logger.debug(
        "Обработка: vk_id=%s state=%r text=%r attachments=%s",
        participant.vk_id,
        participant.dialog_state,
        text,
        [item.get("type") for item in message.get("attachments", [])],
    )

    if not text and not message.get("attachments"):
        text = "/start"

    if text.lower() in {"/start", "начать", "начать общение"}:
        logger.debug("Ветка: /start")
        send_message(vk, participant.vk_id, HELLO.format(name=participant.first_name or "друг"))
        return

    if text.lower() in {"/help", "помощь"}:
        logger.debug("Ветка: /help")
        send_message(vk, participant.vk_id, "Инструкция появится на шаге 14.")
        return

    logger.debug("Ветка: эхо")
    send_message(vk, participant.vk_id, f"Принял: «{text}». Пока я только проверяю связь.")
