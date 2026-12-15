"""손님에게 공개하는 확률과, 손님이 평균 얼마를 가져가는지. 설정을 바꾸면 같이 바뀐다."""
import math
import random
from collections import Counter

from config import settings as cfg
from core import machine
from core.game import Game

MISS, COMBO, JACKPOT = "miss", "combo", "jackpot"


def symbol_odds():
    """한 칸에 각 그림이 나올 확률. 행운 스핀에서도 그림 비율은 같다."""
    total = sum(machine.WEIGHTS)
    return [weight / total for weight in machine.WEIGHTS]


class Estimate:
    """어떤 줄이 얼마나 자주 맞는지 직접 돌려서 센다. 화면이 끊기지 않게 조금씩 나눠서 한다."""

    def __init__(self, samples=24000):
        self.samples = samples
        self.restart()

    def restart(self):
        """그림 비율이나 행운이 바뀌면 처음부터 다시 센다."""
        self._game = Game(random.Random(0))
        self._counts = Counter()
        self.total = 0

    @property
    def is_ready(self):
        return self.total >= self.samples

    def work(self, count=150):
        for _ in range(min(count, self.samples - self.total)):
            win = self._game.roll()[1]
            lines = win.lines if win else ()
            self._counts[tuple((line.kind, machine.SYMBOL_NAMES[line.symbol] == cfg.BONUS_SYMBOL) for line in lines)] += 1
            self.total += 1

    def shape_odds(self):
        """666이 아닐 때 한 번 돌려 각 모양이 나올 확률.

        여러 모양이 동시에 나올 수 있어서 다 더하면 100%를 넘는다.
        """
        counts = Counter()
        for lines, count in self._counts.items():
            for kind in {kind for kind, _ in lines} or {MISS}:
                counts[kind] += count
            counts[COMBO] += count * (len(lines) > 1)
        odds = {kind: counts[kind] / max(1, self.total) for kind in [*cfg.MULTIPLIERS, COMBO, MISS]}
        odds[JACKPOT] = cfg.JACKPOT_CHANCE      # 너무 드물어 세는 대신 설정값을 그대로 쓴다
        return odds

    def average_multiplier(self, bonus, limit):
        """666과 잭팟을 뺀 한 번의 평균 배수. 꽝은 ×1, limit배를 넘는 당첨은 limit배로 센다."""
        total = value = 0
        for lines, count in self._counts.items():
            if lines and lines[0][0] == JACKPOT:
                continue
            total += count
            value += count * min(limit, math.prod((cfg.MULTIPLIERS[kind] + bonus) * (cfg.BONUS_MULTIPLIER if double else 1)
                                                  for kind, double in lines))
        return value / total if total else 1.0

    def best_return(self, bet):
        """가장 알맞은 때 멈추는 손님이 평균 건 코인의 몇 배를 가져가는지 (어림값)."""
        limit, jackpot = cfg.MAX_COINS / bet.coins, cfg.JACKPOT_CHANCE
        average = self.average_multiplier(bet.bonus, limit)
        value, best = 1.0, 0.0
        for risk in bet.risk_table():
            value = min(limit, (1 - risk) * ((1 - jackpot) * average * value + jackpot * limit))
            best = max(best, value)
        return best
