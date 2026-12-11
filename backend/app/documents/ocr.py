from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path
from typing import Any

from ..core.config import ROOT_DIR


def _tesseract_binary() -> str:
    configured = os.getenv("KA_TESSERACT_BINARY")
    if configured:
        return configured
    candidates = [
        ROOT_DIR / "data" / "tools" / "tesseract" / "tesseract.exe",
        Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
        Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return "tesseract"


def recognize_page(page: Any, cache_key: str) -> str:
    dpi = max(120, min(300, int(os.getenv("KA_OCR_DPI", "150"))))
    languages = os.getenv("KA_OCR_LANGUAGES", "rus+eng")
    cache_dir = Path(
        os.getenv("KA_MODELS_DIR", str(ROOT_DIR / "data" / "models"))
    ) / "ocr-pages"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_name = hashlib.sha256(
        f"tesseract:{cache_key}:{page.number}:{dpi}:{languages}".encode()
    ).hexdigest()[:40]
    cache_path = cache_dir / f"{cache_name}.txt"
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8")

    scale = dpi / 72
    import pymupdf

    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(scale, scale),
        colorspace=pymupdf.csRGB,
        alpha=False,
    )
    command = [_tesseract_binary(), "stdin", "stdout", "-l", languages, "--psm", "3"]
    tessdata_dir = Path(
        os.getenv("KA_TESSDATA_DIR", str(ROOT_DIR / "data" / "tools" / "tessdata"))
    )
    if tessdata_dir.exists():
        command.extend(["--tessdata-dir", str(tessdata_dir)])
    try:
        result = subprocess.run(
            command,
            input=pixmap.tobytes("png"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            check=False,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "Tesseract OCR не найден. Установите его или задайте KA_TESSERACT_BINARY."
        ) from error
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Tesseract OCR завершился с ошибкой: {message}")
    text = result.stdout.decode("utf-8", errors="replace").strip()
    temporary = cache_path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(cache_path)
    return text
