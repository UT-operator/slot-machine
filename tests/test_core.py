import random
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from config import settings as cfg
from core import game as game_module
from core import machine, odds, records, rewards
from core.bets import BETS, Bet
from core.game import Game

LEMON, CHERRY, CLOVER, BELL, DIAMOND, TREASURE, SEVEN = range(7)

# 어떤 모양도 맞지 않는 바탕
BLANK = [
    [LEMON, CHERRY, CLOVER, BELL, DIAMOND],
    [CLOVER, BELL, DIAMOND, LEMON, CHERRY],
    [DIAMOND, LEMON, CHERRY, CLOVER, BELL],
]


def grid_with(cells, symbol):
    grid = [row[:] for row in BLANK]
    for r, c in cells:
        grid[r][c] = symbol
    return grid


class NoLuck(random.Random):
    """random()이 항상 정해진 값을 주는 난수기."""
    def __init__(self, value):
        super().__init__(0)
        self.value = value

    def random(self):
        return self.value


class MachineTest(unittest.TestCase):
    def test_blank_has_no_win(self):
        self.assertIsNone(machine.find_win(BLANK))

    def test_every_shape_pays_its_multiplier(self):
        for kind, cells in machine.SHAPES:
            with self.subTest(kind=kind, cells=cells):
                win = machine.find_win(grid_with(cells, TREASURE))
                self.assertEqual([line.kind for line in win.lines], [kind])
                self.assertEqual(win.multiplier, cfg.MULTIPLIERS[kind])
                self.assertEqual(win.cells, set(cells))

    def test_seven_doubles(self):
        win = machine.find_win(grid_with([(0, 0), (0, 1), (0, 2)], SEVEN))
        self.assertEqual(win.multiplier, cfg.MULTIPLIERS["line3"] * cfg.BONUS_MULTIPLIER)

    def test_lines_stack_by_multiplying(self):
        across, down, slope = [(1, 0), (1, 1), (1, 2)], [(0, 0), (1, 0), (2, 0)], [(0, 0), (1, 1), (2, 2)]
        for cells, kinds in ((across + slope, ["diagonal", "line3"]), (across + down, ["column", "line3"]),
                             (across + down + slope, ["column", "diagonal", "line3"])):
            with self.subTest(kinds=kinds):
                win = machine.find_win(grid_with(cells, TREASURE))
                self.assertEqual(sorted(line.kind for line in win.lines), kinds)
                self.assertAlmostEqual(win.multiplier, 1.5 ** len(kinds))

    def test_separate_lines_of_different_symbols_stack(self):
        grid = grid_with([(0, c) for c in range(5)], TREASURE)
        for c in range(3):
            grid[2][c] = SEVEN
        win = machine.find_win(grid)
        self.assertEqual({line.kind for line in win.lines}, {"line5", "line3"})
        self.assertEqual(win.multiplier, 3 * 1.5 * cfg.BONUS_MULTIPLIER)

    def test_part_of_a_bigger_shape_is_not_counted(self):
        win = machine.find_win(grid_with([(0, c) for c in range(5)], TREASURE))
        self.assertEqual([line.kind for line in win.lines], ["line5"])

    def test_full_block(self):
        win = machine.find_win(grid_with([(r, c) for r in range(3) for c in range(3)], TREASURE))
        self.assertEqual(len(win.lines), 8)              # 가로 3, 세로 3, 대각선 2

    def test_labels(self):
        one, two, many = [(1, 0), (1, 1), (1, 2)], [(0, 0), (2, 0)], [(2, 2)]
        self.assertEqual(machine.find_win(grid_with(one, TREASURE)).label, "가로 3칸")
        self.assertIn(" + ", machine.find_win(grid_with(one + two, TREASURE)).label)
        self.assertEqual(machine.find_win(grid_with(one + two + many, TREASURE)).label, "3줄 동시")

    def test_jackpot(self):
        self.assertTrue(machine.find_win([[LEMON] * 5 for _ in range(3)]).is_jackpot)

    def test_sixes_never_pay(self):
        self.assertIsNone(machine.find_win(grid_with([(1, 1), (1, 2), (1, 3)], machine.SIX)))

    def test_666_screen_never_looks_like_a_win(self):
        rng = random.Random(1)
        for _ in range(1000):
            grid = machine.six_grid(rng)
            self.assertEqual(grid[1][1:4], [machine.SIX] * 3)
            self.assertIsNone(machine.find_win(grid))

    def test_luck_forces_matching_cells(self):
        rng = random.Random(1)
        for _ in range(200):
            flat = [s for row in machine.roll_grid(rng, 8) for s in row]
            self.assertGreaterEqual(max(flat.count(s) for s in set(flat)), 8)


