"""Общие операции для сценариев: состояние диалога и черновик."""

from bot.states import DialogState


def set_state(participant, state: str) -> None:
    """Сменить состояние диалога, если оно отличается."""
    if participant.dialog_state != state:
        participant.dialog_state = state
        participant.save(update_fields=("dialog_state", "updated_at"))


def update_payload(participant, **values) -> dict:
    """Дописать данные в черновик сценария и сохранить."""
    payload = dict(participant.dialog_payload or {})
    payload.update(values)
    participant.dialog_payload = payload
    participant.save(update_fields=("dialog_payload", "updated_at"))
    return payload


def clear_payload(participant) -> None:
    """Очистить черновик (сценарий завершён или отменён)."""
    if participant.dialog_payload:
        participant.dialog_payload = {}
        participant.save(update_fields=("dialog_payload", "updated_at"))


def reset_to_menu(participant) -> None:
    """Сбросить сценарий и вернуться в меню."""
    clear_payload(participant)
    set_state(participant, DialogState.IDLE)
