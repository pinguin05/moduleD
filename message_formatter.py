"""
message_formatter.py — форматирование результатов анализа в текст для VK.
VK поддерживает только plain-text (не Markdown), максимум ~4096 символов на сообщение.

Структура входного dict (из AnalysisAPIClient.analyze):
{
    "assessment":  {критерий: float(0-1), ...},          # оценка по критериям
    "materials":   [{"тема": str, "аннотация": str}, ...],# последовательность
    "difficulty":  {"difficulty": str},                   # уровень сложности
    "time":        {"established_time": float},           # время (часы/минуты)
    "errors":      {"assessment": "...", ...}             # ошибки эндпоинтов
}
"""

from typing import Any


def format_analysis_result(result: dict[str, Any], filename: str) -> str:
    lines = []
    lines.append(f"📄 Анализ файла: {filename}")
    lines.append("═" * 40)

    # ── 1. Оценка по методическим критериям ───────────────────────────────────
    # Ответ: {критерий: float(0-1), ...}
    assessment = result.get("assessment")
    if assessment and isinstance(assessment, dict):
        lines.append("")
        lines.append("✅ ОЦЕНКА ПО МЕТОДИЧЕСКИМ РЕКОМЕНДАЦИЯМ")
        lines.append("─" * 38)

        items = list(assessment.items())
        if items:
            total = sum(v for v in assessment.values() if isinstance(v, (int, float)))
            avg = total / len(items)
            lines.append(f"Средний балл: {avg:.0%}  {_score_bar(avg)}")
            lines.append("")
            for criterion, score in items:
                try:
                    score_f = float(score)
                    bar = _mini_bar(score_f)
                    lines.append(f"  • {criterion}: {score_f:.0%} {bar}")
                except (ValueError, TypeError):
                    lines.append(f"  • {criterion}: {score}")
        else:
            lines.append("Нет данных по критериям.")

    # ── 2. Последовательность материалов ──────────────────────────────────────
    # Ответ: [{"тема": ..., "аннотация": ...}, ...]
    materials = result.get("materials")
    if materials and isinstance(materials, list):
        lines.append("")
        lines.append("📚 ПОСЛЕДОВАТЕЛЬНОСТЬ ИЗУЧЕНИЯ")
        lines.append("─" * 38)
        for i, item in enumerate(materials, start=1):
            tema = item.get("тема") or item.get("topic") or item.get("title") or f"Материал {i}"
            annotation = item.get("аннотация") or item.get("annotation") or item.get("description") or ""
            lines.append(f"  {i}. {tema}")
            if annotation:
                # Обрезаем длинные аннотации
                short = annotation[:150] + "..." if len(annotation) > 150 else annotation
                lines.append(f"     {short}")

    # ── 3. Уровень сложности ───────────────────────────────────────────────────
    # Ответ: {"difficulty": string}
    difficulty = result.get("difficulty")
    if difficulty and isinstance(difficulty, dict):
        lines.append("")
        lines.append("📊 УРОВЕНЬ СЛОЖНОСТИ")
        lines.append("─" * 38)
        level = difficulty.get("difficulty") or difficulty.get("level") or "—"
        lines.append(f"Уровень: {level}  {_difficulty_emoji(str(level))}")

    # ── 4. Время освоения ──────────────────────────────────────────────────────
    # Ответ: {"established_time": float}  (значение в часах)
    time_data = result.get("time")
    if time_data and isinstance(time_data, dict):
        lines.append("")
        lines.append("⏱ ВРЕМЯ ОСВОЕНИЯ")
        lines.append("─" * 38)
        raw_time = time_data.get("established_time")
        if raw_time is not None:
            try:
                lines.append(_format_hours(float(raw_time)))
            except (ValueError, TypeError):
                lines.append(str(raw_time))
        else:
            lines.append("Нет данных.")

    # ── Ошибки отдельных эндпоинтов ───────────────────────────────────────────
    errors = result.get("errors")
    if errors:
        lines.append("")
        lines.append("⚠️ Некоторые данные недоступны:")
        label_map = {
            "assessment": "Оценка",
            "materials":  "Материалы",
            "difficulty": "Сложность",
            "time":       "Время",
        }
        for key, msg in errors.items():
            lines.append(f"  • {label_map.get(key, key)}: {msg}")

    # ── Совсем пустой ответ ────────────────────────────────────────────────────
    if not any([assessment, materials, difficulty, time_data]):
        lines.append("")
        lines.append("⚠️ API не вернул данных. Попробуйте позже.")

    lines.append("")
    lines.append("═" * 40)

    message = "\n".join(lines)
    if len(message) > 4000:
        message = message[:3950] + "\n...\n[Сообщение обрезано]"
    return message


# ─── Вспомогательные функции ──────────────────────────────────────────────────

def _score_bar(score: float) -> str:
    """Прогресс-бар для значения 0.0–1.0 (5 делений)."""
    filled = round(score * 5)
    filled = max(0, min(5, filled))
    return "█" * filled + "░" * (5 - filled)


def _mini_bar(score: float) -> str:
    """Короткий индикатор для одного критерия."""
    if score >= 0.8:
        return "✅"
    elif score >= 0.5:
        return "🔶"
    else:
        return "❌"


def _difficulty_emoji(level: str) -> str:
    """Эмодзи по текстовому уровню сложности."""
    l = level.lower()
    if any(w in l for w in ("лёгк", "легк", "easy", "начал", "basic", "low")):
        return "🟢"
    elif any(w in l for w in ("средн", "medium", "intermediate", "normal")):
        return "🟡"
    elif any(w in l for w in ("сложн", "трудн", "hard", "advanced", "high", "продвин")):
        return "🔴"
    return "⚪"


def _format_hours(hours: float) -> str:
    """Форматировать дробные часы в читаемый вид."""
    total_minutes = round(hours * 60)
    if total_minutes < 60:
        return f"{total_minutes} мин."
    h = total_minutes // 60
    m = total_minutes % 60
    if m == 0:
        return f"{h} ч."
    return f"{h} ч. {m} мин."