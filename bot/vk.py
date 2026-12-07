"""Обёртка над VK API: сессия, отправка сообщений."""

import logging
import random

import vk_api
from django.conf import settings

logger = logging.getLogger("bot")

API_VERSION = "5.199"


def build_vk() -> vk_api.VkApi:
    """Создать сессию VK. Бросает RuntimeError, если не заполнен .env."""
    if not settings.VK_GROUP_TOKEN:
        raise RuntimeError("Не задан VK_GROUP_TOKEN в .env")
    if not settings.VK_GROUP_ID:
        raise RuntimeError("Не задан VK_GROUP_ID в .env")

    return vk_api.VkApi(token=settings.VK_GROUP_TOKEN, api_version=API_VERSION)


def send_message(vk, user_id: int, text: str, keyboard=None) -> bool:
    """Отправить сообщение.

    Ошибка VK (flood control, пользователь запретил сообщения) не должна
    ронять сценарий: логируем и возвращаем False.
    """
    payload = {
        "user_id": user_id,
        "random_id": random.randint(1, 2**31 - 1),
        "message": text,
    }

    if keyboard is not None:
        payload["keyboard"] = keyboard.get_keyboard() if hasattr(keyboard, "get_keyboard") else keyboard

    try:
        vk.method("messages.send", payload)
    except vk_api.exceptions.ApiError as exc:
        logger.warning("VK не отправил сообщение vk_id=%s: %s", user_id, exc)
        return False
    except Exception:
        logger.exception("Ошибка отправки сообщения vk_id=%s", user_id)
        return False

    return True
