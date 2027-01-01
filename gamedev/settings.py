"""Настройки: чтение/запись JSON с валидацией каждого поля.

Файл: ~/.hacker_settings.json — тот же, что у tkinter-версии,
поэтому настройки переносятся между версиями без потерь.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field
from pathlib import Path

from . import config
from .display import normalize_mode, normalize_window_mode
from .paths import SETTINGS_PATH

VALID_THEMES = tuple(config.THEMES)
VALID_MODES = ('stealth', 'normal', 'aggressive')


@dataclass
class Settings:
    theme: str = 'matrix'
    minigame_chance: int = 20
    glitch_enabled: bool = True
    show_calculations: bool = True
    attack_mode: str = 'normal'
    window_scale: str = config.WINDOW_SCALE_DEFAULT
    window_mode: str = config.WINDOW_MODE_DEFAULT  # оконный / на весь экран / без рамки
    smooth_scaling: bool = True   # плавное масштабирование интерфейса
    vsync: bool = True
    sound: bool = True

    # ── валидация ────────────────────────────────────────────────────
    def normalized(self) -> 'Settings':
        """Возвращает копию с исправленными полями (мусор заменяется дефолтом)."""
        return Settings(
            theme=self.theme if self.theme in VALID_THEMES else 'matrix',
            minigame_chance=_clamp_int(self.minigame_chance, 10, 100, 20),
            glitch_enabled=_as_bool(self.glitch_enabled, True),
            show_calculations=_as_bool(self.show_calculations, True),
            attack_mode=self.attack_mode if self.attack_mode in VALID_MODES else 'normal',
            window_scale=normalize_mode(self.window_scale),
            window_mode=normalize_window_mode(getattr(self, 'window_mode', config.WINDOW_MODE_DEFAULT)),
            smooth_scaling=True,  # захардкожено — всегда плавно
            vsync=_as_bool(self.vsync, True),
            sound=_as_bool(self.sound, True),
        )

    @property
    def window_mode_label(self) -> str:
        for key, label in config.WINDOW_PRESETS:
            if key == self.window_scale:
                return label
        return 'Авто (по монитору)'

    # ── ввод/вывод ───────────────────────────────────────────────────
    @classmethod
    def from_dict(cls, data: dict) -> 'Settings':
        if not isinstance(data, dict):
            return cls()
        defaults = cls()
        s = cls(
            theme=data.get('theme', defaults.theme),
            minigame_chance=data.get('minigame_chance', defaults.minigame_chance),
            glitch_enabled=data.get('glitch_enabled', defaults.glitch_enabled),
            show_calculations=data.get('show_calculations', defaults.show_calculations),
            attack_mode=data.get('attack_mode', defaults.attack_mode),
            window_scale=data.get('window_scale', defaults.window_scale),
            window_mode=data.get('window_mode', defaults.window_mode),
            smooth_scaling=data.get('smooth_scaling', defaults.smooth_scaling),
            vsync=data.get('vsync', defaults.vsync),
            sound=data.get('sound', defaults.sound),
        )
        return s.normalized()

    @classmethod
    def load(cls, path: Path | None = None) -> 'Settings':
        path = Path(path) if path else SETTINGS_PATH
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return cls.from_dict(json.load(f))
        except (OSError, ValueError, TypeError, OverflowError):
            return cls()

    def save(self, path: Path | None = None) -> bool:
        path = Path(path) if path else SETTINGS_PATH
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(asdict(self.normalized()), f, indent=2, ensure_ascii=False)
            return True
        except (OSError, ValueError, TypeError, OverflowError):
            return False


def _as_bool(value, default: bool) -> bool:
    """Validate booleans without turning the string ``"false"`` into True."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in ('true', '1', 'yes', 'on'):
            return True
        if normalized in ('false', '0', 'no', 'off', ''):
            return False
    return default


def _clamp_int(value, lo: int, hi: int, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    try:
        return max(lo, min(hi, int(value)))
    except (ValueError, OverflowError):
        # JSON can contain 1e999, which Python decodes as infinity.
        return default
