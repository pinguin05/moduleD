"""
file_extractor.py — извлечение текста из учебных материалов.
Поддерживает: .txt, .md, .pdf, .docx, .doc
"""

import io
import tempfile
import os
import logging
from pathlib import Path

logger = logging.getLogger("vk_edu_bot.extractor")


def extract_text_from_file(file_bytes: bytes, filename: str) -> str:
    """
    Извлечь текст из файла по его байтам и имени.
    Возвращает строку с текстом.
    """
    ext = Path(filename).suffix.lower()

    extractors = {
        ".txt": _extract_txt,
        ".md":  _extract_txt,
        ".pdf": _extract_pdf,
        ".docx": _extract_docx,
        ".doc": _extract_doc,
    }

    extractor = extractors.get(ext)
    if not extractor:
        raise ValueError(f"Неподдерживаемый формат файла: {ext}")

    try:
        text = extractor(file_bytes, filename)
        return _clean_text(text)
    except Exception as e:
        logger.error(f"Ошибка извлечения текста из {filename}: {e}", exc_info=True)
        raise


# ─── Форматы ──────────────────────────────────────────────────────────────────

def _extract_txt(file_bytes: bytes, filename: str) -> str:
    """TXT / MD — пробуем UTF-8, потом cp1251."""
    for encoding in ("utf-8", "cp1251", "latin-1"):
        try:
            return file_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return file_bytes.decode("utf-8", errors="replace")


def _extract_pdf(file_bytes: bytes, filename: str) -> str:
    """PDF через pypdf."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportError("Установите pypdf: pip install pypdf")

    reader = PdfReader(io.BytesIO(file_bytes))
    pages_text = []
    for page in reader.pages:
        try:
            pages_text.append(page.extract_text() or "")
        except Exception:
            pages_text.append("")

    text = "\n".join(pages_text)
    if len(text.strip()) < 100 and len(reader.pages) > 0:
        logger.warning("PDF содержит мало текста — возможно, это скан.")

    return text


def _extract_docx(file_bytes: bytes, filename: str) -> str:
    """DOCX через python-docx."""
    try:
        import docx
    except ImportError:
        raise ImportError("Установите python-docx: pip install python-docx")

    doc = docx.Document(io.BytesIO(file_bytes))
    paragraphs = [p.text for p in doc.paragraphs]

    # Также извлекаем текст из таблиц
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                paragraphs.append(cell.text)

    return "\n".join(paragraphs)


def _extract_doc(file_bytes: bytes, filename: str) -> str:
    """Старый DOC формат — конвертируем через LibreOffice или antiword."""
    # Сначала пробуем через antiword
    try:
        import subprocess
        with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        result = subprocess.run(
            ["antiword", tmp_path],
            capture_output=True, text=True, timeout=30
        )
        os.unlink(tmp_path)

        if result.returncode == 0 and result.stdout.strip():
            return result.stdout

    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    except Exception as e:
        logger.warning(f"antiword failed: {e}")

    # Fallback: LibreOffice → docx → python-docx
    try:
        import subprocess
        with tempfile.TemporaryDirectory() as tmpdir:
            doc_path = os.path.join(tmpdir, "input.doc")
            with open(doc_path, "wb") as f:
                f.write(file_bytes)

            result = subprocess.run(
                [
                    "libreoffice", "--headless", "--convert-to", "docx",
                    "--outdir", tmpdir, doc_path
                ],
                capture_output=True, timeout=60
            )

            docx_path = os.path.join(tmpdir, "input.docx")
            if os.path.exists(docx_path):
                with open(docx_path, "rb") as f:
                    docx_bytes = f.read()
                return _extract_docx(docx_bytes, "input.docx")

    except Exception as e:
        logger.warning(f"LibreOffice conversion failed: {e}")

    raise RuntimeError(
        "Не удалось извлечь текст из .doc файла. "
        "Установите antiword или LibreOffice, или сохраните файл в .docx."
    )


# ─── Утилиты ──────────────────────────────────────────────────────────────────

def _clean_text(text: str) -> str:
    """Очистка текста: убираем мусор, нормализуем пробелы."""
    import re
    # Убираем нулевые байты и управляющие символы (кроме \n, \t)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    # Нормализуем множественные пустые строки
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    # Убираем строки только из пробелов
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)
    return text.strip()