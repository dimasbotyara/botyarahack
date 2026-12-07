"""OS-specific application storage and legacy data migration tests."""
from pathlib import Path
import os
import tempfile
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(REPO))

from gamedev import paths


def test_linux_uses_xdg_config_home():
    with patch.object(paths.sys, 'platform', 'linux'), patch.dict(
            os.environ, {'XDG_CONFIG_HOME': '/tmp/app-config'}, clear=False):
        assert paths.config_dir() == Path('/tmp/app-config/botyarahack')


def test_windows_uses_roaming_appdata():
    roaming = Path('example-roaming')
    with patch.object(paths.sys, 'platform', 'win32'), patch.dict(
            os.environ, {'APPDATA': str(roaming)}, clear=False):
        assert paths.config_dir() == roaming / 'BotyaraHack'


def test_legacy_file_is_migrated_to_config_dir():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / 'home'
        xdg = Path(tmp) / 'xdg'
        home.mkdir()
        (home / '.hacker_settings.json').write_text('{"theme":"matrix"}', encoding='utf-8')
        with patch.object(Path, 'home', return_value=home), \
                patch.object(paths.sys, 'platform', 'linux'), \
                patch.dict(os.environ, {'XDG_CONFIG_HOME': str(xdg)}, clear=False):
            migrated = paths.user_file('settings.json', '.hacker_settings.json')
            assert migrated == xdg / 'botyarahack' / 'settings.json'
            assert migrated.read_text(encoding='utf-8') == '{"theme":"matrix"}'
            assert (home / '.hacker_settings.json').exists()


def test_asset_paths_resolve_from_source_tree():
    from assets.fonts import fontloader

    assert fontloader.FONTS_DIR.is_absolute()
    assert (fontloader.FONTS_DIR / fontloader.MAIN_FONTS['jetbrains']).is_file()


def test_asset_paths_resolve_inside_pyinstaller_bundle():
    from assets.fonts import fontloader

    with tempfile.TemporaryDirectory() as tmp, \
            patch.object(fontloader.sys, 'frozen', True, create=True), \
            patch.object(fontloader.sys, '_MEIPASS', tmp, create=True):
        assert fontloader._resource_dir() == Path(tmp) / 'assets' / 'fonts'


if __name__ == '__main__':
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith('test_')]
    failures = 0
    for name, fn in tests:
        try:
            fn()
            print(f'  ✓ {name}')
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f'  ✗ {name}: {type(exc).__name__}: {exc}')
    print(f'\n{len(tests) - failures}/{len(tests)} tests passed')
    raise SystemExit(bool(failures))
