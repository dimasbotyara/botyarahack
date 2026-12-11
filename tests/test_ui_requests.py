import pygame

from gamedev import saves
from gamedev.menu_backgrounds import MenuBackground
from gamedev.profile import Player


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
