import json
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from config import settings as cfg
from config import texts
from controls.actions import Action
from core import machine, rewards
from core.bets import BETS
from ui import app as app_module
from core import odds
from ui import draw, options


class FakeLever:
    """시험용 레버."""
    status, position, connected = "connected", 0.0, True

    def __init__(self):
        self.pulled, self.unlocks = False, 0

    def poll(self):
        pulled, self.pulled = self.pulled, False
        return pulled

    def unlock(self):
        self.unlocks += 1


class AppTest(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.window = pygame.display.set_mode(cfg.WINDOW_SIZE)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        # 설정은 게임 규칙을 바꾸므로 시험이 끝나면 처음 값으로 되돌린다
        self.addCleanup(lambda: options.Options(Path(tmp.name) / "없는 파일.json").apply())
        self.painter = draw.Painter()

    def make(self, seed=0, lever=None):
        settings = options.Options(Path(self.folder) / "options.json")
        return app_module.App(self.folder, random.Random(seed), settings, lever)

    def make_lucky(self, **options):
        """666이 나오지 않는 판."""
        app = self.make(**options)
        patcher = mock.patch.object(type(app.bet), "risk_for", lambda bet, n: 0.0)
        patcher.start()
        self.addCleanup(patcher.stop)
        return app

    def wait_until(self, app, *states):
        for _ in range(10000):
            if app.state in states:
                return
            app.update(0.02)
        self.fail(f"{states} 상태가 되지 않음 (지금 {app.state})")

    def test_many_games_run_and_are_recorded(self):
        app = self.make()
        for _ in range(100):
            app.handle(Action.PULL)
            while True:
                self.wait_until(app, "decide", "result")
                self.painter.draw(app, self.window)
                if app.state == "result":
                    break
                app.handle(Action.PULL if app.game.coins < 100 else Action.STOP)
            self.assertEqual(app.last_record.coins, app.game.coins)
            app.update(cfg.RESULT_HOLD)
            app.handle(Action.STOP)
            self.assertEqual(app.state, "attract")
        self.assertEqual(app.records.stats()[0], 100)

    def play_until_six(self, app):
        for _ in range(200):
            app.handle(Action.PULL)
            self.wait_until(app, "decide", "result")
            if app.state == "result":
                if app.result.is_six:
                    return
                app.update(cfg.RESULT_HOLD)
                app.handle(Action.STOP)
        self.fail("666이 나오지 않음")

    def test_restart_right_after_game_over(self):
        app = self.make()
        self.play_until_six(app)
        app.handle(Action.PULL)                # 나오자마자 누른 것은 무시
        self.assertEqual(app.state, "result")
        app.update(cfg.GAMEOVER_HOLD)
        app.handle(Action.PULL)
        self.assertEqual((app.state, app.game.spins, app.shown_coins), ("spin", 1, BETS[0].coins))

    def test_reels_fall_and_land_on_the_result(self):
        for seed in range(20):
            app = self.make(seed)
            for _ in range(6):
                before = app.grid
                app.handle(Action.PULL)
                reels = app.reels
                for col in range(machine.COLS):
                    end = reels.scroll(col, reels.duration + 5)
                    self.assertEqual(end, int(end))
                    self.assertGreater(end, machine.ROWS)
                    for row in range(machine.ROWS):
                        self.assertEqual(reels.symbol(col, row), before[row][col])
                        self.assertEqual(reels.symbol(col, row - int(end)), app.result.grid[row][col])
                    # 멈출 때까지 위로 되돌아가지 않고 계속 내려온다
                    steps = [reels.scroll(col, t * reels.stop_times[col] / 200) for t in range(201)]
                    self.assertEqual(steps, sorted(steps))
                self.wait_until(app, "decide", "result")
                if app.state == "result":
                    break

    def test_any_edited_text_still_draws(self):
        """손님용 글자를 길게, 비워서, 중괄호를 틀리게 고쳐도 게임이 멈추지 않는다."""
        names = [n for n, v in vars(texts).items() if n.isupper() and isinstance(v, str)]
        for edited in ("아주 " * 40, "", "{없는값} {", "{코인"):
            tones = {tone: dict.fromkeys(words, edited) for tone, words in texts.TONES.items()}
            with self.subTest(text=edited[:10]), mock.patch.multiple(texts, **dict.fromkeys(names, edited)), \
                    mock.patch.object(texts, "TONES", tones):
                app, painter = self.make(), draw.Painter()
                app.show_stats = True
                for _ in range(12):
                    painter.draw(app, self.window)
                    app.handle(Action.PULL)
                    while app.state in ("spin", "reveal"):
                        app.update(0.1)
                        painter.draw(app, self.window)
                    app.handle(Action.ODDS)
                    for _ in range(10):
                        app.update(0.1)
                        painter.draw(app, self.window)
                    if app.state == "result":
                        app.update(cfg.RESULT_HOLD)
                        painter.draw(app, self.window)
                        app.handle(Action.STOP)

    def test_every_option_draws_every_screen(self):
        for key, row in options.ROWS.items():
            for choice in row.choices[::len(row.choices) - 1] if row.is_number else row.choices:   # 숫자는 양 끝만
                with self.subTest(option=key, value=choice):
                    app = self.make(1)
                    app.options.values[key] = choice
                    app.options.apply()
                    for page in range(len(options.PAGES)):
                        app.menu_page = page
                        app.menu_open = True
                        self.painter.draw(app, self.window)
                    app.menu_open = False
                    for _ in range(2 if row.is_number else 8):
                        self.painter.draw(app, self.window)
                        app.handle(Action.PULL)
                        while app.state in ("spin", "reveal"):
                            app.update(0.15)
                            self.painter.draw(app, self.window)
                        if app.state == "result":
                            app.update(cfg.RESULT_HOLD)

    def test_menu_changes_are_saved(self):
        app = self.make()
        app.handle(Action.MENU)
        app.handle(Action.DOWN)                # 말투
        app.handle(Action.RIGHT)
        app.handle(Action.MENU)
        self.assertEqual((app.menu_open, app.state), (False, "attract"))
        self.assertEqual(self.make().options["tone"], list(texts.TONES)[1])
        app.handle(Action.MENU)
        app.menu_row = len(app.menu_rows)      # 이 장을 처음 값으로
        app.handle(Action.STOP)
        self.assertEqual(self.make().options.values, options.Options.defaults())

    def test_broken_option_file_falls_back(self):
        for saved in ("", "{", "[]", '{"tone": "없는 말투", "title": 3}', '{"risk_0": 7, "luck": true, "weight_0": "x"}'):
            (Path(self.folder) / "options.json").write_text(saved, encoding="utf-8")
            self.assertEqual(self.make().options.values, options.Options.defaults())

    def test_game_waits_while_the_menu_is_open(self):
        app = self.make()
        app.handle(Action.PULL)
        self.wait_until(app, "decide")
        app.handle(Action.MENU)
        app.update(cfg.DECIDE_TIMEOUT)
        self.assertEqual(app.state, "decide")
        app.update(cfg.MENU_TIMEOUT)           # 켜둔 채 잊어도 저절로 닫힌다
        self.assertFalse(app.menu_open)

    def test_menu_mouse(self):
        app = self.make()
        x, y = draw.MENU_ROWS.right - 20, draw.MENU_ROWS.y + 5
        app.handle(self.painter.button_at(app, draw.MENU_BUTTON.center, draw.SIZE))
        self.assertTrue(app.menu_open)
        app.click_menu(*self.painter.menu_at(app, (x, y), draw.SIZE))
        self.assertEqual(app.options["title"], texts.TITLES[1])
        app.click_menu(*self.painter.menu_at(app, (draw.MENU_VALUE_X + 4, y), draw.SIZE))
        self.assertEqual(app.options["title"], texts.TITLES[0])
        app.click_menu(*self.painter.menu_at(app, draw.MENU_HEAD.center, draw.SIZE))   # 제목을 누르면 다음 장
        self.assertEqual(app.menu_page, 1)
        app.click_menu(*self.painter.menu_at(app, (x, draw.MENU_ROWS.bottom - 5), draw.SIZE))  # 줄 없는 곳
        self.assertEqual(app.options.values, options.Options.defaults() | {"title": texts.TITLES[0]})
        app.click_menu(*self.painter.menu_at(app, (2, 2), draw.SIZE))
        self.assertFalse(app.menu_open)

    def test_words_follow_the_controls(self):
        app = self.make()
        self.assertIn("스페이스바", app.options.word("PRESS_START"))
        self.assertIn("레버", app.options.word("PRESS_START", lever=True))
        app.options.values["controls"] = "숨기기"
        self.assertEqual(app.options.word("PRESS_START"), "시작해라")

    def test_every_tone_has_the_same_words(self):
        first, *others = texts.TONES.values()
        for words in others:
            self.assertEqual(words.keys(), first.keys())

    def test_lever_pull_spins_once_and_is_released_after(self):
        lever = FakeLever()
        app = self.make(lever=lever)
        lever.pulled = True
        app.update(0.01)
        self.assertEqual((app.state, app.game.spins, lever.unlocks), ("spin", 1, 0))
        lever.pulled = True                    # 도는 중에 또 당겨도 무시
        app.update(0.01)
        self.wait_until(app, "decide")
        app.update(0.01)
        self.assertEqual((app.game.spins, lever.unlocks), (1, 1))

    def test_lever_restarts_after_game_over(self):
        lever = FakeLever()
        app = self.make(lever=lever)
        self.play_until_six(app)
        app.update(cfg.GAMEOVER_HOLD)
        lever.pulled = True
        app.update(0.01)
        self.assertEqual((app.state, app.game.spins), ("spin", 1))

    def test_odds_panel(self):
        app = self.make()
        app.handle(Action.ODDS)
        self.assertTrue(app.odds_open)
        self.assertIs(self.painter.button_at(app, (100, 100), draw.SIZE), Action.ODDS)
        app.update(cfg.ODDS_TIMEOUT)
        self.assertFalse(app.odds_open)

    def test_reading_odds_restarts_the_idle_timer(self):
        app = self.make()
        app.handle(Action.PULL)
        self.wait_until(app, "decide")
        app.update(cfg.DECIDE_TIMEOUT - 1)
        app.handle(Action.ODDS)
        app.update(2)
        self.assertEqual(app.state, "decide")

    def test_pull_and_stop_are_ignored_while_spinning(self):
        app = self.make()
        app.handle(Action.PULL)
        for _ in range(5):
            app.handle(Action.PULL)
            app.handle(Action.STOP)
        self.assertEqual((app.game.spins, app.state), (1, "spin"))

    def test_coins_do_not_spoil_the_result(self):
        for seed in range(30):
            app = self.make(seed)
            app.handle(Action.PULL)
            app.update(0.1)
            self.assertEqual(app.shown_coins, BETS[0].coins)

    def test_choose_a_bet_then_play(self):
        app = self.make_lucky()
        self.assertEqual(app.shown_coins, BETS[0].coins)
        app.handle(Action.STOP)                # 엔터로 다음 배팅
        self.assertEqual(app.shown_coins, BETS[1].coins)
        app.handle(Action.LEFT)
        app.handle(Action.LEFT)                # 끝을 넘으면 반대쪽으로
        self.assertEqual(app.bet, BETS[-1])
        app.handle(Action.PULL)
        app.handle(Action.RIGHT)               # 시작한 뒤에는 바꿀 수 없다
        self.wait_until(app, "decide")
        app.handle(Action.RIGHT)
        self.assertEqual((app.bet, app.game.bet), (BETS[-1], BETS[-1]))
        app.handle(Action.STOP)
        self.assertEqual(app.last_record.bet, BETS[-1].coins)
        app.update(cfg.RESULT_HOLD)
        app.handle(Action.PULL)
        self.assertEqual((app.state, app.bet), ("attract", BETS[0]))    # 다음 손님은 처음 배팅부터

    def test_forgotten_bet_goes_back(self):
        app = self.make()
        app.handle(Action.STOP)
        app.update(cfg.BET_TIMEOUT)
        self.assertEqual(app.bet, BETS[0])

    def test_bet_mouse(self):
        app = self.make()
        for i, box in enumerate(draw.BET_BOXES):
            self.assertEqual(self.painter.bet_at(app, box.center, draw.SIZE), i)
        self.assertIsNone(self.painter.bet_at(app, draw.PULL_BUTTON.center, draw.SIZE))

    def test_restart_keeps_the_bet(self):
        app = self.make()
        app.choose_bet(2)
        with mock.patch.object(type(app.bet), "risk_for", lambda bet, n: 1.0):
            app.handle(Action.PULL)
        self.wait_until(app, "result")
        app.update(cfg.GAMEOVER_HOLD)
        app.handle(Action.PULL)
        self.assertEqual((app.state, app.game.bet), ("spin", BETS[2]))

    def open_row(self, app, key):
        """설정 화면에서 key 줄을 고른다."""
        if not app.menu_open:
            app.handle(Action.MENU)
        app.menu_page = next(i for i, (_, rows) in enumerate(options.PAGES) if options.ROWS[key] in rows)
        app.menu_row = app.menu_rows.index(options.ROWS[key])

    def test_goals_in_the_menu(self):
        app = self.make()
        self.open_row(app, "goal_3")
        app.handle(Action.LEFT)
        self.assertEqual((cfg.MAX_COINS, app.options.goals[-1]), (950, 950))
        for _ in range(60):                    # 2등 목표 아래로는 내려가지 않는다
            app.handle(Action.LEFT)
        self.assertGreater(app.options.goals[3], app.options.goals[2])
        app.menu_row = app.menu_rows.index(options.ROWS["goal_0"])
        for _ in range(60):
            app.handle(Action.RIGHT)
        self.assertEqual(app.options.goals, sorted(set(app.options.goals)))
        saved = app.options.goals
        self.assertEqual(self.make().options.goals, saved)
        app.options.reset(0)
        self.assertEqual(cfg.MAX_COINS, options.DEFAULT_GOALS[-1])

    def test_risk_in_the_menu(self):
        app = self.make()
        self.open_row(app, "risk_1")
        app.handle(Action.RIGHT)
        self.assertAlmostEqual(BETS[1].risk, cfg.BETS[1][1] + 0.01)
        app.handle(Action.MENU)
        app.choose_bet(1)
        with mock.patch.object(app.rng, "random", return_value=cfg.BETS[1][1] + 0.005):   # 바꾸기 전이면 안전했을 값
            app.handle(Action.PULL)
        self.wait_until(app, "result", "decide")
        self.assertEqual(app.state, "result")
        self.open_row(app, "risk_1")
        for _ in range(200):                     # 끝에서 멈춘다
            app.handle(Action.RIGHT)
        self.assertEqual(BETS[1].risk, options.ROWS["risk_1"].choices[-1])
        self.assertEqual(self.make().options["risk_1"], BETS[1].risk)      # 저장된다

    def test_holding_an_arrow_repeats(self):
        app = self.make()
        self.open_row(app, "risk_0")
        app.hold(Action.RIGHT, app_module.HOLD_DELAY + 9 * app_module.HOLD_GAP + 0.001)
        self.assertAlmostEqual(BETS[0].risk, cfg.BETS[0][1] + 0.10)
        app.hold(None, 0.1)
        self.open_row(app, "tone")                # 숫자가 아니면 누르고 있어도 한 번만
        app.hold(Action.RIGHT, 5)
        self.assertEqual(app.options["tone"], list(texts.TONES)[0])

    def test_pictures_and_luck_change_the_odds(self):
        app = self.make()
        before = app.estimate
        for _ in range(400):
            app.update(0.02)
        self.assertTrue(before.is_ready)
        calm = [before.best_return(bet) for bet in BETS]
        self.open_row(app, "luck")
        for _ in range(20):
            app.handle(Action.RIGHT)
        self.assertEqual(cfg.LUCKY_CHANCE, 0.2)
        self.assertFalse(app.estimate.is_ready)              # 다시 센다
        self.open_row(app, "weight_6")
        for _ in range(30):
            app.handle(Action.RIGHT)
        self.assertAlmostEqual(odds.symbol_odds()[6], 3 / (sum(machine.WEIGHTS)))
        while not app.estimate.is_ready:
            app.update(0.02)
        self.assertTrue(all(new > old for new, old in zip((app.estimate.best_return(b) for b in BETS), calm)))

    def test_mixed_up_goals_fall_back(self):
        for goals in ([300, 100, 500, 999], [20, 30, 40, 50]):
            values = {f"goal_{i}": need for i, need in enumerate(goals)}
            (Path(self.folder) / "options.json").write_text(json.dumps(values), encoding="utf-8")
            self.assertEqual(self.make().options.goals, options.DEFAULT_GOALS)

    def test_stacked_lines_pop_one_by_one(self):
        grid = [[5, 1, 2, 3, 0], [5, 5, 5, 0, 1], [5, 0, 5, 1, 3]]      # 가로, 세로, 대각선
        app = self.make()
        with mock.patch.object(machine, "roll_grid", return_value=grid):
            app.handle(Action.PULL)
        self.wait_until(app, "reveal")
        seen = {}
        while app.state == "reveal":
            seen[app.popped] = app.shown_coins           # 줄마다 마지막에 보인 코인
            app.handle(Action.PULL)                      # 터지는 중에는 무시
            self.painter.draw(app, self.window)
            app.update(0.02)
        self.assertEqual(seen, {1: 15, 2: 23, 3: 34})
        self.assertEqual((app.state, app.game.spins, app.shown_coins), ("decide", 1, 34))

    def test_big_stack_does_not_take_long(self):
        app = self.make()
        with mock.patch.object(machine, "roll_grid", return_value=[[5, 5, 5, 0, 1], [5, 5, 5, 1, 2], [5, 5, 5, 2, 0]]):
            app.handle(Action.PULL)
        self.assertEqual(len(app.pop_times), 8)
        self.assertEqual(app.pop_times, sorted(set(app.pop_times)))
        self.assertLess(app.reveal_time, 4)

    def test_idle_guest_keeps_coins(self):
        app = self.make()
        app.handle(Action.PULL)
        self.wait_until(app, "decide")
        coins = app.game.coins
        app.update(cfg.DECIDE_TIMEOUT)
        self.assertEqual((app.state, app.last_record.coins), ("result", coins))

    def test_result_returns_to_attract(self):
        app = self.make()
        app.handle(Action.PULL)
        self.wait_until(app, "decide")
        app.handle(Action.STOP)
        app.handle(Action.PULL)                # 바로 누르면 넘어가지 않음
        self.assertEqual(app.state, "result")
        app.update(cfg.RESULT_TIMEOUT)
        self.assertEqual(app.state, "attract")

    def test_operator_reset(self):
        app = self.make()
        app.handle(Action.PULL)
        app.handle(Action.RESET)
        self.assertEqual((app.state, app.records.stats()[0]), ("attract", 0))

    def test_buttons_follow_window_scale(self):
        app = self.make()
        x, y = draw.STOP_BUTTON.center
        self.assertIs(self.painter.button_at(app, (x * 3, y * 3), (1920, 1080)), Action.STOP)
        self.assertIsNone(self.painter.button_at(app, (5, 5), (1920, 1080)))


if __name__ == "__main__":
    unittest.main()
