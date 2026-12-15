"""배팅마다 다른 666 확률과 배수."""
from typing import NamedTuple

from config import settings as cfg


class Bet(NamedTuple):
    coins: int           # 거는 코인
    risk: float          # 첫 스핀의 666 확률
    step: float          # 돌릴 때마다 오르는 확률
    bonus: float         # 줄마다 더해지는 배수

    def risk_for(self, spin_number):
        """spin_number번째 스핀에서 666이 나올 확률."""
        return min(cfg.RISK_MAX, self.risk + self.step * (spin_number - 1))

    def risk_table(self):
        """1번째부터 마지막 스핀까지 666이 나올 확률."""
        return [self.risk_for(n) for n in range(1, cfg.MAX_SPINS + 1)]

    def multiplier(self, kind):
        return round(cfg.MULTIPLIERS[kind] + self.bonus, 4)


BETS = [Bet(*values) for values in cfg.BETS]     # 설정 화면에서 확률을 바꾸면 안의 값이 바뀐다
