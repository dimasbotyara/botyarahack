import pygame

from gamedev import saves
from gamedev.menu_backgrounds import MenuBackground
from gamedev.profile import Player
from assets.fonts.fontloader import FontBook
from gamedev.attack import LogLine
from gamedev.logpanel import LogView


def test_save_slot_rejects_duplicate_nicknames_case_insensitively(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, 'SAVES_DIR', tmp_path)
    assert saves.save_slot('sandbox', 1, Player(name='Trinity'))
    assert saves.name_is_taken('trinity')
    assert not saves.save_slot('sandbox', 2, Player(name='TRINITY'))
    assert saves.save_slot('sandbox', 1, Player(name='Trinity'))  # overwrite its own slot


def test_save_prompt_rejects_taken_name_then_saves_unique_name(tmp_path, monkeypatch):
    from gamedev.app import App

    monkeypatch.setattr(saves, 'SAVES_DIR', tmp_path)
    monkeypatch.setattr(Player, 'save', lambda self, path=None: True)
    assert saves.save_slot('sandbox', 1, Player(name='Taken'))
    app = App()
    try:
        app.typing_name = False
        app.player = Player(name='Previous')
        app._begin_save_name('sandbox', 2)
        app.save_name_input = 'taken'
        assert not app._commit_save_name()
        assert app.save_name_active
        assert 'занят' in app.save_name_error
        app.save_name_input = 'Unique'
        assert app._commit_save_name()
        assert not app.save_name_active
        assert saves.load_slot('sandbox', 2)['player']['name'] == 'Unique'
    finally:
        pygame.quit()


def test_menu_background_switch_starts_crossfade():
    background = MenuBackground(320, 240, seed=1)
    background.next()
    assert background.idx == 1
    assert background._prev_idx == 0
    assert background.fade == 1
    background.update(0.3)
    assert 0 < background.fade < 1
    background.update(1.0)
    assert background.fade == 0


def test_main_menu_arrows_and_space_no_longer_change_background():
    from gamedev.app import App

    app = App()
    try:
        app.typing_name = False
        initial = app.menu_bg.idx
        for key in (pygame.K_SPACE, pygame.K_LEFT, pygame.K_RIGHT):
            pygame.event.post(pygame.event.Event(
                pygame.KEYDOWN, {'key': key, 'unicode': ''}))
            app.handle_events()
            assert app.menu_bg.idx == initial
    finally:
        pygame.quit()


def test_emoji_and_indicator_markers_render_as_lucide_icons():
    pygame.init()
    book = FontBook(pygame)
    raw = book.render('⚠ ОПАСНО ✓', 14, (255, 255, 255))
    marked = book.render('[icon:triangle-alert] ОПАСНО [icon:check]',
                         14, (255, 255, 255))
    assert raw is marked
    assert raw.get_bounding_rect().width > 0
    assert book.size('⚠ ОПАСНО ✓', 14) == book.size(
        '[icon:triangle-alert] ОПАСНО [icon:check]', 14)
    pygame.quit()


def test_lucide_icons_are_supersampled_and_antialiased():
    from gamedev.icons import _raster_icon

    pygame.init()
    icon = _raster_icon('settings', 18, 18, (255, 255, 255), 2)
    alpha = [icon.get_at((x, y)).a
             for x in range(icon.get_width())
             for y in range(icon.get_height())]
    assert any(0 < value < 255 for value in alpha)
    pygame.quit()


def test_log_wrap_keeps_icon_markers_whole():
    pygame.init()
    book = FontBook(pygame)
    log = LogView(pygame.Rect(0, 0, 90, 180), book, font_size=12)
    log.append([LogLine('Warning [icon:triangle-alert] and more text', 'warning')])
    chunks = [chunk for _, chunk in log._wrapped]
    assert any('[icon:triangle-alert]' in chunk for chunk in chunks)
    assert all('[icon:' not in chunk or ']' in chunk for chunk in chunks)
    pygame.quit()
