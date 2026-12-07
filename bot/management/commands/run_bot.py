import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from vk_api.bot_longpoll import VkBotEventType, VkBotLongPoll

from bot import texts
from bot.handlers import handle_message
from bot.models import BannedUser, Participant
from bot.services.closing import close_days
from bot.services.participants import touch_participant
from bot.services.periods import ensure_periods
from bot.states import DialogState
from bot.vk import build_vk, send_message

logger = logging.getLogger("bot")

RECONNECT_DELAY_SECONDS = 3

# Как часто проверять закрытие дней, пока бот работает.
CLOSE_INTERVAL_SECONDS = 3600

_last_close_at = 0.0


class Command(BaseCommand):
    help = "Запустить бота: LongPoll и приём сообщений сообщества."

    def handle(self, *args, **options):
        try:
            vk = build_vk()
        except RuntimeError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            return

        for period in ensure_periods():
            logger.info("Создан период %s", period)

        self._close_days()

        longpoll = VkBotLongPoll(vk, settings.VK_GROUP_ID)

        if settings.FULL_MENU:
            self.stdout.write(
                self.style.WARNING("FULL_MENU включён: меню в отладочном режиме, кнопки не скрываются.")
            )
            logger.warning("FULL_MENU включён: окно целей игнорируется")

        self.stdout.write("Бот запущен. Ctrl+C — остановить.")
        logger.info("LongPoll запущен, группа %s", settings.VK_GROUP_ID)

        while True:
            try:
                for event in longpoll.listen():
                    self._handle_event(vk, event)
            except KeyboardInterrupt:
                self.stdout.write("Остановлено.")
                logger.info("Бот остановлен пользователем")
                return
            except Exception:
                logger.exception("LongPoll упал, переподключение через %s сек.", RECONNECT_DELAY_SECONDS)
                time.sleep(RECONNECT_DELAY_SECONDS)
                try:
                    # Принудительно берём новый сервер и ключ: старый мог протухнуть.
                    longpoll.update_longpoll_server()
                    logger.info("LongPoll переподключён")
                except Exception:
                    logger.exception("Не удалось обновить LongPoll-сервер")

    def _handle_event(self, vk, event) -> None:
        self._close_days()

        if event.type != VkBotEventType.MESSAGE_NEW:
            return

        message = event.object.message
        from_id = message.get("from_id", 0)

        logger.debug(
            "Событие %s: from_id=%s text=%r payload=%r attachments=%s",
            event.type,
            from_id,
            message.get("text"),
            message.get("payload"),
            [item.get("type") for item in message.get("attachments", [])],
        )

        if from_id <= 0:
            return  # сообщения от сообществ игнорируем

        # Забаненные молча игнорируются: ни ответа, ни записи в БД.
        if BannedUser.objects.filter(vk_id=from_id).exists():
            logger.info("Забанен, сообщение проигнорировано: vk_id=%s", from_id)
            return

        try:
            participant = touch_participant(vk, from_id)
            handle_message(vk, participant, message)
        except Exception:
            logger.exception("Ошибка обработки сообщения от %s", from_id)
            self._recover(vk, from_id)

    def _recover(self, vk, vk_id: int) -> None:
        """Сбросить сломанный сценарий и сказать человеку, что делать."""
        try:
            Participant.objects.filter(vk_id=vk_id).update(
                dialog_state=DialogState.IDLE,
                dialog_payload={},
            )
        except Exception:
            logger.exception("Не удалось сбросить состояние vk_id=%s", vk_id)
        send_message(vk, vk_id, texts.ERROR_FALLBACK)

    def _close_days(self) -> None:
        """Закрыть прошедшие дни, но не чаще раза в час."""
        global _last_close_at

        now = time.monotonic()
        if now - _last_close_at < CLOSE_INTERVAL_SECONDS:
            return
        _last_close_at = now

        try:
            created = close_days()
        except Exception:
            logger.exception("Не удалось закрыть прошедшие дни")
            return

        if created:
            logger.info("Закрыто дней без отметки: %s", created)
