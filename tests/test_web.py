"""브라우저 버전(slot-machine.html) 검사.

- 페이지가 지금의 config/와 그림으로 만들어져 있는지
- node가 있으면 규칙이 파이썬 버전과 똑같이 움직이는지 (tests/web_check.js)
"""
import base64
import json
import math
import random
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import pygame

from config import settings as cfg
from config import texts
from core import machine, odds
from core.bets import BETS
from core.game import Game, multiply
from tools import build_web
from ui import draw, options
from controls.actions import Action
from ui.app import IDLE_GRID, App
from ui.reels import Reels

CHECK = Path(__file__).resolve().parent / "web_check.js"


class Scripted(random.Random):
    """정해진 난수를 차례로 내놓는다. 웹 검사에도 같은 난수를 준다."""

    def __init__(self, numbers):
        self.numbers = numbers
        self.used = 0
        super().__init__(0)

    def random(self):
        self.used += 1
        return self.numbers[self.used - 1]


def _cells(cells):
    return sorted(r * machine.COLS + c for r, c in cells)


def _pixels(size, draw):
    """pygame이 칠한 점 (y * 크기 + x)."""
    surface = pygame.Surface((size, size), depth=8)
    surface.fill(0)
    draw(surface)
    pitch = surface.get_pitch()          # 한 줄의 바이트 수는 너비보다 클 수 있다
    return [m.start() // pitch * size + m.start() % pitch
            for m in re.finditer(rb"[^\x00]", bytes(surface.get_buffer()))]


def drawings():
    """pygame.draw 로 그린 도형. 웹 버전의 픽셀 도형 함수가 같은 점을 칠해야 한다."""
    rng = random.Random(2)
    cases = []

    def add(kind, size, args, draw):
        cases.append({"kind": kind, "size": size, "args": args, "pixels": _pixels(size, draw)})

    for r in [*range(1, 25), 37, 46, 79]:
        add("circle", 160, [80, 80, r], lambda s, r=r: pygame.draw.circle(s, 1, (80, 80), r))
    lines = [[83, 122, 98, 28], [83, 122, 108, 150], [81, 122, 96, 40], [10, 10, 150, 150], [150, 10, 10, 150],
             [20, 80, 140, 80], [80, 20, 80, 140], [140, 80, 20, 80], [80, 140, 80, 20]]
    lines += [[rng.randint(12, 148) for _ in range(4)] for _ in range(60)]
    for i, (x1, y1, x2, y2) in enumerate(lines):
        width = [11, 8, 3, 4, 2][i % 5] if i < 9 else rng.randint(1, 11)
        add("line", 160, [x1, y1, x2, y2, width],
            lambda s, a=(x1, y1, x2, y2, width): pygame.draw.line(s, 1, a[:2], a[2:4], a[4]))
    polygons = []
    for _ in range(60):                  # 촛불처럼 작은 삼각형
        x, y, size = rng.randint(20, 140), rng.randint(30, 140), rng.choice([1.0, 0.8])
        sway, tall = rng.uniform(-1.3, 1.3), rng.uniform(6, 10) * size
        polygons.append([[x - 3 * size, y - 1], [x + sway, y - tall], [x + 3 * size, y - 1]])
        polygons.append([[x - 1, y], [x + sway * 0.5, y - tall * 0.6], [x + 1, y]])
    for _ in range(40):                  # 화면 밖까지 뻗는 빛줄기
        a = rng.uniform(0, 6.3)
        polygons.append([[80, 70], [80 + 420 * math.cos(a), 70 + 420 * math.sin(a)],
                         [80 + 420 * math.cos(a + 0.24), 70 + 420 * math.sin(a + 0.24)]])
    for _ in range(40):
        polygons.append([[rng.uniform(-40, 200), rng.uniform(-40, 200)] for _ in range(rng.choice([3, 3, 4, 5]))])
    for points in polygons:
        add("polygon", 160, points, lambda s, pts=points: pygame.draw.polygon(s, 1, pts))
    for _ in range(80):                  # 코인
        width = rng.randint(1, 5)
        x, y = rng.uniform(10, 140), rng.uniform(10, 140)
        for rect in ([x - width, y - 4, width * 2 + 1, 10], [x - width, y - 5, width * 2, 9]):
            add("ellipse", 160, rect, lambda s, r=rect: pygame.draw.ellipse(s, 1, r))
    for _ in range(30):
        rect = [rng.uniform(0, 60), rng.uniform(0, 60), rng.randint(1, 90), rng.randint(1, 90)]
        add("ellipse", 160, rect, lambda s, r=rect: pygame.draw.ellipse(s, 1, r))
    boxes = [[1, 1, 238, 158, 2, 4], [1, 1, 240, 160, 1, 5], [5, 5, 58, 22, 0, 4], [5, 5, 58, 22, 1, 4],
             [5, 5, 58, 22, 2, 4], [3, 3, 128, 20, 1, 0]]
    while len(boxes) < 66:               # 테두리가 네모 절반보다 두꺼운 이상한 경우는 게임에 없어서 뺀다
        box = [rng.randint(0, 20), rng.randint(0, 20), rng.randint(2, 90), rng.randint(2, 60),
               rng.choice([0, 0, 1, 2, 3, 5]), rng.randint(0, 14)]
        if box[4] <= min(box[2], box[3]) // 2:
            boxes.append(box)
    for x, y, w, h, width, radius in boxes:
        add("roundRect", 250, [x, y, w, h, width, radius],
            lambda s, a=(x, y, w, h, width, radius): pygame.draw.rect(s, 1, pygame.Rect(a[:4]), a[4], border_radius=a[5]))
    return cases


