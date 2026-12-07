"""OS-specific per-user storage locations for settings and game data.

All writable application files live under the platform's configuration folder:
``%APPDATA%/BotyaraHack`` on Windows, ``~/Library/Application Support/
BotyaraHack`` on macOS, and ``$XDG_CONFIG_HOME/botyarahack`` (or
``~/.config/botyarahack``) on Linux. Old files in the home directory are
copied forward on first use so existing installs keep their settings.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = 'BotyaraHack'


def config_dir() -> Path:
    """Return the user-writable OS config directory for the application."""
    if sys.platform == 'win32':
        base = os.environ.get('APPDATA')
        return (Path(base) if base else Path.home() / 'AppData' / 'Roaming') / APP_NAME
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / APP_NAME
    base = os.environ.get('XDG_CONFIG_HOME')
    return (Path(base).expanduser() if base else Path.home() / '.config') / 'botyarahack'


def user_file(filename: str, legacy_name: str | None = None) -> Path:
    """Resolve a config/data file path and migrate a legacy home-dir file."""
    destination = config_dir() / filename
    if legacy_name:
        legacy = Path.home() / legacy_name
        if not destination.exists() and legacy.is_file():
            try:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(legacy, destination)
            except OSError:
                # The application can still start with defaults if migration
                # is blocked (for example, a read-only config directory).
                pass
    return destination


def saves_dir() -> Path:
    """Resolve saves storage and migrate the former ~/.botyarahack/saves."""
    destination = config_dir() / 'saves'
    legacy = Path.home() / '.botyarahack' / 'saves'
    if not destination.exists() and legacy.is_dir():
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(legacy, destination)
        except OSError:
            pass
    return destination


SETTINGS_PATH = user_file('settings.json', '.hacker_settings.json')
PROFILE_PATH = user_file('profile.json', '.hacker_profile.json')
HISTORY_PATH = user_file('history.json', '.hacker_history.json')
