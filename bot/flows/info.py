"""Экран «Инструкция» и команда /help."""

from bot import texts
from bot.flows.common import set_state
from bot.keyboard import back_keyboard
from bot.states import DialogState
from bot.vk import send_message


def show_instruction(vk, participant) -> None:
    set_state(participant, DialogState.INFO)
    send_message(
        vk,
        participant.vk_id,
        texts.INSTRUCTION,
        keyboard=back_keyboard(),
    )


def handle_info(vk, participant, text: str) -> None:
    """Любой текст на экране инструкции — показать инструкцию заново."""
    show_instruction(vk, participant)