class _Ear:
    """소리를 내는 대신 이름을 적는다."""

    def __init__(self, heard):
        self.heard = heard

    def play(self, name):
        self.heard.append(name)


class _Lever:
    """정해진 때에 당겨지는 가짜 레버. 잠금을 풀면 적는다."""
    status = "none"

    def __init__(self, heard):
        self.heard, self.pulled = heard, False

    def poll(self):
        pulled, self.pulled = self.pulled, False
        return pulled

    def unlock(self):
        self.heard.append("unlock")


def app_trace(seed=8, lean=1.0, chosen=None, **overrides):
    """같은 난수, 같은 입력으로 App을 8분 동안 움직인 기록 (상태, 코인, 소리, 레버 잠금).
    lean이 1보다 작으면 난수가 1 쪽으로 몰려 666이 드물고 같은 그림이 잘 맞는다 (등수, 목표 코인까지 가 본다).
    chosen 은 F2 설정 화면에서 고른 값(행운, 잭팟 확률 등), overrides 는 settings.py 값. 웹에도 같은 값을 준다."""
    saved = {name: getattr(cfg, name) for name in overrides}
    for name, value in overrides.items():
        setattr(cfg, name, value)
    folder = tempfile.mkdtemp()
    try:
        source, plan = random.Random(seed), random.Random(seed + 1)
        scripted = Scripted([source.random() ** lean for _ in range(100000)])
        heard = []
        lever = _Lever(heard)
        settings = options.Options(Path(folder) / "설정.json")
        settings.values.update(chosen or {})
        settings.apply()
        app = App(folder, scripted, settings, lever)
        app.sounds = _Ear(heard)
        choices = ["PULL"] * 6 + ["STOP"] * 4 + ["LEVER"] * 3 + ["ODDS", "CLOSE", "STATS", "RESET", "LEFT", "RIGHT",
                                                                 "UP", "DOWN", "BET0", "BET1", "BET2", "BET4"]
        if lean < 1:                     # 오래 버티며 계속 돌리는 손님
            choices = ["PULL"] * 12 + ["LEVER"] * 4 + ["STOP", "ODDS", "STATS", "BET1", "BET2"]
        frames, inputs, trace, last = 60 * 60 * 8, [], [], None
        for frame in range(frames):
            if plan.random() < 0.015:
                action = plan.choice(choices)
                inputs.append([frame, action])
                if action == "LEVER":
                    lever.pulled = True
                elif action.startswith("BET"):
                    app.choose_bet(int(action[3:]))
                else:
                    app.handle(Action[action])
            app.update(1 / 60)
            game = app.game
            state = [app.state, app.bet_index, game.coins if game else None, game.spins if game else None,
                     app.shown_coins, app.popped, app.odds_open, app.show_stats, app.danger]
            if heard or state != last:
                trace.append([frame, *state, heard[:]])
                heard.clear()
                last = state
        today = [[r.number, r.coins, r.tier, r.spins, r.reason, r.bet] for r in app.records.today]
        return {"numbers": scripted.numbers[:scripted.used], "inputs": inputs, "frames": frames, "trace": trace,
                "records": today, "settings": overrides, "chosen": chosen or {}}
    finally:
        defaults = options.Options(Path(folder) / "없는 설정.json")     # 설정 화면 값도 처음으로
        defaults.apply()
        for name, value in saved.items():
            setattr(cfg, name, value)
        shutil.rmtree(folder, ignore_errors=True)


