"""
api_client.py — клиент для внешнего API анализа учебных материалов.

4 отдельных эндпоинта, все принимают POST {"text": "..."}:
  - API_ASSESSMENT_URL   → {критерий: 0-1, ...}
  - API_MATERIALS_URL    → [{тема: ..., аннотация: ...}, ...]
  - API_DIFFICULTY_URL   → {difficulty: string}
  - API_TIME_URL         → {established_time: float}

Все 4 запроса выполняются параллельно (asyncio.gather).
"""

import asyncio
import logging
import os
import aiohttp
from typing import Any

logger = logging.getLogger("vk_edu_bot.api")

MAX_TEXT_LENGTH = 100_000

# Оценка по методическим критериям → {критерий: float(0-1), ...}
API_ASSESSMENT_URL="https://your-api.com/assessment"

# Последовательность материалов → [{"тема": ..., "аннотация": ...}, ...]
API_MATERIALS_URL="https://your-api.com/materials"

# Уровень сложности → {"difficulty": string}
API_DIFFICULTY_URL="https://your-api.com/difficulty"

# Время освоения → {"established_time": float}  (значение в часах)
API_TIME_URL="https://your-api.com/time"


class AnalysisAPIClient:
    def __init__(self, api_key: str = ""):
        self.timeout = aiohttp.ClientTimeout(total=120)

        # URL каждого эндпоинта берётся из переменных окружения
        self.url_assessment = "https://your-api.com/assessment"
        self.url_materials  = "https://your-api.com/materials"
        self.url_difficulty = "https://your-api.com/difficulty"
        self.url_time       = "https://your-api.com/time"

        missing = [
            name for name, url in [
                ("API_ASSESSMENT_URL", self.url_assessment),
                ("API_MATERIALS_URL",  self.url_materials),
                ("API_DIFFICULTY_URL", self.url_difficulty),
                ("API_TIME_URL",       self.url_time),
            ] if not url
        ]
        if missing:
            raise ValueError(f"Не заданы переменные окружения: {', '.join(missing)}")

    # ─── Публичный метод ──────────────────────────────────────────────────────

    async def analyze(self, text: str) -> dict[str, Any]:
        """
        Параллельно вызывает все 4 эндпоинта и возвращает сводный результат:
        {
            "assessment":  {критерий: float(0-1), ...},
            "materials":   [{"тема": ..., "аннотация": ...}, ...],
            "difficulty":  {"difficulty": str},
            "time":        {"established_time": float},
            "errors":      {"assessment": "...", ...}  # только если были ошибки
        }
        """
        if len(text) > MAX_TEXT_LENGTH:
            logger.warning(f"Текст обрезан с {len(text)} до {MAX_TEXT_LENGTH} символов")
            text = text[:MAX_TEXT_LENGTH]

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            results = await asyncio.gather(
                self._post(session, "assessment", self.url_assessment, text),
                self._post(session, "materials",  self.url_materials,  text),
                self._post(session, "difficulty", self.url_difficulty, text),
                self._post(session, "time",       self.url_time,       text),
            )

        keys = ("assessment", "materials", "difficulty", "time")
        combined: dict[str, Any] = {}
        errors: dict[str, str] = {}

        for key, result in zip(keys, results):
            if isinstance(result, Exception):
                errors[key] = str(result)
                logger.error(f"Эндпоинт {key} вернул ошибку: {result}")
            else:
                combined[key] = result

        if errors:
            combined["errors"] = errors

        return combined

    # ─── Внутренний POST ──────────────────────────────────────────────────────

    async def _post(
        self, session: aiohttp.ClientSession, name: str, url: str, text: str
    ) -> Any:
        """
        Выполнить один POST-запрос. При ошибке возвращает Exception (не бросает),
        чтобы asyncio.gather мог собрать все результаты даже при частичных сбоях.
        """
        headers = {"Content-Type": "application/json"}

        logger.info(f"→ POST {name}: {url}")

        try:
            async with session.post(url, json={"text": text}, headers=headers) as resp:
                resp.raise_for_status()
                data = await resp.json(content_type=None)
                logger.info(f"← {name}: HTTP {resp.status}")
                return data

        except aiohttp.ClientResponseError as e:
            return Exception(f"HTTP {e.status} от эндпоинта «{name}»: {e.message}")
        except aiohttp.ClientConnectorError as e:
            return Exception(f"Нет соединения с эндпоинтом «{name}» ({url}): {e}")
        except asyncio.TimeoutError:
            return Exception(f"Таймаут запроса к эндпоинту «{name}» (>{self.timeout.total} сек)")
        except Exception as e:
            return Exception(f"Неожиданная ошибка эндпоинта «{name}»: {e}")