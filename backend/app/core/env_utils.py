from __future__ import annotations

import re
from pathlib import Path


_MODE_LINE = re.compile(r"^(EXCHANGE_MODE\s*=\s*).*$", re.MULTILINE | re.IGNORECASE)


def update_exchange_mode_in_env(env_path: Path, mode: str) -> None:
    """Safely set EXCHANGE_MODE in a .env file (create line if missing)."""
    normalized = mode.strip().lower()
    if normalized not in {"mock", "live"}:
        raise ValueError("mode must be mock or live")

    env_path = Path(env_path)
    if env_path.exists():
        text = env_path.read_text(encoding="utf-8")
    else:
        text = ""

    replacement = f"EXCHANGE_MODE={normalized}"
    if _MODE_LINE.search(text):
        text = _MODE_LINE.sub(replacement, text, count=1)
    else:
        if text and not text.endswith("\n"):
            text += "\n"
        text += replacement + "\n"

    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(text, encoding="utf-8")