def scalings():
    """pygame.transform.scale 이 고른 원래 점과 smoothscale 결과. 웹 버전이 같은 점을 골라야 한다."""
    rng = random.Random(5)
    nearest, smooth = [], []
    sizes = [(40, 40, 51, 51), (40, 40, 45, 45), (46, 46, 67, 67), (46, 46, 47, 47), (60, 60, 310, 310), (88, 13, 132, 20),
             (10, 3, 7, 2), (113, 16, 56, 8)]
    sizes += [(rng.randint(1, 60), rng.randint(1, 60), rng.randint(1, 140), rng.randint(1, 140)) for _ in range(40)]
    for sw, sh, dw, dh in sizes:
        source = pygame.Surface((sw, sh))
        for x in range(sw):
            for y in range(sh):
                source.set_at((x, y), (x, y, 0))
        image = pygame.transform.scale(source, (dw, dh))
        nearest.append([sw, sh, dw, dh, [image.get_at((x, 0)).r for x in range(dw)], [image.get_at((0, y)).g for y in range(dh)]])
    for _ in range(25):
        sw, sh = rng.randint(2, 12), rng.randint(2, 12)
        dw, dh = rng.choice([sw, rng.randint(sw + 1, 50)]), rng.choice([sh, rng.randint(sh + 1, 50)])
        source = pygame.Surface((sw, sh), pygame.SRCALPHA)
        pixels = [rng.randint(0, 255) for _ in range(sw * sh * 4)]
        for i in range(sw * sh):
            source.set_at((i % sw, i // sw), pixels[i * 4:i * 4 + 4])
        image = pygame.transform.smoothscale(source, (dw, dh))
        smooth.append([sw, sh, dw, dh, pixels, [v for y in range(dh) for x in range(dw) for v in image.get_at((x, y))]])
    vignette = draw.Painter._make_vignette()
    rgb = pygame.image.tobytes(vignette, "RGB")
    return {"nearest": nearest, "smooth": smooth, "vignette": base64.b64encode(rgb).decode()}


def formats():
    """숫자를 글자로 바꾼 결과. 파이썬 반올림(딱 절반이면 짝수 쪽)과 같아야 한다."""
    rng = random.Random(4)
    values = [0.125, 0.375, 1.005, 1.115, 2.675, 3.125, 5.625, 0.0125, 0.1225, 1.015625, 0.0005, 0.00025, 0.15,
              0.2, 0.7, 0.29, 0.07, 0.585, 12.25, 0.999, 0.0001, 3.375, 7.59375, 1.0, 999.0]
    bonuses = [n / 10 for n in range(31)]
    for _ in range(300):
        lines = [(rng.choice([1.5, 2, 3, 5]) + rng.choice(bonuses)) * rng.choice([1, 2]) for _ in range(rng.randint(1, 4))]
        values.append(math.prod(lines))
    values += [rng.uniform(0, 1) for _ in range(200)] + [rng.randint(0, 4000) / 40000 for _ in range(200)]
    return [[v, draw.number(v), draw.percent(v), f"{v:.0%}", f"{v:.2f}", f"{v:g}"] for v in values]


def fills():
    """config/texts.py 의 fill 과 같은 결과가 나와야 하는 글자들."""
    values = {"코인": 123, "큰수": 12345, "확률": "15%", "배팅": 10, "평균": "1.25"}
    templates = ["{코인}코인", "  {코인}  ", "{코인:>5}|", "{코인:05d}", "{큰수:,}", "{확률:^9}|", "{배팅}x{배팅}",
                 "{{코인}}", "{코인}}", "{코인", "{없음}", "{0}", "{}", "{코인!r}", "{확률!r}", "{코인:.1f}",
                 "{코인:+d}", "{코인:*<6}", "{코인:=+7}", "{평균:.2}", "{코인:.2}", "{코인:s}", "{확률:d}",
                 "{확률:5}|", "{코인:5}|", "{코인:%}", "{코인:.0%}", "{코인:f}", "{코인:010.2f}", "{코인:-^9}",
                 "{코인!x}", "", "괄호 없음", "}{", "{코인}{확률}{배팅}", "{큰수:_}", "{코인: d}"]
    return [[t, texts.fill(t, **values)] for t in templates], values


def shown_all():
    """설정의 모든 값이 화면에 보이는 글."""
    settings = options.Options(Path(tempfile.gettempdir()) / "없는 설정 파일.json")
    out = []
    try:
        for key, row in options.ROWS.items():
            for choice in row.choices:
                settings.values[key] = choice
                settings.apply()
                out.append([key, choice, settings.shown(key)])
                settings.values[key] = row.default
                settings.apply()
    finally:
        settings.values = settings.defaults()
        settings.apply()
    return out


def answers():
    """웹 검사에 줄 파이썬 쪽 정답."""
    rng = random.Random(1)
    wins = []
    for i in range(4000):
        grid = machine.roll_grid(rng, i % 10 if i % 10 < 9 else 15)
        if i % 7 == 0:                   # 666 칸이 섞인 화면
            for r, c in rng.sample(machine.ALL_CELLS, rng.randint(1, 4)):
                grid[r][c] = machine.SIX
        bet = BETS[i % len(BETS)]
        win = machine.find_win(grid, bet.bonus)
        expected = None if win is None else [[line.kind, line.symbol, line.multiplier, _cells(line.cells)] for line in win.lines]
        wins.append({"grid": grid, "bonus": bet.bonus, "expected": expected})

    cases = [(10, 1.5), (15, 1.5), (23, 2.25), (50, 3.61), (999, 2), (7, 0.5), (33, 1.7)]
    multiplies = [[coins, m, 999, multiply(coins, m, 999)] for coins, m in cases]

    reels = []
    for is_six in (False, True):
        result = type("Result", (), {"grid": IDLE_GRID, "is_six": is_six})()
        r = Reels(IDLE_GRID, result)
        times = [round(t * 0.037, 3) for t in range(int(r.duration / 0.037) + 2)]
        reels.append({"isSix": is_six, "stops": r.stop_times, "distance": r._distance,
                      "scroll": [[col, t, r.scroll(col, t)] for col in range(machine.COLS) for t in times]})

    # 같은 난수로 여러 판 (잭팟과 행운이 자주 나오게 해서 그쪽도 비교한다)
    saved = cfg.JACKPOT_CHANCE, cfg.LUCKY_CHANCE
    cfg.JACKPOT_CHANCE, cfg.LUCKY_CHANCE = 0.03, 0.4
    try:
        source = random.Random(5)
        scripted = Scripted([source.random() for _ in range(400000)])
        games = []
        for n in range(600):
            index, spins = n % len(BETS), 1 + n % 6
            game, last = Game(scripted, BETS[index]), None
            while not game.is_over and game.spins < spins:
                last = game.pull()
            if not game.is_over:
                game.stop()
            games.append([index, spins, game.coins, game.spins, game.end_reason, last.grid])
        replay = {"numbers": scripted.numbers[:scripted.used], "used": scripted.used, "games": games,
                  "jackpot": cfg.JACKPOT_CHANCE, "lucky": cfg.LUCKY_CHANCE}
    finally:
        cfg.JACKPOT_CHANCE, cfg.LUCKY_CHANCE = saved

    estimate = odds.Estimate()
    while not estimate.is_ready:
        estimate.work(2000)
    settings = options.Options(Path(tempfile.gettempdir()) / "없는 설정 파일.json")
    return {
        "wins": wins,
        "multiply": multiplies,
        "idle": IDLE_GRID,
        "reels": reels,
        "replay": replay,
        "best": [estimate.best_return(bet) for bet in BETS],
        "shapes": estimate.shape_odds(),
        "symbols": odds.symbol_odds(),
        "optionKeys": list(options.ROWS),
        "optionChoices": [[key, row.choices, row.default] for key, row in options.ROWS.items()],
        "shown": {key: settings.shown(key) for key in options.ROWS},
        "shownAll": shown_all(),
        "drawings": drawings(),
        "formats": formats(),
        "scalings": scalings(),
        "appTraces": [app_trace(), app_trace(20, 0.2),
                      app_trace(30, chosen={"luck": 0.5, "jackpot": 0.05}, PITY_AFTER_MISSES=1, PITY_LUCK=5)],
        "fills": fills(),
    }


class WebTest(unittest.TestCase):
    def test_page_is_built_from_current_files(self):
        self.assertTrue(build_web.OUTPUT.exists(), "python -m tools.build_web 으로 slot-machine.html 을 만드세요")
        self.assertEqual(build_web.OUTPUT.read_text(encoding="utf-8"), build_web.build(),
                         "config/ 나 그림이 바뀌었습니다. python -m tools.build_web 으로 다시 만드세요")

    @unittest.skipUnless(shutil.which("node"), "node가 없으면 건너뜀")
    def test_sounds_are_put_in_like_python(self):
        """효과음은 파이썬 버전처럼 wav, ogg, mp3 순서로 하나만 들어간다. 없는 것은 빠진다."""
        folder = Path(tempfile.mkdtemp())
        saved = build_web.SOUNDS
        try:
            (folder / "spin.mp3").write_bytes(b"mp3")
            (folder / "spin.wav").write_bytes(b"wav")
            (folder / "six.ogg").write_bytes(b"ogg")
            (folder / "README.txt").write_text("x", encoding="utf-8")
            build_web.SOUNDS = folder
            sounds = build_web._sounds()
            self.assertEqual(sorted(sounds), ["six", "spin"])
            self.assertEqual(sounds["spin"], "data:audio/wav;base64," + base64.b64encode(b"wav").decode())
            self.assertTrue(sounds["six"].startswith("data:audio/ogg;base64,"))
            self.assertIn('"spin": "data:audio/wav', build_web.build())
        finally:
            build_web.SOUNDS = saved
            shutil.rmtree(folder, ignore_errors=True)

    def test_rules_match_python(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "answers.json"
            path.write_text(json.dumps(answers(), ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(["node", str(CHECK), str(build_web.OUTPUT), str(path)], capture_output=True,
                                    text=True, encoding="utf-8", timeout=600)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith("OK"), result.stdout)


if __name__ == "__main__":
    unittest.main()
