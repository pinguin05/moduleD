"""
VK Educational Material Analysis Bot
Анализирует учебные материалы через внешний API и возвращает:
- Оценку по методическим рекомендациям
- Список связанных материалов
- Уровень сложности
- Время освоения
"""

import os
import asyncio
import aiohttp
import aiofiles
import logging
import tempfile
from pathlib import Path

import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType

from file_extractor import extract_text_from_file
from api_client import AnalysisAPIClient
from message_formatter import format_analysis_result



logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("bot.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("vk_edu_bot")

VK_TOKEN = "vk1.a.0LdA10hQyNgZueILIRqTGW72z4YAFicqChUchbnDulKLoqPV5FBbcm4NRANFfCCPQZ0ZVzyGxbM2V5eUKXZmwIZbJVtUejqY6FrHqPfojsHc0UNjA1On4StLNkC6fLzVGqRBRMv3lXQ2vDAZqZgygXq8bU9NfcYiL8unC0MC_Elws3Hg7jYjGS9Ej6z-PH-q2GfJM-8lhpoVmvxE2CUtPg"

SUPPORTED_EXTENSIONS = {".md", ".txt", ".docx", ".doc", ".pdf"}


class VkEduBot:
    def __init__(self):
        if not VK_TOKEN:
            raise ValueError("VK_TOKEN не задан в .env")
        # URL-ы эндпоинтов читаются в AnalysisAPIClient из os.getenv


        self.vk_session = vk_api.VkApi(token=VK_TOKEN)
        self.vk = self.vk_session.get_api()
        self.longpoll = VkLongPoll(self.vk_session)
        self.api_client = AnalysisAPIClient()

        logger.info("Бот инициализирован")

    def send_message(self, user_id: int, text: str):
        """Отправить сообщение пользователю."""
        import random
        try:
            self.vk.messages.send(
                user_id=user_id,
                message=text,
                random_id=random.randint(0, 2**31),
            )
        except Exception as e:
            logger.error(f"Ошибка отправки сообщения user_id={user_id}: {e}")

    def download_attachment(self, attachment: dict) -> tuple[bytes, str]:
        """
        Скачать вложение документа из VK.
        Возвращает (bytes, filename).
        """
        doc = attachment.get("doc", {})
        url = doc.get("url")
        ext = doc.get("ext", "").lower()
        title = doc.get("title", f"document.{ext}")

        if not url:
            raise ValueError("Нет URL для скачивания документа")

        import urllib.request
        with urllib.request.urlopen(url) as response:
            data = response.read()

        return data, title

    def handle_message(self, event):
        """Обработать входящее сообщение."""
        user_id = event.user_id
        text = (event.text or "").strip()

        # Команда /start или пустое приветствие
        if text.lower() in ("", "/start", "начать", "помощь", "/help"):
            self.send_message(user_id, self._help_text())
            return

        # Проверяем наличие вложений
        attachments = []
        try:
            # Получаем полное сообщение с вложениями
            messages = self.vk.messages.getById(message_ids=event.message_id)
            items = messages.get("items", [])
            if items:
                attachments = items[0].get("attachments", [])
        except Exception as e:
            logger.warning(f"Не удалось получить вложения: {e}")

        doc_attachment = None
        for att in attachments:
            if att.get("type") == "doc":
                ext = "." + att["doc"].get("ext", "").lower()
                if ext in SUPPORTED_EXTENSIONS:
                    doc_attachment = att
                    break
                else:
                    self.send_message(
                        user_id,
                        f"⚠️ Формат .{att['doc'].get('ext', '?')} не поддерживается.\n"
                        f"Поддерживаемые форматы: {', '.join(SUPPORTED_EXTENSIONS)}",
                    )
                    return

        if doc_attachment is None:
            self.send_message(
                user_id,
                "📎 Пожалуйста, прикрепите учебный материал в виде файла "
                f"({', '.join(SUPPORTED_EXTENSIONS)}).\n\n"
                "Отправьте /help для справки.",
            )
            return

        # Уведомляем о начале обработки
        self.send_message(user_id, "⏳ Файл получен, анализирую материал...")

        try:
            # Скачиваем файл
            file_bytes, filename = self.download_attachment(doc_attachment)
            logger.info(f"Скачан файл: {filename} ({len(file_bytes)} байт) от user_id={user_id}")

            # Извлекаем текст
            extracted_text = extract_text_from_file(file_bytes, filename)

            if not extracted_text or len(extracted_text.strip()) < 50:
                self.send_message(
                    user_id,
                    "❌ Не удалось извлечь текст из файла. "
                    "Убедитесь, что файл содержит читаемый текст.",
                )
                return

            logger.info(f"Извлечено {len(extracted_text)} символов из {filename}")

            # Отправляем на внешний API
            result = asyncio.run(self.api_client.analyze(extracted_text))

            # Форматируем и отправляем результат
            response_text = format_analysis_result(result, filename)
            self.send_message(user_id, response_text)

        except Exception as e:
            logger.error(f"Ошибка обработки файла от user_id={user_id}: {e}", exc_info=True)
            self.send_message(
                user_id,
                "❌ Произошла ошибка при обработке файла. "
                "Попробуйте ещё раз или обратитесь к администратору.",
            )

    def _help_text(self) -> str:
        return (
            "👋 Привет! Я бот для анализа учебных материалов.\n\n"
            "📚 Отправьте мне учебный материал в виде файла, и я:\n"
            "  ✅ Оценю соответствие методическим рекомендациям\n"
            "  📋 Подберу список связанных материалов\n"
            "  📊 Определю уровень сложности\n"
            "  ⏱ Рассчитаю время освоения\n\n"
            f"📎 Поддерживаемые форматы: {', '.join(SUPPORTED_EXTENSIONS)}\n\n"
            "Просто прикрепите файл к сообщению и отправьте!"
        )

    def run(self):
        """Запустить бота в режиме Long Poll."""
        logger.info("Запуск Long Poll...")
        print("🤖 Бот запущен. Нажмите Ctrl+C для остановки.")

        for event in self.longpoll.listen():
            if event.type == VkEventType.MESSAGE_NEW and event.to_me:
                try:
                    self.handle_message(event)
                except Exception as e:
                    logger.error(f"Необработанная ошибка: {e}", exc_info=True)


if __name__ == "__main__":
    bot = VkEduBot()
    bot.run()