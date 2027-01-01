"""Регрессионные проверки для найденных при глубоком аудите дефектов."""
from __future__ import annotations

import json
import os
import random
from collections import deque

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
import pytest

from assets.fonts.fontloader import FontBook
from gamedev import history
from gamedev.app import App
from gamedev.attack import Attack, mode_params
from gamedev.console import Console
from gamedev.minigames import Maze, TicTacToe, WireDefuse
from gamedev.profile import Player
from gamedev.settings import Settings


@pytest.fixture
def app():
    pygame.init()
    instance = App()
    instance.typing_name = False
    instance.show_main_menu = False
    instance.mode_select_open = False
    instance.slots_open = False
    instance.filter_open = False
    instance.menu_open = False
    instance.pause_open = False
    instance.console.open = False
    instance.minigame = None
    instance.paused = False
    instance.player = Player(name='test')
    pygame.event.clear()
    yield instance
    pygame.quit()


def test_unknown_icon_is_literal_text_not_recursive():
    pygame.init()
    try:
        book = FontBook(pygame)
        surface = book.render('[icon:does-not-exist] test', 16, (255, 255, 255))
        assert surface.get_width() > 0
    finally:
        pygame.quit()


def test_tic_tac_toe_uses_winning_move_at_index_zero():
    class SmartRng:
        def random(self):
            return 0.0

        def choice(self, values):
            # Make the old ``or`` fallback choose a different cell.
            return values[-1]

    game = TicTacToe(target='t', rng=SmartRng())
    game.board = ['', 'O', 'O', 'X', '', '', '', '', 'X']
    assert game._find('O') == 0
    assert game._find('X') is None

    game.bot_move()

    assert game.board[0] == 'O'
    assert game.result is False


def test_minigame_result_cannot_be_changed_by_escape():
    game = WireDefuse(target='t', rng=random.Random(1))
    game.win('Победа')
    game.lose('СДАЛСЯ')
    assert game.result is True
    assert game.result_text == 'Победа'


def test_console_page_up_does_not_scroll_past_output():
    console = Console(output=[str(i) for i in range(30)])
    for _ in range(20):
        console.handle_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_PAGEUP))
    assert console.scroll == len(console.output) - Console.VISIBLE


def test_maze_keeps_frame_closed_and_exit_reachable_for_many_seeds():
    for seed in range(250):
        game = Maze(target='t', rng=random.Random(seed))
        maze = game.maze
        assert all(maze[0][c] == maze[9][c] == 1 for c in range(10)), seed
        assert all(maze[r][0] == maze[r][9] == 1 for r in range(10)), seed

        reached = {(1, 1)}
        queue = deque(reached)
        while queue:
            row, col = queue.popleft()
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (row + dr, col + dc)
                if (nxt in reached or not (0 <= nxt[0] < 10 and 0 <= nxt[1] < 10)
                        or maze[nxt[0]][nxt[1]] == 1):
                    continue
                reached.add(nxt)
                queue.append(nxt)
        assert (8, 8) in reached, f'выход недоступен для seed {seed}'


def test_settings_reject_bad_containers_and_non_finite_numbers(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps({'window_scale': [], 'window_mode': {},
                                'minigame_chance': 1e999}), encoding='utf-8')
    settings = Settings.load(path)
    assert settings.window_scale == 'auto'
    assert settings.window_mode == 'windowed'
    assert settings.minigame_chance == 20


def test_settings_parse_explicit_false_strings(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text('{"glitch_enabled": "false", "sound": "0"}', encoding='utf-8')
    settings = Settings.load(path)
    assert settings.glitch_enabled is False
    assert settings.sound is False


def test_profile_replaces_non_finite_numbers(tmp_path):
    path = tmp_path / 'profile.json'
    path.write_text('{"money": 1e999, "skills": {"stealth": 1e999}, '
                    '"data_stolen_gb": 1e999}', encoding='utf-8')
    player = Player.load(path)
    assert player.money == 0
    assert player.skills['stealth'] == 1
    assert player.data_stolen_gb == 0.0


def test_history_load_handles_non_finite_numbers(tmp_path):
    path = tmp_path / 'history.json'
    path.write_text('[{"targets": 1e999, "completed": "bad", "failed": {}}]',
                    encoding='utf-8')
    entries = history.load(path)
    assert entries == [{'date': '', 'targets': 0, 'completed': 0,
                        'failed': 0, 'mode': 'normal'}]
    assert history.summary(entries)['attacks'] == 1


def test_pause_overlay_resumes_only_its_own_attack(app):
    app.attack = Attack(targets=['target / target.com'], params=mode_params('normal'))
    app._toggle_pause()
    assert app.pause_open and app.paused

    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app.handle_events()
    assert not app.pause_open and not app.paused

    app.pause_open = True
    app._pump_attack(1.0)
    assert not app.attack.started, 'открытая пауза не должна продвигать атаку'
    app.pause_open = False

    app.paused = True
    app._toggle_pause()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    app.handle_events()
    assert not app.pause_open and app.paused


def test_finished_attack_is_collected_before_starting_another(app, monkeypatch):
    app.attack = Attack(targets=['target / target.com'], params=mode_params('normal'))
    app.attack.finished = True
    app.attack.completed = 1
    app.attack.failed = 0
    app.attack.money = 100
    app.attack.stolen_gb = 2
    monkeypatch.setattr(app.player, 'save', lambda: True)
    monkeypatch.setattr(history, 'add', lambda entries, *args, **kwargs: entries)
    app.targets.queue.clear()
    monkeypatch.setattr(app, '_pick_targets', lambda: ['target / target.com'])

    app.toggle_attack()

    assert app.player.hacks_completed == 1
    assert app.player.money == 100
    assert app.attack is not None and not app.attack.finished


def test_attack_ignores_late_minigame_callback():
    attack = Attack(targets=['target / target.com'], params=mode_params('normal'))
    attack.minigame = object()
    attack.resolve_minigame(True)
    attack.minigame = None
    attack.resolve_minigame(False)
    assert attack.failed == 0
    assert attack.completed == 0
