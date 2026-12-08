from __future__ import annotations

import re


def slugify(text: str | None, limit: int | None = None) -> str:
    """Lowercase, keep a-z0-9, join everything else with '-'."""
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return s[:limit].strip("-") if limit else s
