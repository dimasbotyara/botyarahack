"""История атак: запись, сохранение и сводка.

Формат файла совпадает с tkinter-версией (`~/.hacker_history.json`),
поэтому история общая для обеих версий. Храним последние 100 атак.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .paths import HISTORY_PATH
KEEP = 100


def load(path: Path | None = None) -> list[dict]:
    path = Path(path) if path else HISTORY_PATH
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    clean = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        clean.append({
            'date': str(entry.get('date', ''))[:19],
            'targets': _int(entry.get('targets')),
            'completed': _int(entry.get('completed')),
            'failed': _int(entry.get('failed')),
            'mode': str(entry.get('mode', 'normal')),
        })
    return clean[-KEEP:]


def save(entries: list[dict], path: Path | None = None) -> bool:
    path = Path(path) if path else HISTORY_PATH
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entries[-KEEP:], ensure_ascii=False),
                        encoding='utf-8')
        return True
    except (OSError, ValueError, TypeError, OverflowError):
        return False


def add(entries: list[dict], targets: int, completed: int, failed: int,
        mode: str, path: Path | None = None) -> list[dict]:
    """Дописать атаку в историю и сохранить."""
    entries.append({
        'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'targets': targets, 'completed': completed, 'failed': failed,
        'mode': mode,
    })
    del entries[:-KEEP]
    save(entries, path)
    return entries


def summary(entries: list[dict]) -> dict:
    clean = [e for e in entries if isinstance(e, dict)]
    return {
        'attacks': len(clean),
        'targets': sum(_int(e.get('targets', 0)) for e in clean),
        'completed': sum(_int(e.get('completed', 0)) for e in clean),
        'failed': sum(_int(e.get('failed', 0)) for e in clean),
    }


def _int(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0