class GameTest(unittest.TestCase):
    def spin(self, game, grid):
        with mock.patch.object(machine, "roll_grid", return_value=grid):
            return game.pull()

    def test_risk_can_come_from_the_first_spin(self):
        for bet in BETS:
            risks = bet.risk_table()
            self.assertAlmostEqual(risks[0], bet.risk)
            self.assertAlmostEqual(risks[1], bet.risk + bet.step)
            self.assertEqual(risks, sorted(risks))
            self.assertLessEqual(risks[-1], cfg.RISK_MAX)
            hits = sum(Game(random.Random(seed), bet).pull().is_six for seed in range(4000)) / 4000
            self.assertAlmostEqual(hits, bet.risk, delta=0.03)

    def test_bigger_bets_are_riskier_and_pay_more(self):
        for small, big in zip(BETS, BETS[1:]):
            self.assertLess(small.coins, big.coins)
            self.assertTrue(all(a <= b for a, b in zip(small.risk_table(), big.risk_table())))
            self.assertLess(small.multiplier("line3"), big.multiplier("line3"))

    def test_bet_adds_to_every_line(self):
        game = Game(NoLuck(0.99), Bet(50, 0.2, 0.1, 0.4))
        result = self.spin(game, grid_with([(1, 0), (1, 1), (1, 2), (0, 0), (2, 0)], TREASURE))   # 가로 + 세로
        self.assertAlmostEqual(result.win.multiplier, 1.9 * 1.9)
        self.assertEqual((result.coins_before, result.coins_after), (50, 181))      # 50 x 3.61 = 180.5

    def test_stopping_early_gives_back_more_than_the_bet_on_average(self):
        """한두 번 돌리고 멈추는 손님은 평균적으로 건 칩보다 조금 더 가져간다."""
        for bet in BETS:
            rng, total = random.Random(5), 0
            for _ in range(8000):
                game = Game(rng, bet)
                for _ in range(2):
                    if not game.is_over:
                        game.pull()
                total += game.coins
            self.assertTrue(1.0 < total / 8000 / bet.coins < 1.6, (bet, total / 8000 / bet.coins))

    def test_miss_keeps_coins(self):
        game = Game(NoLuck(0.99))
        self.spin(game, BLANK)
        self.assertEqual(game.coins, BETS[0].coins)
        self.assertFalse(game.is_over)

    def test_wins_multiply_and_round(self):
        game = Game(NoLuck(0.99))
        line = grid_with([(0, 0), (0, 1), (0, 2)], TREASURE)
        coins = [self.spin(game, line).coins_after for _ in range(3)]
        self.assertEqual(coins, [15, 23, 35])

    def test_stacked_win_is_rounded_once(self):
        game = Game(NoLuck(0.99))
        self.spin(game, grid_with([(1, 0), (1, 1), (1, 2), (0, 0), (2, 0), (2, 2)], TREASURE))
        self.assertEqual(game.coins, 34)         # 10 x 3.375 = 33.75

    def test_666_loses_everything(self):
        game = Game(NoLuck(0.99))
        line = grid_with([(0, 0), (0, 1), (0, 2)], TREASURE)
        for _ in range(3):
            self.spin(game, line)
        game.rng = NoLuck(0.0)
        result = game.pull()
        self.assertTrue(result.is_six)
        self.assertEqual((game.coins, game.end_reason), (0, game_module.SIX_SIX_SIX))

    def test_jackpot_goes_straight_to_max(self):
        game = Game(NoLuck(0.99))
        self.spin(game, [[LEMON] * 5 for _ in range(3)])
        self.assertEqual((game.coins, game.end_reason), (cfg.MAX_COINS, game_module.REACHED_MAX))

    def test_coins_are_capped(self):
        game = Game(NoLuck(0.99))
        game.coins = 900
        self.spin(game, grid_with([(0, 0), (0, 1), (0, 2)], TREASURE))
        self.assertEqual((game.coins, game.end_reason), (cfg.MAX_COINS, game_module.REACHED_MAX))

    def test_spin_limit_keeps_coins(self):
        game = Game(NoLuck(0.99))
        for _ in range(cfg.MAX_SPINS):
            self.spin(game, BLANK)
        self.assertEqual((game.coins, game.end_reason), (BETS[0].coins, game_module.SPIN_LIMIT))

    def test_stop(self):
        game = Game(NoLuck(0.99))
        with self.assertRaises(RuntimeError):
            game.stop()
        self.spin(game, BLANK)
        game.stop()
        with self.assertRaises(RuntimeError):
            game.pull()


class RewardTest(unittest.TestCase):
    def test_tiers(self):
        expected = {0: rewards.NO_TIER, 99: rewards.NO_TIER, 100: "4등", 299: "4등",
                    300: "3등", 500: "2등", 998: "2등", 999: "1등"}
        self.assertEqual({c: rewards.tier_for(c) for c in expected}, expected)

    def test_next_tier(self):
        self.assertEqual(rewards.next_tier(95), ("4등", 5))
        self.assertIsNone(rewards.next_tier(999))


