"""손님 한 명의 한 판. 화면과는 무관하게 규칙만 담는다."""
import random
from dataclasses import dataclass

from config import settings as cfg
from core import machine
from core.bets import BETS

# 끝난 이유
STOPPED = "멈춤"
SIX_SIX_SIX = "666"
REACHED_MAX = "최고 코인"
SPIN_LIMIT = "횟수 끝"


def multiply(coins, multiplier, top):
    """배수를 곱하고 반올림한다. 예: 15 x 1.5 = 22.5 -> 23. top을 넘지 않는다."""
    return min(top, int(coins * multiplier + 0.5))


@dataclass(frozen=True)
class SpinResult:
    grid: list
    win: machine.Win | None
    is_six: bool
    coins_before: int
    coins_after: int


class Game:
    def __init__(self, rng=None, bet=None):
        self.rng = rng or random.Random()
        self.bet = bet or BETS[0]
        self.coins = self.bet.coins
        self.top = cfg.MAX_COINS  # 하는 도중에 목표를 바꿔도 이 판은 시작할 때의 목표로 끝난다
        self.spins = 0
        self.misses = 0          # 연속 꽝 횟수
        self.end_reason = None

    @property
    def is_over(self):
        return self.end_reason is not None

    @property
    def next_risk(self):
        return self.bet.risk_for(self.spins + 1)

    def pull(self):
        """레버를 한 번 당긴다."""
        if self.is_over:
            raise RuntimeError("이미 끝난 판입니다")
        self.spins += 1
        before = self.coins

        if self.rng.random() < self.bet.risk_for(self.spins):
            self.coins = 0
            self.end_reason = SIX_SIX_SIX
            return SpinResult(machine.six_grid(self.rng), None, True, before, 0)

        grid, win = self.roll()
        if win is not None:
            if win.is_jackpot:
                self.coins = self.top
            else:
                # 동시에 맞은 줄의 배수를 다 곱한 뒤 한 번만 반올림
                self.coins = multiply(before, win.multiplier, self.top)

        if self.coins >= self.top:
            self.end_reason = REACHED_MAX
        elif self.spins >= cfg.MAX_SPINS:
            self.end_reason = SPIN_LIMIT
        return SpinResult(grid, win, False, before, self.coins)

    def roll(self):
        """666을 뺀 그림 뽑기. (그림, 당첨)을 돌려주고 연속 꽝 횟수를 센다."""
        grid = machine.roll_grid(self.rng, self._pick_luck())
        win = machine.find_win(grid, self.bet.bonus)
        self.misses = 0 if win else self.misses + 1
        return grid, win

    def stop(self):
        """코인을 지키고 끝낸다. 한 번은 돌린 뒤에만 가능."""
        if self.is_over or self.spins == 0:
            raise RuntimeError("지금은 멈출 수 없습니다")
        self.end_reason = STOPPED

    def _pick_luck(self):
        if self.rng.random() < cfg.JACKPOT_CHANCE:
            return machine.ROWS * machine.COLS
        if self.misses >= cfg.PITY_AFTER_MISSES:
            return cfg.PITY_LUCK
        if self.rng.random() < cfg.LUCKY_CHANCE:
            return self.rng.randint(*cfg.LUCKY_RANGE)
        return 0
