"""지금 설정(게임 안 F2에서 바꾼 값 포함)으로 손님이 평균 얼마를 가져가는지 계산한다.

    python -m tools.simulate [판 수]
"""
import random
import sys

from config import settings as cfg
from core.bets import BETS
from core.game import Game
from ui.options import Options


def play(bet, rng, spins=cfg.MAX_SPINS, target=None):
    """spins번 돌리거나 target 코인이 되면 멈추는 손님."""
    game = Game(rng, bet)
    while not game.is_over:
        game.pull()
        if not game.is_over and (game.spins >= spins or (target and game.coins >= target)):
            game.stop()
    return game


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    Options()                    # 저장된 확률과 목표 코인을 적용
    rng = random.Random(0)
    for bet in BETS:
        print(f"\n[배팅 {bet.coins}] 666 {bet.risk:.0%}부터 +{bet.step:.0%}, 줄마다 배수 +{bet.bonus:g}")
        for spins in range(1, 7):
            games = [play(bet, rng, spins) for _ in range(count)]
            average = sum(g.coins for g in games) / count
            lost = sum(g.coins == 0 for g in games) / count
            print(f"  {spins}번 돌리고 멈추면: 평균 {average:5.1f}코인 (건 것의 {average / bet.coins:.2f}배), 다 잃음 {lost:.0%}")
        for need, name in cfg.REWARD_TIERS:
            games = [play(bet, rng, target=need) for _ in range(count)]
            print(f"  {name} {need}코인까지 도전하면: 성공 {sum(g.coins >= need for g in games) / count:.1%}")


if __name__ == "__main__":
    main()