class OddsTest(unittest.TestCase):
    def test_symbol_odds_match_real_grids(self):
        rng = random.Random(2)
        flat = [s for i in range(20000) for row in machine.roll_grid(rng, i % 9) for s in row]
        for symbol, chance in enumerate(odds.symbol_odds()):
            self.assertAlmostEqual(flat.count(symbol) / len(flat), chance, delta=0.01)

    def estimate(self):
        estimate = odds.Estimate()
        while not estimate.is_ready:
            estimate.work()
        return estimate

    def test_shape_odds_cover_everything(self):
        shapes = self.estimate().shape_odds()
        kinds = {*cfg.MULTIPLIERS, "jackpot"}
        self.assertEqual(set(shapes), {*kinds, odds.COMBO, odds.MISS})
        # 두 줄 이상 나온 만큼 겹쳐 세므로 합이 100%를 넘는다
        self.assertGreaterEqual(sum(shapes[k] for k in kinds) + shapes[odds.MISS], 1)
        self.assertLess(shapes[odds.COMBO] + shapes[odds.MISS], 1)

    def test_average_return_matches_real_games(self):
        """설정 화면의 어림값이 실제로 돌려본 결과와 비슷하다."""
        estimate = self.estimate()
        for bet in BETS:
            rng, best = random.Random(3), 0
            for spins in range(1, 5):
                total = 0
                for _ in range(6000):
                    game = Game(rng, bet)
                    while not game.is_over and game.spins < spins:
                        game.pull()
                    total += game.coins
                best = max(best, total / 6000 / bet.coins)
            self.assertAlmostEqual(estimate.best_return(bet), best, delta=0.12)


class GoalTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(rewards.set_goals, [need for need, _ in cfg.REWARD_TIERS])

    def test_goals_move_tiers_and_the_finish(self):
        rewards.set_goals([50, 100, 200, 400])
        self.assertEqual([rewards.tier_for(c) for c in (49, 50, 399, 400)], [rewards.NO_TIER, "4등", "2등", "1등"])
        game = Game(NoLuck(0.99))
        game.coins = 390
        with mock.patch.object(machine, "roll_grid", return_value=grid_with([(0, 0), (0, 1), (0, 2)], TREASURE)):
            game.pull()
        self.assertEqual((game.coins, game.end_reason), (400, game_module.REACHED_MAX))

    def test_changing_goals_does_not_touch_a_running_game(self):
        game = Game(NoLuck(0.99))
        game.coins = 600
        rewards.set_goals([50, 100, 200, 400])
        with mock.patch.object(machine, "roll_grid", return_value=BLANK):
            game.pull()
        self.assertEqual((game.coins, game.is_over), (600, False))


class RecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.time = datetime(2026, 12, 14, 13, 0)

    def book(self):
        return records.RecordBook(self.folder, now=lambda: self.time)

    def test_numbers_continue_after_restart(self):
        self.book().add(120, 7, "멈춤", 10)
        record = self.book().add(0, 5, "666", 10)
        self.assertEqual(record.number, 2)
        self.assertEqual(self.book().stats()[0], 2)

    def test_numbers_restart_next_day(self):
        book = self.book()
        book.add(120, 7, "멈춤", 10)
        self.time = datetime(2026, 12, 15, 9, 0)
        self.assertEqual(book.add(0, 5, "666", 10).number, 1)

    def test_reset_is_not_counted(self):
        book = self.book()
        book.add(500, 7, records.RESET, 10)
        self.assertEqual(book.stats(), (0, {}, 0))

    def test_chip_totals_skip_resets(self):
        book = self.book()
        book.add(120, 3, "멈춤", 50)
        book.add(0, 5, "666", 30)
        book.add(40, 1, records.RESET, 50)
        self.assertEqual(book.chips(), (80, 120))
        self.assertEqual(self.book().chips(), (80, 120))

    def test_old_files_without_bets_still_work(self):
        path = self.folder / "2026-12-14.csv"
        path.write_text("번호,시각,코인,등급,돌린 횟수,끝난 이유\n1,08:25:24,0,등급 없음,14,666\n", encoding="utf-8-sig")
        self.book().add(90, 2, "멈춤", 50)
        self.assertEqual([r.bet for r in self.book().today], [10, 50])

    def test_falls_back_when_file_is_locked(self):
        book = self.book()
        book.add(120, 7, "멈춤", 10)
        real_open = Path.open

        def locked(path, mode="r", *args, **kwargs):
            if "a" in mode and path.name == "2026-12-14.csv":
                raise PermissionError
            return real_open(path, mode, *args, **kwargs)

        with mock.patch.object(Path, "open", locked):
            book.add(300, 8, "멈춤", 10)
        self.assertIsNone(book.warning)
        self.assertEqual([r.coins for r in self.book().today], [120, 300])


if __name__ == "__main__":
    unittest.main()
