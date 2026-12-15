"""릴 움직임: 그림 띠가 위에서 아래로 흐르다가 왼쪽부터 하나씩 덜컥 멈춘다.

띠의 칸 번호는 0, 1, 2가 돌리기 전 화면이고 음수 쪽이 위에서 내려올 그림이다.
scroll만큼 내려왔을 때 화면의 r번째 줄에는 (r - scroll)번 칸이 보인다.
"""
import math
import random

from config import settings as cfg
from core import machine

START_TIME = 0.15        # 돌기 시작할 때 속도가 붙는 시간
BRAKE_TIME = 0.35        # 멈추기 직전 느려지는 시간
SETTLE_TIME = 0.3        # 덜컥 멈춘 뒤 흔들림이 가라앉는 시간


class Reels:
    def __init__(self, before, result, danger=False):
        self.before = before
        self.after = result.grid
        self.stop_times = []
        for col in range(machine.COLS):
            stop = cfg.REEL_FIRST_STOP + cfg.REEL_STOP_GAP * col
            if result.is_six and col >= 3:
                stop += cfg.SIX_SUSPENSE     # 6이 두 개 나온 뒤 잠깐 뜸을 들인다
            self.stop_times.append(stop)
        self.duration = self.stop_times[-1] + SETTLE_TIME
        self._distance = [self._plan_distance(t) for t in self.stop_times]
        self._filler = self._make_filler(danger)

    def stopped(self, t):
        """지금까지 멈춘 릴 수."""
        return sum(t >= stop for stop in self.stop_times)

    def scroll(self, col, t):
        """t초에 내려온 칸 수. 흔들림이 끝나면 정확히 정수 칸에 놓인다."""
        stop, distance = self.stop_times[col], self._distance[col]
        if t >= stop:
            after = t - stop
            return distance + 0.2 * math.exp(-11 * after) * math.sin(24 * after)
        brake = stop - BRAKE_TIME
        if t <= brake:
            return self._cruise(t)
        # 달리던 속도에서 시작해 목표 칸까지 매끄럽게 감속
        u = (t - brake) / BRAKE_TIME
        speed = cfg.REEL_SPEED * BRAKE_TIME
        start = self._cruise(brake)
        return ((2 * u**3 - 3 * u**2 + 1) * start + (u**3 - 2 * u**2 + u) * speed
                + (3 * u**2 - 2 * u**3) * distance + (u**3 - u**2) * speed * 0.2)

    def is_fast(self, col, t):
        return START_TIME < t < self.stop_times[col] - BRAKE_TIME * 0.6

    def symbol(self, col, index):
        if 0 <= index < machine.ROWS:
            return self.before[index][col]
        landed = index + self._distance[col]
        if 0 <= landed < machine.ROWS:
            return self.after[landed][col]
        return self._filler[(index * 7 + col * 13) % len(self._filler)]

    @staticmethod
    def _cruise(t):
        if t < START_TIME:
            return cfg.REEL_SPEED * t * t / (2 * START_TIME)
        return cfg.REEL_SPEED * (t - START_TIME / 2)

    def _plan_distance(self, stop):
        # 멈출 때까지의 거리. 이전 화면과 겹치지 않게 최소한은 지나간다
        ideal = self._cruise(stop - BRAKE_TIME) + cfg.REEL_SPEED * BRAKE_TIME * 0.55
        return max(machine.ROWS + 1, round(ideal))

    @staticmethod
    def _make_filler(danger):
        rng = random.Random()
        names = list(range(len(machine.SYMBOL_NAMES)))
        filler = [rng.choice(names) for _ in range(31)]
        if danger:                       # 666이 나올 수 있을 때는 6이 스쳐 지나간다
            for i in rng.sample(range(31), 3):
                filler[i] = machine.SIX
        return filler
