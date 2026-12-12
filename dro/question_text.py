"""Validate plain-text questions without loading the drawing or simulation stack."""

from __future__ import annotations

import json
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}


def candidates(question: str, a: str, b: str, batch: str) -> list[tuple[str, str, str]]:
    if batch and any((question, a, b)):
        raise ValueError("Choose either a single question or a JSON batch.")
    rows = json.loads(batch) if batch else [[question, a, b]]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5:
        raise ValueError("Provide one to five questions.")
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 3 or not all(isinstance(s, str) and s.isprintable() for s in row):
            raise ValueError('Each entry must be ["Question?", "label A", "label B"] in plain text.')
        q, first, second = (s.strip() for s in row)
        if not q or len(q) > 120 or not first or not second or max(len(first), len(second)) > 24:
            raise ValueError("Supply a question (up to 120 characters) and both labels (up to 24 each).")
        if first.casefold() == second.casefold():
            raise ValueError("Use different labels.")
        if any("/" in s or "\\" in s or Path(s).suffix.lower() in IMAGE_SUFFIXES for s in (first, second)):
            raise ValueError("Use plain text labels without image files or paths.")
        result.append((q, first, second))
    return result
