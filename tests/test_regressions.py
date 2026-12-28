"""Регрессии для модальных событий, паузы и размеров окна."""
import os
import random
from types import SimpleNamespace

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
import pytest

from gamedev import config
from gamedev.app import App
from gamedev.attack import LogLine
from gamedev.display import compute_size
from gamedev.minigames import SimonSays, TicTacToe, WireDefuse, make_game


def _app():
    pygame.init()
    app = App()
    app.typing_name = False
    app.show_main_menu = False
    app.mode_select_open = False
    app.slots_open = False
    app.filter_open = False
    app.menu_open = False
    app.pause_open = False
    app.console.open = False
    app.minigame = None
    app.paused = False
    pygame.event.clear()
    return app


def _click(app, pos, button=1):
    pygame.event.post(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN,
        {'pos': app.screen.to_window(pos), 'button': button}))
    app.handle_events()


def test_repeated_window_resize_keeps_desktop_size():
    app = _app()
    try:
        desktop = app._monitor_size()
        app.settings.window_mode = 'windowed'
        for mode in ('0.6', '0.75', '0.75', 'auto', '0.6'):
            app.settings.window_scale = mode
            app.apply_window_size()
            expected = compute_size(*desktop, mode=mode)
            assert app.monitor == desktop
            assert app.window.get_size() == (expected.width, expected.height), mode
    finally:
        pygame.quit()


def test_target_scrollbar_render_matches_metrics():
    app = _app()
    try:
        app.targets.filter_text = ''
        app.targets.filter_cats.clear()
        rows = max(1, (app.targets_rect.height - 4) // App.ROW_H)
        max_scroll = len(app.targets.visible()) - rows
        assert max_scroll > 0
        surf = pygame.Surface((config.LOGICAL_W, config.LOGICAL_H))
        for scroll in (0, max_scroll):
            app.targets.scroll = scroll
            metrics = app._targets_metrics()
            assert metrics is not None
            surf.fill((0, 0, 0))
            app._draw_targets(surf)
            # _draw_targets рисует ползунок последним; его цвет должен
            # совпадать с ползунком, вычисленным metric-функцией.
            assert surf.get_at(metrics['thumb'].center)[:3] == app.theme['fg_dim']
    finally:
        pygame.quit()


def test_main_menu_and_console_absorb_target_clicks():
    app = _app()
    try:
        app.targets.queue.clear()
        pos = app.targets_rect.center
        app.show_main_menu = True
        _click(app, pos)
        assert not app.targets.queue
        assert app.show_main_menu

        app.show_main_menu = False
        app.console.open = True
        _click(app, pos)
        assert not app.targets.queue
        assert app.console.open
    finally:
        pygame.quit()


@pytest.mark.parametrize('flag,rect_method', [
    ('filter_open', '_filter_rect'),
    ('mode_select_open', '_mode_select_rect'),
    ('slots_open', '_slots_rect'),
])
def test_modal_panels_absorb_unhandled_clicks(flag, rect_method, monkeypatch):
    app = _app()
    try:
        setattr(app, flag, True)
        rect = getattr(app, rect_method)()['panel']
        monkeypatch.setattr(app, '_target_at', lambda pos: app.targets.items[0])
        _click(app, (rect.x + 5, rect.y + 5))
        assert not app.targets.queue
        assert getattr(app, flag)
    finally:
        pygame.quit()


def test_pause_absorbs_log_mousewheel():
    app = _app()
    try:
        for i in range(200):
            app.log.append([LogLine(f'строка {i}', 'info')])
        app.pause_open = True
        app.log.scroll = 0
        pygame.event.post(pygame.event.Event(
            pygame.MOUSEWHEEL,
            {'y': 3, 'pos': app.screen.to_window(app.log.rect.center)}))
        app.handle_events()
        assert app.log.scroll == 0
        assert app.pause_open
    finally:
        pygame.quit()


def test_minigame_pause_gates_direct_updates():
    app = _app()
    try:
        app.minigame = WireDefuse(target='t', rng=random.Random(1))
        app.paused = True
        app._pump_minigame(1.0)
        assert app.minigame.elapsed == 0

        app.paused = False
        app.pause_open = True
        app._pump_minigame(1.0)
        assert app.minigame.elapsed == 0

        app.pause_open = False
        app._pump_minigame(1.0)
        assert app.minigame.elapsed == 1
    finally:
        pygame.quit()


def test_minigame_pause_gates_real_frame_loop(monkeypatch):
    app = _app()
    app.minigame = WireDefuse(target='t', rng=random.Random(1))
    app.paused = True

    def tick(_fps):
        app.running = False
        return 1000

    monkeypatch.setattr(app, 'clock', SimpleNamespace(tick=tick))
    monkeypatch.setattr(app, 'draw', lambda: None)
    pygame.event.clear()
    app.run()
    assert app.minigame.elapsed == 0


@pytest.mark.parametrize('name', [
    'Камень-Ножницы-Бумага', 'Крестики-Нолики', 'Последовательность', 'Бомба',
])
def test_minigame_mouse_events_before_first_paint(name):
    game = make_game('target / target.com', random.Random(1), name=name)
    pos = game.modal_rect(config.LOGICAL_W, config.LOGICAL_H).center
    game.handle(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {'pos': pos, 'button': 1}))


def test_app_minigame_click_before_first_draw():
    app = _app()
    try:
        game = TicTacToe(target='t', rng=random.Random(1))
        app.minigame = game
        _click(app, game.cell_rect(0).center)
        assert game.board[0] == 'X'
    finally:
        pygame.quit()


def test_simon_ignores_input_outside_active_round():
    game = SimonSays(target='t', rng=random.Random(1))
    game.press(0)  # первый раунд ещё не начался
    assert game.input_len == 0

    game.round = 1
    game.sequence = [0]
    game.input_len = 1  # раунд уже повторён, ждём следующего
    game.next_round = False
    game.showing = False
    game.press(0)
    assert game.input_len == 1
    assert game.result is None
