"""화면 그리기. 640x360의 작은 그림판에 그린 뒤 크게 늘려 거친 픽셀 느낌을 낸다."""
import math
import random
from pathlib import Path

import pygame

from config import settings as cfg
from config import texts
from config.texts import fill
from controls import lever as lever_module
from controls.actions import Action
from core import machine, odds, rewards
from core.bets import BETS
from ui import options

IMAGES = Path(__file__).resolve().parent.parent / "assets" / "images"
SIZE = (640, 360)

# 릴
CELL_W, CELL_H = 46, 50
GRID = pygame.Rect(205, 74, CELL_W * machine.COLS, CELL_H * machine.ROWS)

# 기계에 붙은 표시창과 버튼
COIN_BOX = pygame.Rect(216, 10, 209, 40)
MESSAGE_BOX = pygame.Rect(182, 246, 277, 43)
PULL_BUTTON = pygame.Rect(178, 307, 128, 44)
STOP_BUTTON = pygame.Rect(334, 307, 128, 44)
LEVER = pygame.Rect(472, 50, 50, 210)
ODDS_BUTTON = pygame.Rect(22, 282, 128, 20)
ODDS_PANEL = pygame.Rect(3, 8, 168, 344)
MONITOR = pygame.Rect(531, 95, 103, 123)
MENU_BUTTON = pygame.Rect(566, 340, 70, 16)
MENU_PANEL = pygame.Rect(150, 3, 340, 240)
MENU_ROWS = pygame.Rect(158, 33, 324, 190)
MENU_HEAD = pygame.Rect(150, 3, 340, 28)          # 누르면 다음 장
MENU_STEP = MENU_ROWS.h / max(12, max(len(rows) for _, rows in options.PAGES) + 1)
BET_BOXES = [pygame.Rect(GRID.centerx - 33 * len(BETS) + 66 * i + 4, GRID.y + 64, 58, 22) for i in range(len(BETS))]
MENU_VALUE_X = 312

CANDLES = [(590, 293, 1.0), (612, 307, 0.8), (40, 303, 1.0), (64, 315, 0.8)]
EYES = [(498, 64), (8, 320), (610, 66), (505, 322), (120, 44), (560, 268), (150, 326), (28, 46)]
# '더 무섭게'에서 더 뜨는 눈
MORE_EYES = [(590, 246), (14, 246), (520, 30), (70, 30), (618, 226), (486, 344), (168, 250), (612, 18),
             (10, 58), (540, 340), (156, 8), (466, 8)]

BLACK, WHITE, DIM, BLUE = (0, 0, 0), (245, 238, 220), (150, 128, 110), (120, 190, 255)
ORANGE, AMBER, RED = (255, 140, 30), (255, 196, 70), (255, 48, 36)
GREEN, PINK, INK = (90, 235, 110), (255, 60, 200), (34, 16, 8)
DARK_RED, PHOSPHOR, PHOSPHOR_DIM = (112, 8, 8), (130, 255, 150), (60, 140, 76)

LINE_COLORS = [PINK, (80, 215, 255), (120, 255, 120), (255, 170, 50)]    # 터진 순서대로 쓰는 네온 색

SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
            "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def number(value):
    return f"{round(value, 2):g}"


def percent(value):
    return f"{value * 100:.2f}%" if 0 < value < 0.001 else f"{value * 100:.1f}%"


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ease_out(t):
    return 1 - (1 - min(1.0, max(0.0, t))) ** 3


def radial(radius, color):
    """가운데가 밝은 빛 번짐. 더하기(BLEND_RGB_ADD)로 겹쳐 쓴다."""
    surface = pygame.Surface((radius * 2, radius * 2))
    for r in range(radius, 0, -2):
        pygame.draw.circle(surface, mix(BLACK, color, (1 - r / radius) ** 2), (radius, radius), r)
    return surface


# 레버 상태를 알려주는 글자
LEVER_TEXT = {lever_module.NONE: texts.LEVER_NONE, lever_module.CONNECTED: texts.LEVER_CONNECTED,
              lever_module.LOST: texts.LEVER_LOST, lever_module.JAM: texts.LEVER_JAM}


class Painter:
    def __init__(self):
        self.canvas = pygame.Surface(SIZE)
        self._texts, self._fonts, self._buffers = {}, {}, {}
        self._mood = 0.0                 # 방이 붉어진 정도 (천천히 따라간다)
        self._slide = 0.0                # 확률판이 나온 정도
        self._last_clock = 0.0
        load = self._load
        self.room = load("room").convert()
        self.board = load("odds_board").convert()
        self.grain = load("grain").convert()
        self.ball = load("lever_ball")
        self.buttons = {Action.PULL: load("button_pull"), Action.STOP: load("button_stop")}
        files = [symbol[2] for symbol in cfg.SYMBOLS]
        self.symbols = {i: load(name) for i, name in enumerate(files)}
        self.symbols[machine.SIX] = load("six")
        self.small = [load(name + "_small") for name in files]
        self.blurred = {key: self._blur(image) for key, image in self.symbols.items()}
        self.dimmed = {key: self._dim(image, 70) for key, image in self.symbols.items()}
        self.candle_glow = radial(46, (92, 48, 14))
        self.win_glow = radial(150, (96, 62, 16))
        self.six_glow = radial(190, (130, 8, 4))
        self.edge = self._make_edge()
        self.vignette = self._make_vignette()
        self._big = self._bright = self._scary = self._flashy = False
        self._lever_pos = 0.0            # 화면 속 레버가 실제 봉을 부드럽게 따라간다
        self.scanlines = self._make_scanlines()

    # ================================================================ 공개
    def draw(self, app, window):
        dt = max(0.0, min(0.1, app.clock - self._last_clock))
        self._last_clock = app.clock
        self._mood += (app.danger - self._mood) * min(1, dt * 3)
        self._slide += ((1 if app.odds_open else 0) - self._slide) * min(1, dt * 14)
        self._lever_pos += ((app.lever.position or 0.0) - self._lever_pos) * min(1, dt * 25)
        self._big, self._bright, self._scary, self._flashy = map(
            app.options.is_on, ("big_text", "bright", "scary", "flashy"))

        self._room(app)
        self._paper(app)
        self._monitor(app)
        self._coins(app)
        self._lamps(app)
        self._reels(app)
        self._frame(app)
        self._message(app)
        self._buttons(app)
        self._lever(app)
        self._effects(app)
        if app.state == "attract":
            self._attract(app)
        elif app.state == "result":
            self._game_over(app) if app.result.is_six else self._prize(app)
        self._odds(app)
        if app.show_stats:
            self._stats(app)
        if app.menu_open:
            self._menu(app)
        warning = app.records.warning or LEVER_TEXT.get(app.lever_trouble, "")
        self._text(warning, RED, (320, 354), shadow=BLACK, fit=SIZE[0] - 20)
        if self._bright:
            self._brighten()
        if not self._big:                # 또렷하게 볼 때는 줄무늬와 잡티를 뺀다
            self.canvas.blit(self.scanlines, (0, 0))
            self._film(app)
        self._present(app, window)

    def _point(self, pos, window_size):
        scale, left, top = self._fit(window_size)
        return (pos[0] - left) / scale, (pos[1] - top) / scale

    def menu_at(self, app, pos, window_size):
        """설정 화면에서 누른 (줄 번호, 동작). 왼쪽 화살표 쪽을 누르면 이전 값으로."""
        point = self._point(pos, window_size)
        if not MENU_PANEL.collidepoint(point):
            return None, Action.CLOSE
        if MENU_HEAD.collidepoint(point):
            return None, Action.ODDS
        row = int((point[1] - MENU_ROWS.y) / MENU_STEP)
        if not MENU_ROWS.collidepoint(point) or row > len(app.menu_rows):
            return None, None
        return row, Action.LEFT if MENU_VALUE_X - 8 < point[0] < MENU_VALUE_X + 18 else Action.RIGHT

    def bet_at(self, app, pos, window_size):
        """대기 화면에서 누른 배팅 번호. 배팅이 아닌 곳이면 None."""
        if app.state != "attract" or app.odds_open:
            return None
        point = self._point(pos, window_size)
        return next((i for i, box in enumerate(BET_BOXES) if box.collidepoint(point)), None)

    def button_at(self, app, pos, window_size):
        """마우스나 터치로 누른 곳의 동작."""
        point = self._point(pos, window_size)
        if app.state == "attract" and MENU_BUTTON.collidepoint(point):
            return Action.MENU
        if app.odds_open and ODDS_PANEL.collidepoint(point):
            return Action.ODDS
        for rect, action in ((PULL_BUTTON, Action.PULL), (LEVER, Action.PULL),
                             (STOP_BUTTON, Action.STOP), (ODDS_BUTTON, Action.ODDS)):
            if rect.collidepoint(point):
                return action
        return None

    # ================================================================ 준비
    @staticmethod
    def _load(name):
        return pygame.image.load(str(IMAGES / f"{name}.png")).convert_alpha()

    @staticmethod
    def _dim(image, level):
        copy = image.copy()
        copy.fill((level, level, level, 255), special_flags=pygame.BLEND_RGBA_MULT)
        return copy

    @staticmethod
    def _blur(image):
        """빠르게 내려올 때 쓰는 세로로 번진 그림."""
        reach = 14
        out = pygame.Surface((image.get_width(), image.get_height() + reach * 2), pygame.SRCALPHA)
        ghost = image.copy()
        ghost.fill((255, 255, 255, 62), special_flags=pygame.BLEND_RGBA_MULT)
        for dy in range(-reach, reach + 1, 4):
            out.blit(ghost, (0, reach + dy))
        return out

    @staticmethod
    def _make_edge():
        """릴이 둥근 통처럼 보이게 위아래를 어둡게."""
        surface = pygame.Surface(GRID.size, pygame.SRCALPHA)
        reach = 26
        for i in range(reach):
            alpha = round(225 * (1 - i / reach) ** 1.6)
            pygame.draw.line(surface, (0, 0, 0, alpha), (0, i), (GRID.w, i))
            pygame.draw.line(surface, (0, 0, 0, alpha), (0, GRID.h - 1 - i), (GRID.w, GRID.h - 1 - i))
        return surface

    @staticmethod
    def _make_vignette():
        """화면 가장자리에서 조여 오는 붉은 어둠."""
        small = pygame.Surface((64, 36))
        for x in range(64):
            for y in range(36):
                far = math.hypot((x - 31.5) / 32, (y - 17.5) / 18)
                small.set_at((x, y), mix(BLACK, (150, 6, 4), min(1, max(0, far - 0.62) / 0.7) ** 1.5))
        return pygame.transform.smoothscale(small, SIZE)

    @staticmethod
    def _make_scanlines():
        surface = pygame.Surface(SIZE, pygame.SRCALPHA)
        for y in range(0, SIZE[1], 2):
            pygame.draw.line(surface, (0, 0, 0, 34), (0, y), (SIZE[0], y))
        return surface

    # ================================================================ 도구
    @staticmethod
    def _fit(window_size):
        scale = max(0.05, min(window_size[0] / SIZE[0], window_size[1] / SIZE[1]))
        return (scale, (window_size[0] - SIZE[0] * scale) / 2,
                (window_size[1] - SIZE[1] * scale) / 2)

    def _font(self, size):
        if size not in self._fonts:
            path = next(filter(None, map(pygame.font.match_font, cfg.PIXEL_FONTS + cfg.FALLBACK_FONTS)), None)
            self._fonts[size] = pygame.font.Font(path, size)
        return self._fonts[size]

    def _text_image(self, text, color, size, zoom, bold):
        key = (text, color, size, zoom, bold)
        if key not in self._texts:
            if len(self._texts) > 600:
                self._texts.clear()
            image = self._font(size).render(text, False, color)
            if bold:
                thick = pygame.Surface((image.get_width() + 1, image.get_height()), pygame.SRCALPHA)
                thick.blit(image, (0, 0))
                thick.blit(image, (1, 0))
                image = thick
            if zoom != 1:
                image = pygame.transform.scale(
                    image, (round(image.get_width() * zoom), round(image.get_height() * zoom)))
            self._texts[key] = image
        return self._texts[key]

    def _text(self, text, color, pos, anchor="center", size=12, zoom=1, bold=False, shadow=None, target=None, fit=None,
              grow=True):
        """fit을 주면 그 너비를 넘지 않게 글자를 줄인다. grow=False면 큰 글자 설정에서도 키우지 않는다."""
        if not text:
            return
        target = target or self.canvas
        if self._big and fit:            # 자리가 있을 때만 커지고 없으면 아래에서 도로 줄어든다
            if size == 12 and grow:
                size, bold = 16, True
            if color == DIM:
                color = (205, 184, 164)
        image = self._text_image(text, color, size, zoom, bold)
        while fit and image.get_width() > fit and (zoom > 1 or size > 12 or bold and size == 12):
            if zoom > 1:
                zoom = max(1, zoom - 0.5)
            elif size > 16:
                size = 16
            else:
                size, bold = 12, False
            image = self._text_image(text, color, size, zoom, bold)
        if fit and image.get_width() > fit:          # 가장 작은 글자로도 넘치면 눌러 담는다
            zoom = zoom * fit / image.get_width()
            image = self._text_image(text, color, size, zoom, bold)
        rect = image.get_rect(**{anchor: pos})
        if shadow is not None:
            reach = max(1, round(zoom))
            dark = self._text_image(text, shadow, size, zoom, bold)
            for dx, dy in ((-reach, 0), (reach, 0), (0, -reach), (0, reach), (reach, reach)):
                target.blit(dark, rect.move(dx, dy))
        target.blit(image, rect)

    @staticmethod
    def _words(app):
        """지금 고른 말투로 글자를 꺼내는 함수."""
        return lambda name, **values: app.options.word(name, app.lever.connected, **values)

    def _add(self, light, center, strength=1.0):
        """빛을 더한다."""
        if strength <= 0:
            return
        if strength < 0.99:
            light = light.copy()
            v = round(255 * strength)
            light.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        self.canvas.blit(light, light.get_rect(center=center), special_flags=pygame.BLEND_RGB_ADD)

    def _shade(self, alpha, rect=None, color=BLACK):
        rect = rect or self.canvas.get_rect()
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        layer.fill((*color, alpha))
        self.canvas.blit(layer, rect)

    # ================================================================ 방
    def _room(self, app):
        t = app.clock
        self.canvas.blit(self.room, (0, 0))
        # 전등이 가끔 깜빡이고, 위험할수록 자주 깜빡이며 방이 붉어진다
        power = 0.95 + 0.05 * math.sin(t * 2.1) * math.sin(t * 5.3)
        often = 1.2 if self._scary else 0.7
        if math.sin(t * 0.9) + math.sin(t * 2.3) > 1.8 - often * self._mood:
            power *= 0.72 + 0.28 * (int(t * 22) % 2)
        red = self._mood
        if self._scary:
            red = min(1.0, 0.2 + red * 1.1)
            power *= 0.86
        tint = (power, power * (1 - 0.5 * red), power * (1 - 0.58 * red))
        self.canvas.fill([round(255 * v) for v in tint], special_flags=pygame.BLEND_RGB_MULT)

        # 위험해지면 어둠 속에서 눈이 하나씩 떠진다
        eyes = EYES + MORE_EYES if self._scary else EYES
        for i, (x, y) in enumerate(eyes):
            if red * len(eyes) > i + 0.5 and math.sin(t * 1.3 + i * 2.1) > -0.93:
                for dx in (0, 7):
                    pygame.draw.rect(self.canvas, (255, 40, 24), (x + dx, y, 3, 2))
                    self.canvas.set_at((x + dx + 1, y), (255, 190, 90))
        if self._scary:                  # 심장 박동처럼 가장자리가 조여 온다
            beat = max(0, math.sin(t * (3 + 3 * self._mood))) ** 3
            self._add(self.vignette, (320, 180), min(1, 0.25 + 0.45 * self._mood + 0.3 * beat * self._mood))

        for i, (x, y, size) in enumerate(CANDLES):
            sway = math.sin(t * 7 + i * 2) * 0.8 + math.sin(t * 13 + i) * 0.5
            tall = (8 + 2 * math.sin(t * 9 + i * 3)) * size
            self._add(self.candle_glow, (x, y - 4), 0.75 + 0.2 * math.sin(t * 8 + i * 1.7))
            pygame.draw.polygon(self.canvas, ORANGE, [(x - 3 * size, y - 1), (x + sway, y - tall), (x + 3 * size, y - 1)])
            pygame.draw.polygon(self.canvas, (255, 236, 150), [(x - 1, y), (x + sway * 0.5, y - tall * 0.6), (x + 1, y)])

    # ================================================================ 배수표와 보상표
    def _paper(self, app):
        self._text(texts.PAYTABLE_TITLE, INK, (86, 78), size=16, bold=True, fit=130)
        pygame.draw.line(self.canvas, INK, (24, 90), (148, 90))
        bet, rows = app.game.bet if app.game else app.bet, {}
        for kind in cfg.MULTIPLIERS:
            rows.setdefault(bet.multiplier(kind), []).append(kind)
        y = 106
        for multiplier, kinds in rows.items():
            for i, kind in enumerate(kinds):
                self._shape_icon(kind, 24 + i * 28, y)
            self._text("×" + number(multiplier), DARK_RED, (146, y), "midright", 16, bold=True)
            y += 26
        self._shape_icon("jackpot", 24, y)
        self._text(fill(texts.PAYTABLE_JACKPOT, 최고코인=cfg.MAX_COINS), DARK_RED, (146, y), "midright", 16,
                   bold=True, fit=92)
        y += 22
        self._text(fill(texts.PAYTABLE_BONUS, 그림=cfg.BONUS_SYMBOL, 배수=number(cfg.BONUS_MULTIPLIER)), INK, (85, y),
                   fit=142)
        self._text(texts.PAYTABLE_COMBO, DARK_RED, (85, y + 14), fit=142)
        pygame.draw.rect(self.canvas, (40, 22, 16), ODDS_BUTTON)
        pygame.draw.rect(self.canvas, (150, 84, 50), ODDS_BUTTON, 1)
        self._text(texts.ODDS_BUTTON, AMBER, ODDS_BUTTON.center, fit=ODDS_BUTTON.w - 6)

    def _shape_icon(self, kind, x, y):
        cells = machine.ALL_CELLS if kind == "jackpot" else \
            [cells for name, cells in machine.SHAPES if name == kind][{"line3": 1, "column": 2}.get(kind, 0)]
        if kind in ("line3", "line4", "line5"):
            cells = [(1, c) for _, c in cells]
        for r, c in machine.ALL_CELLS:
            rect = (x + c * 5, y - 7 + r * 5, 4, 4)
            pygame.draw.rect(self.canvas, DARK_RED if (r, c) in cells else (140, 112, 74), rect)

    def _monitor(self, app):
        box = MONITOR
        coins = app.shown_coins if app.game else 0
        current = rewards.tier_for(coins)
        self._text(texts.REWARD_TITLE, PHOSPHOR_DIM, (box.centerx, box.y + 12), fit=box.w - 8)
        y = box.y + 34
        for need, name in reversed(cfg.REWARD_TIERS):
            active = name == current
            if active:
                pygame.draw.rect(self.canvas, PHOSPHOR, (box.x + 5, y - 10, box.w - 10, 20))
            color = (6, 30, 12) if active else PHOSPHOR
            self._text(name, color, (box.x + 11, y), "midleft", 16, bold=True)
            self._text(str(need), color, (box.right - 11, y), "midright", 16, bold=True)
            y += 23
        sweep = box.y + int(app.clock * 34) % box.h
        self._shade(26, pygame.Rect(box.x, sweep, box.w, min(7, box.bottom - sweep)), PHOSPHOR)

    # ================================================================ 기계
    def _coins(self, app):
        color, text = ORANGE, str(app.shown_coins)
        if app.state == "reveal" and app.result.is_six:
            color = RED
        elif app.state == "reveal" and app.result.win:
            color = AMBER if int(app.time * 14) % 2 else (255, 240, 190)
        self._text(texts.COIN_LABEL, mix(BLACK, color, 0.75), (COIN_BOX.x + 12, COIN_BOX.centery), "midleft", 16,
                   bold=True, fit=96)
        width, gap = 20, 8
        x = COIN_BOX.right - 14 - 3 * width - 2 * gap
        for digit in text.rjust(3):
            self._digit(digit, x, COIN_BOX.y + 5, width, 30, color)
            x += width + gap

    def _digit(self, digit, x, y, w, h, color):
        t, half = 4, h // 2
        bars = {"a": (x + 2, y, w - 4, t), "g": (x + 2, y + half - 2, w - 4, t), "d": (x + 2, y + h - t, w - 4, t),
                "f": (x, y + 2, t, half - 3), "b": (x + w - t, y + 2, t, half - 3),
                "e": (x, y + half + 1, t, half - 3), "c": (x + w - t, y + half + 1, t, half - 3)}
        lit = SEGMENTS.get(digit, "")
        for name, rect in bars.items():
            pygame.draw.rect(self.canvas, color if name in lit else mix(BLACK, color, 0.09), rect)

    def _lamps(self, app):
        """돌린 횟수를 세는 전구. 666 확률이 높을수록 붉다."""
        spins = app.game.spins if app.game else 0
        gap = 232 / cfg.MAX_SPINS
        risks = (app.game.bet if app.game else app.bet).risk_table()
        for i, risk in enumerate(risks):
            color = GREEN if risk == 0 else mix((255, 190, 50), (255, 20, 10), risk / cfg.RISK_MAX)
            is_next = app.state == "decide" and i == spins
            lit = i < spins or (is_next and int(app.clock * 4) % 2) or \
                (app.state == "attract" and int(app.clock * 10) % cfg.MAX_SPINS == i)
            center = (round(204 + gap * (i + 0.5)), 60)
            pygame.draw.circle(self.canvas, (14, 5, 4), center, 4)
            pygame.draw.circle(self.canvas, color if lit else mix(BLACK, color, 0.22), center, 3)
            if lit:
                self.canvas.set_at((center[0] - 1, center[1] - 1), WHITE)

    def _reels(self, app):
        self.canvas.set_clip(GRID)
        pygame.draw.rect(self.canvas, (9, 5, 7), GRID)
        if app.state == "spin":
            self._moving_reels(app)
        elif app.state == "attract":
            self._drifting_reels(app)
        else:
            self._still_reels(app)
        self.canvas.blit(self.edge, GRID)
        # 릴 사이의 가는 세로줄
        for col in range(1, machine.COLS):
            x = GRID.x + col * CELL_W
            pygame.draw.line(self.canvas, (116, 52, 14), (x, GRID.y), (x, GRID.bottom))
        self.canvas.set_clip(None)

    def _put(self, image, col, y):
        rect = image.get_rect(center=(GRID.x + col * CELL_W + CELL_W // 2, round(y)))
        self.canvas.blit(image, rect)

    def _strip(self, col, scroll, symbol_at, images):
        """scroll칸만큼 내려온 그림 띠."""
        first = math.floor(-scroll) - 1
        for index in range(first, first + machine.ROWS + 3):
            self._put(images[symbol_at(index)], col, GRID.y + (index + scroll + 0.5) * CELL_H)

    def _moving_reels(self, app):
        reels = app.reels
        for col in range(machine.COLS):
            images = self.blurred if reels.is_fast(col, app.time) else self.symbols
            self._strip(col, reels.scroll(col, app.time), lambda i: reels.symbol(col, i), images)
            since = app.time - reels.stop_times[col]
            if 0 <= since < 0.14:        # 덜컥 멈추는 순간 번쩍
                rect = pygame.Rect(GRID.x + col * CELL_W, GRID.y, CELL_W, GRID.h)
                v = round(70 * (1 - since / 0.14))
                self.canvas.fill((v, round(v * 0.6), round(v * 0.25)), rect, special_flags=pygame.BLEND_RGB_ADD)

    def _drifting_reels(self, app):
        count = len(machine.SYMBOL_NAMES)
        for col in range(machine.COLS):
            speed = 0.5 + 0.17 * (col * 2 % 5)
            self._strip(col, app.clock * speed, lambda i: (i * 3 + col * 2 + i // count) % count, self.dimmed)

    def _still_reels(self, app):
        win = app.result.win
        lines = win.lines[:app.popped] if win else ()
        cells = {cell for line in lines for cell in line.cells}      # 지금까지 터진 칸
        fresh = set()
        if lines and app.state == "reveal" and app.pop_age < 0.22:
            fresh, swell = set(lines[-1].cells), 1 + 0.45 * (1 - app.pop_age / 0.22)
        for r in range(machine.ROWS):
            for col in range(machine.COLS):
                symbol = app.grid[r][col]
                y = GRID.y + (r + 0.5) * CELL_H
                if app.state == "result":
                    self._put(self.dimmed[symbol], col, y)
                elif (r, col) in fresh:      # 방금 터진 그림은 커졌다 돌아온다
                    image = self.symbols[symbol]
                    size = [round(v * swell) for v in image.get_size()]
                    self._put(pygame.transform.scale(image, size), col, y)
                elif (r, col) in cells:
                    self._put(self.symbols[symbol], col, y - 3 * abs(math.sin(app.clock * 7 + col * 0.6)))
                elif win or (app.result.is_six and symbol != machine.SIX):
                    self._put(self.dimmed[symbol], col, y)
                elif symbol == machine.SIX:
                    self._put(self.symbols[symbol], col, y + random.choice((-1, 0, 1)))
                else:
                    self._put(self.symbols[symbol], col, y)
        if win and not win.is_jackpot and app.state in ("reveal", "decide"):
            for i, line in enumerate(lines):
                self._win_line(line, LINE_COLORS[i % len(LINE_COLORS)], flash=int(app.clock * 8) % 2)
        if fresh:                        # 터지는 순간 칸이 번쩍인다
            v = round(150 * (1 - app.pop_age / 0.22))
            for r, c in fresh:
                self.canvas.fill((v, round(v * 0.8), round(v * 0.5)),
                                 (GRID.x + c * CELL_W, GRID.y + r * CELL_H, CELL_W, CELL_H),
                                 special_flags=pygame.BLEND_RGB_ADD)

    def _win_line(self, line, color, flash):
        """맞은 그림을 잇는 네온 선. 그림을 가리지 않게 가로는 아래쪽, 세로는 오른쪽으로 지나간다."""
        cells = sorted(line.cells, key=lambda cell: (cell[1], cell[0]))
        if line.kind == "column":
            x = GRID.x + cells[0][1] * CELL_W + CELL_W - 4
            points = [(x, GRID.y + 6), (x, GRID.bottom - 6)]
        else:
            points = [(GRID.x + c * CELL_W + CELL_W // 2, GRID.y + r * CELL_H + CELL_H // 2 + 22) for r, c in cells]
            points = [(points[0][0] - 18, points[0][1]), *points, (points[-1][0] + 18, points[-1][1])]
        pygame.draw.lines(self.canvas, mix(BLACK, color, 0.4), False, points, 4)
        pygame.draw.lines(self.canvas, mix(color, WHITE, 0.6) if flash else color, False, points, 2)

    def _frame(self, app):
        color = ORANGE
        if app.state in ("reveal", "decide") and app.result.win:
            color = AMBER if int(app.clock * 6) % 2 else ORANGE
        waiting_third_six = app.state == "spin" and app.result.is_six and app.stopped_reels >= 3
        if waiting_third_six or (app.state in ("reveal", "result") and app.result.is_six):
            color = RED if int(app.clock * 12) % 2 else DARK_RED
        box = GRID.inflate(8, 8)
        pygame.draw.rect(self.canvas, mix(BLACK, color, 0.35), box.inflate(2, 2), 1, border_radius=5)
        pygame.draw.rect(self.canvas, color, box, 2, border_radius=4)

    def _message(self, app):
        spread = 2 if self._big else 0
        x, top, bottom = MESSAGE_BOX.centerx, MESSAGE_BOX.y + 13 - spread, MESSAGE_BOX.y + 31 + spread
        wide = MESSAGE_BOX.w - 10
        word = self._words(app)

        def big(text, color, y=MESSAGE_BOX.centery):
            self._text(text, color, (x, y), size=20 if self._big else 16, bold=True, fit=wide)

        def small(text, color):
            self._text(text, color, (x, bottom), fit=wide)

        if app.state == "attract":
            if int(app.clock * 1.7) % 3:
                big(word("PRESS_START"), GREEN, top)
            if not app.last_record or int(app.clock / 4) % 2:
                small(word("TAGLINE"), DIM)
            else:
                r = app.last_record
                small(fill(texts.LAST_GUEST, 번호=f"{r.number:03d}", 코인=r.coins, 등급=r.tier), DIM)
        elif app.state == "spin":
            count = 1 + int(app.time * 5) % max(1, len(texts.SPINNING))
            big(texts.SPINNING[:count], ORANGE)
        elif app.state == "reveal":
            result = app.result
            if result.is_six:
                big(word("SIX_MESSAGE"), RED)
            elif result.win is None:
                big(word("MISS"), DIM)
            elif result.win.is_jackpot:
                big(word("JACKPOT"), AMBER)
            elif len(result.win.lines) > 1 and app.time < app.pop_times[-1] + 0.4:
                # 터지는 동안은 줄 이름을 하나씩, 다 터지면 합친 이름을 보여준다
                i = app.popped - 1
                big(texts.SHAPES[result.win.lines[i].kind], LINE_COLORS[i % len(LINE_COLORS)])
            else:
                big(word("WIN", 모양=result.win.label), AMBER)
        elif app.state == "decide":
            risk = app.game.next_risk
            if risk > 0:
                big(word("NEXT_RISK", 확률=f"{risk:.0%}"), RED, top)
            else:
                big(word("NEXT_SAFE"), GREEN, top)
            left = math.ceil(cfg.DECIDE_TIMEOUT - app.time)
            goal = rewards.next_tier(app.game.coins)
            if left <= 10:
                small(word("AUTO_STOP", 초=left), WHITE)
            elif goal:
                small(word("TO_NEXT_TIER", 등급=goal[0], 코인=goal[1]), WHITE)
        elif app.state == "result":
            if app.result.is_six:
                if app.can_leave_result and int(app.clock * 2) % 3:
                    big(word("PRESS_RESTART"), GREEN)
            else:
                big(fill(texts.RESULT_NUMBER, 번호=f"{app.last_record.number:03d}",
                         배팅=app.last_record.bet), AMBER, top)
                small(word("RESULT_GUIDE"), WHITE)

    def _buttons(self, app):
        word = self._words(app)
        keys = [app.options.control(name, app.lever.connected) for name in ("당기기", "멈추기")]
        pull = stop = None
        if app.state == "attract":
            pull, stop = word("BUTTON_START"), word("BUTTON_BET")
        elif app.state == "decide":
            pull, stop = word("BUTTON_AGAIN"), word("BUTTON_STOP")
        elif app.can_leave_result:
            pull, stop = (word("BUTTON_RESTART"), word("BUTTON_HOME")) if app.result.is_six else (word("BUTTON_HOME"), None)
        for rect, action, label, key in ((PULL_BUTTON, Action.PULL, pull, keys[0]),
                                         (STOP_BUTTON, Action.STOP, stop, keys[1])):
            image = self.buttons[action]
            if label is None:            # 지금 누를 수 없는 버튼은 눌린 채 꺼져 있다
                self.canvas.blit(self._dim(image, 64), rect.move(0, 4))
                continue
            glow = 225 + round(30 * math.sin(app.clock * 5))
            self.canvas.blit(self._dim(image, glow), rect)
            self._text(label, WHITE, (rect.centerx, rect.y + (13 if key else 20)), size=20 if self._big else 16, bold=True, shadow=(40, 6, 6), fit=rect.w - 12)
            self._text(key, WHITE, (rect.centerx, rect.y + (31 if self._big else 28)), shadow=(40, 6, 6),
                       fit=rect.w - 12, grow=False)

    def _lever(self, app):
        pulled = 0.0
        if app.state == "spin":
            t = app.time
            pulled = ease_out(t / 0.16) if t < 0.3 else 1 - ease_out((t - 0.3) / 0.6)
        elif app.state in ("attract", "decide"):
            pulled = 0.03 * (1 + math.sin(app.clock * 3))
        pulled = max(pulled, self._lever_pos)
        base = (483, 172)
        swing = math.sin(pulled * math.pi)
        ball = (498 + round(10 * swing), 78 + round(172 * pulled))
        for width, color in ((11, (24, 10, 8)), (8, (112, 92, 82)), (3, (196, 172, 150))):
            shift = -2 if width == 3 else 0
            pygame.draw.line(self.canvas, color, (base[0] + shift, base[1]), (ball[0] + shift, ball[1]), width)
        pygame.draw.circle(self.canvas, (24, 10, 8), base, 9)
        pygame.draw.circle(self.canvas, (104, 84, 74), base, 7)
        pygame.draw.circle(self.canvas, (176, 150, 128), (base[0] - 2, base[1] - 2), 3)
        size = round(40 * (1 + 0.28 * swing))
        image = pygame.transform.scale(self.ball, (size, size))
        self.canvas.blit(image, image.get_rect(center=ball))

    # ================================================================ 연출
    def _effects(self, app):
        if app.state != "reveal":
            return
        result, t = app.result, app.time
        if result.is_six:
            self._add(self.six_glow, GRID.center, min(1, t * 3) * (0.8 + 0.2 * math.sin(t * 30)))
            if self._scary:
                self._six_rush(t)
            return
        if result.win is None:
            return
        win, popped, age = result.win, app.popped, app.pop_age
        total = app.running_multiplier(popped)
        power = 12 if win.is_jackpot else min(12, total)
        if self._flashy:
            self._sunburst(age, power)
        self._add(self.win_glow, GRID.center, max(0, 1 - age / 0.9) * min(1, 0.4 + power / 8))
        for i in range(popped):          # 줄마다 그 자리에서 코인이 터져 나온다
            since, seed = t - app.pop_times[i], app.game.spins * 50 + i
            strength = 12 if win.is_jackpot else min(12, app.running_multiplier(i + 1))
            cells = win.lines[i].cells
            middle = (GRID.x + (sum(c for _, c in cells) / len(cells) + 0.5) * CELL_W,
                      GRID.y + (sum(r for r, _ in cells) / len(cells) + 0.5) * CELL_H)
            crowd = 1 / (1 + 0.25 * i)   # 줄이 많아도 코인이 화면을 덮지 않게
            self._coin_shower(since, round((6 + strength * 6) * crowd * (2 if self._flashy else 1)), seed, middle)
            if self._flashy:
                self._coin_rain(since, round((8 + strength * 8) * crowd), seed)
        # 쌓인 배수는 터질 때마다 튀어 오르며 조금씩 커진다
        pop = 1 + (1.4 if popped == 1 else 0.7) * max(0, 1 - age / 0.16)
        more = popped < len(win.lines)   # 아직 터질 줄이 남았으면 그림을 가리지 않게 작게
        zoom = 4 if win.is_jackpot else 2.5 if more else min(4.5, 3 + 0.25 * (popped - 1))
        color = AMBER
        if self._flashy:                 # 배수가 클수록 글자도 커지고 색이 바뀐다
            zoom = zoom if more else min(6, zoom * (1.2 + min(0.6, power / 15)))
            color = (AMBER, (255, 150, 220), (170, 255, 150))[int(t * 5) % 3]
        label = texts.JACKPOT_BIG if win.is_jackpot else "×" + number(total)
        # 맞은 그림을 덜 가리는 줄에 띄운다
        rows = [sum(r == row and 1 <= c <= 3 for r, c in win.cells) for row in range(machine.ROWS)]
        row = 1 if win.is_jackpot else min((1, 2, 0), key=lambda r: rows[r])
        y = GRID.y + round((row + 0.5) * CELL_H)
        if more and rows[row] >= 2:      # 빈 줄이 없으면 릴 아래쪽 테두리에 걸친다
            y = GRID.bottom + 6
        self._text(label, color, (GRID.centerx, y), size=16,
                   zoom=round(zoom * pop * 4) / 4, bold=True, shadow=(150, 12, 90), fit=SIZE[0] - 40)

    def _six_rush(self, t):
        """잠깐 깜깜해졌다가 6이 화면을 덮치듯 다가온다."""
        if t < 0.25:
            self._shade(235)
        elif t < 1.1:
            near = ease_out((t - 0.25) / 0.5)
            size = round(60 + 250 * near)
            image = pygame.transform.scale(self.symbols[machine.SIX], (size, size))
            image.set_alpha(round(230 * (1 - max(0, t - 0.75) / 0.35)))
            spot = (320 + random.randint(-3, 3), 160 + random.randint(-3, 3))
            self.canvas.blit(image, image.get_rect(center=spot))

    def _sunburst(self, t, power):
        """당첨 뒤에서 돌아가는 빛줄기. 큰 배수일수록 밝다."""
        layer = self._buffer("rays", SIZE)
        layer.fill(BLACK)
        level = max(0.0, 1 - t / 1.2) * min(1.0, 0.25 + power / 10)
        color = mix(BLACK, (120, 78, 26), level)
        cx, cy = GRID.center
        for i in range(12):
            a = i * math.pi / 6 + t * 0.9
            pygame.draw.polygon(layer, color, [(cx, cy), (cx + 420 * math.cos(a), cy + 420 * math.sin(a)),
                                               (cx + 420 * math.cos(a + 0.24), cy + 420 * math.sin(a + 0.24))])
        self.canvas.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _coin_rain(self, t, count, seed):
        """화면 위에서 쏟아지는 코인."""
        rng = random.Random(seed + 99)
        for _ in range(count):
            x, start, speed, spin = rng.uniform(0, SIZE[0]), rng.random() * 0.7, rng.uniform(240, 420), rng.uniform(6, 14)
            if t < start:
                continue
            self._coin(x, speed * (t - start) - 10, spin * t)

    def _coin(self, x, y, turn):
        width = max(1, round(5 * abs(math.cos(turn))))
        pygame.draw.ellipse(self.canvas, (150, 84, 10), (x - width, y - 4, width * 2 + 1, 10))
        pygame.draw.ellipse(self.canvas, (255, 214, 80), (x - width, y - 5, width * 2, 9))

    def _coin_shower(self, t, count, seed, origin=GRID.center):
        rng = random.Random(seed)
        for _ in range(count):
            start = rng.random() * 0.35
            x, speed = origin[0] + rng.uniform(-40, 40), rng.uniform(-150, 150)
            lift, spin = rng.uniform(90, 230), rng.uniform(6, 14)
            age = t - start
            if age < 0:
                continue
            self._coin(x + speed * age, origin[1] - lift * age + 260 * age * age, spin * age)

    def _attract(self, app):
        word = self._words(app)
        self._shade(150 if self._big else 120, GRID)
        buzz = 1 if math.sin(app.clock * 1.7) + math.sin(app.clock * 4.1) < 1.6 else 0.45
        self._text(app.options["title"], mix(BLACK, (255, 70, 44), buzz), (GRID.centerx, GRID.y + 32), size=16, zoom=3,
                   bold=True, fit=GRID.w - 8, shadow=mix(BLACK, (120, 10, 10), buzz))
        for i, (box, bet) in enumerate(zip(BET_BOXES, BETS)):
            chosen = i == app.bet_index
            pygame.draw.rect(self.canvas, (120, 20, 12) if chosen else (24, 14, 14), box, border_radius=4)
            pygame.draw.rect(self.canvas, AMBER if chosen else (96, 60, 44), box, 2 if chosen else 1, border_radius=4)
            label = f"{texts.BET_LABEL} {bet.coins}"
            self._text(label, WHITE if chosen else DIM, box.center, bold=False, fit=box.w - 6, grow=False)
        center = GRID.centerx
        self._text(word("INTRO_1", 시작코인=app.bet.coins, 최고코인=cfg.MAX_COINS), AMBER, (center, GRID.y + 100),
                   shadow=BLACK, fit=GRID.w - 4)
        self._text(word("INTRO_2", 확률=f"{app.bet.risk:.0%}", 증가=f"{app.bet.step:.0%}"), WHITE,
                   (center, GRID.y + 118), shadow=BLACK, fit=GRID.w - 4)
        self._text(word("INTRO_3"), RED, (center, GRID.y + 136), shadow=BLACK, fit=GRID.w - 4)
        self._text(texts.MENU_BUTTON, (110, 92, 80), MENU_BUTTON.center, shadow=BLACK)

    def _prize(self, app):
        record = app.last_record
        won = record.tier != rewards.NO_TIER
        self._shade(110, GRID)
        if won:
            self._add(self.win_glow, GRID.center, 0.45 + 0.1 * math.sin(app.clock * 4))
            if app.time < 2.5:
                self._coin_shower(app.time, 46, record.number)
                if self._flashy:
                    self._coin_rain(app.time, 90, record.number)
        pop = 1 + 1.2 * max(0, 1 - app.time / 0.2)
        self._text(record.tier if won else self._words(app)("RESULT_NO_TIER"), AMBER if won else WHITE,
                   (GRID.centerx, GRID.y + 50), size=16, zoom=round((4 if won else 3) * pop * 4) / 4,
                   bold=True, shadow=(130, 14, 30) if won else BLACK, fit=SIZE[0] - 40)
        self._text(fill(texts.RESULT_COINS, 코인=record.coins), WHITE, (GRID.centerx, GRID.y + 112), size=16, zoom=2,
                   bold=True, shadow=BLACK, fit=GRID.w - 8)

    def _game_over(self, app):
        t = app.time
        self.canvas.fill((150, 44, 40), special_flags=pygame.BLEND_RGB_MULT)
        band = pygame.Rect(0, 108, SIZE[0], 100)
        self._shade(round(200 * min(1, t * 4)), band)
        shake = round(6 * max(0, 1 - t / 0.5))
        x = 320 + (random.randint(-shake, shake) if shake else 0)
        self._text(texts.GAME_OVER, RED, (x, 148), size=16, zoom=4, bold=True, shadow=(60, 0, 0), fit=SIZE[0] - 40)
        self._text(self._words(app)("GAME_OVER_REASON"), WHITE, (320, 192), size=16, bold=True, shadow=BLACK, fit=SIZE[0] - 40)
        # 안내와 버튼은 어두워지지 않게 다시 그린다
        pygame.draw.rect(self.canvas, (6, 5, 6), MESSAGE_BOX)
        self._message(app)
        self._buttons(app)

    # ================================================================ 확률판
    def _odds(self, app):
        if self._slide < 0.01:
            return
        panel = self.board.copy()
        w = ODDS_PANEL.w

        def text(value, color, pos, anchor="midleft", **options):
            self._text(value, color, pos, anchor, target=panel, grow=False, **options)

        text(texts.ODDS_TITLE, AMBER, (14, 19), size=16, bold=True, fit=70)
        text(texts.ODDS_CLOSE, DIM, (w - 12, 19), "midright", fit=70)

        text(texts.ODDS_SYMBOLS, ORANGE, (14, 40), fit=w - 26)
        for i, chance in enumerate(odds.symbol_odds()):
            x, y = 14 + (i % 2) * 74, 59 + (i // 2) * 20
            panel.blit(self.small[i], self.small[i].get_rect(center=(x + 9, y)))
            text(percent(chance), WHITE, (x + 24, y))

        y = 140
        text(texts.ODDS_SHAPES, ORANGE, (14, y), fit=w - 26)
        chances = app.estimate.shape_odds()
        names = {**texts.SHAPES, odds.COMBO: texts.ODDS_COMBO, odds.MISS: texts.ODDS_MISS}
        for kind in [*cfg.MULTIPLIERS, "jackpot", odds.COMBO, odds.MISS]:
            y += 13
            color = {odds.MISS: DIM, odds.COMBO: AMBER}.get(kind, WHITE)
            text(names[kind], color, (14, y), fit=w - 70)
            text(percent(chances[kind]), color, (w - 14, y), "midright")

        self._risk_chart(app, panel, text)
        x = ODDS_PANEL.x + round((1 - self._slide) * (w + 8))
        self.canvas.set_clip(pygame.Rect(0, 0, ODDS_PANEL.right + 2, SIZE[1]))
        self._shade(round(120 * self._slide), pygame.Rect(x - 3, ODDS_PANEL.y + 4, w + 6, ODDS_PANEL.h))
        self.canvas.blit(panel, (x, ODDS_PANEL.y))
        self.canvas.set_clip(None)

    def _risk_chart(self, app, panel, text):
        """몇 번째에 666이 얼마나 나오는지. 다음 차례를 밝게 표시."""
        risks = (app.game.bet if app.game else app.bet).risk_table()
        current = None
        if app.game and app.state in ("decide", "spin", "reveal"):
            current = app.game.spins + (0 if app.state == "decide" else -1)
        text(texts.ODDS_SIX, ORANGE, (14, 270), fit=94)
        if current is not None and current < len(risks):
            text(f"{risks[current]:.0%}", RED, (panel.get_width() - 14, 270), "midright", size=16, bold=True)
        else:
            text(fill(texts.ODDS_SIX_MAX, 확률=f"{max(risks):.0%}"), RED, (panel.get_width() - 14, 270), "midright", fit=46)
        base, width = 320, 140 / len(risks)
        for i, risk in enumerate(risks):
            height = max(2, round(36 * risk / max(max(risks), 0.01)))
            color = GREEN if risk == 0 else mix((220, 120, 40), RED, risk / max(risks))
            if current is not None and i != current:
                color = mix(BLACK, color, 0.45)
            rect = pygame.Rect(14 + round(i * width), base - height, round(width) - 2, height)
            pygame.draw.rect(panel, color, rect)
            if (i + 1) in (1, len(risks) // 2, len(risks)):
                text(str(i + 1), DIM, (rect.centerx, base + 8), "center")

    # ================================================================ 설정 화면
    def _menu(self, app):
        """아래쪽 안내와 버튼은 가리지 않아서 말투가 바뀌는 것을 바로 볼 수 있다."""
        big, self._big = self._big, False        # 설정 화면 자체는 늘 같은 크기
        box, rows = MENU_PANEL, MENU_ROWS
        self._shade(238, box, (12, 9, 14))
        pygame.draw.rect(self.canvas, AMBER, box, 1)
        title = options.PAGES[app.menu_page][0]
        self._text(f"{title}  {app.menu_page + 1}/{len(options.PAGES)}", AMBER, (box.x + 14, box.y + 16), "midleft", 16,
                   bold=True, fit=150)
        self._text(LEVER_TEXT[app.lever.status], PHOSPHOR if app.lever.connected else DIM,
                   (box.right - 14, box.y + 16), "midright", fit=160)
        for i, row in enumerate([*app.menu_rows, None]):
            y, chosen = int(rows.y + MENU_STEP * (i + 0.5)), i == app.menu_row
            if chosen:
                pygame.draw.rect(self.canvas, (70, 34, 18), (rows.x, y - 8, rows.w, 16))
            color = AMBER if chosen else WHITE
            if row is None:
                self._text(texts.MENU_RESET, color, (rows.x + 8, y), "midleft", fit=rows.w - 16)
                continue
            self._text(row.label, color, (rows.x + 8, y), "midleft", fit=MENU_VALUE_X - rows.x - 20)
            self._text("◀", color, (MENU_VALUE_X, y), "midleft")
            self._text("▶", color, (rows.right - 8, y), "midright")
            middle = (MENU_VALUE_X + rows.right - 8) // 2
            value = app.options[row.key]
            changed = row.is_number and value != row.default       # 처음 값에서 바꾼 숫자는 색으로 표시
            self._text(app.options.shown(row.key), GREEN if value == options.ON or changed else color, (middle, y),
                       fit=rows.right - MENU_VALUE_X - 44)
        if app.menu_page > 0:
            self._returns(app, rows.bottom - MENU_STEP / 2)
        self._text(texts.MENU_HELP, DIM, (box.centerx, box.bottom - 10), fit=box.w - 20)
        self._big = big

    def _returns(self, app, y):
        """지금 확률로 손님이 평균 몇 배를 가져가는지. 초록이면 적당하고 붉으면 칩이 빨리 나간다."""
        rows, ready = MENU_ROWS, app.estimate.is_ready
        self._text(texts.MENU_RETURN if ready else texts.MENU_COUNTING, DIM, (rows.x + 8, y - MENU_STEP), "midleft",
                   fit=rows.w - 16)
        width = rows.w / len(BETS)
        for i, bet in enumerate(BETS):
            value = app.estimate.best_return(bet)
            color = DIM if not ready else BLUE if value < 1 else GREEN if value < 1.6 else AMBER if value < 2.5 else RED
            self._text(fill(texts.MENU_RETURN_BET, 배팅=bet.coins, 평균=f"{value:.2f}"), color,
                       (rows.x + (i + 0.5) * width, y), fit=width - 6)

    # ================================================================ 운영자 기록, 마무리
    def _stats(self, app):
        played, tiers, best = app.records.stats()
        names = [name for _, name in reversed(cfg.REWARD_TIERS)] + [rewards.NO_TIER]
        box = pygame.Rect(490, 6, 144, 64 + 16 * len(names))
        pygame.draw.rect(self.canvas, (10, 9, 12), box)
        pygame.draw.rect(self.canvas, AMBER, box, 1)
        self._text(texts.STATS_TITLE, AMBER, (box.x + 8, box.y + 12), "midleft", fit=box.w - 14)
        self._text(fill(texts.STATS_SUMMARY, 판수=played, 코인=best), WHITE, (box.x + 8, box.y + 29), "midleft",
                   fit=box.w - 14)
        taken, given = app.records.chips()
        self._text(fill(texts.STATS_CHIPS, 받은=taken, 준=given), AMBER, (box.x + 8, box.y + 45), "midleft",
                   fit=box.w - 14)
        for i, name in enumerate(names):
            y = box.y + 64 + i * 16
            self._text(name, WHITE, (box.x + 8, y), "midleft")
            self._text(fill(texts.STATS_COUNT, 명=tiers[name]), WHITE, (box.right - 8, y), "midright")

    def _brighten(self):
        """밝은 곳이나 프로젝터에서도 보이게 어두운 부분을 끌어올린다."""
        extra = self._buffer("bright", SIZE)
        extra.blit(self.canvas, (0, 0))
        extra.fill((115, 115, 115), special_flags=pygame.BLEND_RGB_MULT)
        extra.fill((20, 15, 14), special_flags=pygame.BLEND_RGB_ADD)
        self.canvas.blit(extra, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _film(self, app):
        """낡은 화면의 지글거림."""
        tick = random.Random(int(app.clock * 18))
        ox, oy = tick.randrange(256), tick.randrange(256)
        for x in range(-ox, SIZE[0], 256):
            for y in range(-oy, SIZE[1], 256):
                self.canvas.blit(self.grain, (x, y), special_flags=pygame.BLEND_RGB_ADD)

    def _buffer(self, name, size):
        """매번 새로 만들지 않고 다시 쓰는 그림판."""
        if name not in self._buffers or self._buffers[name].get_size() != size:
            self._buffers[name] = pygame.Surface(size)
        return self._buffers[name]

    def _present(self, app, window):
        scale, left, top = self._fit(window.get_size())
        if app.state == "reveal" and app.result.is_six:      # 666 충격
            force = 7 * max(0, 1 - app.time / 0.9) * scale
            left += random.uniform(-force, force)
            top += random.uniform(-force, force)
        elif app.state == "reveal" and app.popped and app.pop_age < 0.18:     # 터질 때마다 쿵
            force = min(5, 1.2 + 0.8 * app.popped) * (1 - app.pop_age / 0.18) * scale
            top += force if int(app.pop_age * 40) % 2 else -force
        elif self._scary and app.state in ("spin", "decide"):    # 위험할수록 화면이 떨린다
            force = 1.6 * max(0, self._mood - 0.3) * scale
            left += random.uniform(-force, force)
            top += random.uniform(-force, force)
        size = (round(SIZE[0] * scale), round(SIZE[1] * scale))
        if abs(scale - round(scale)) > 0.01:
            # 딱 떨어지지 않는 크기에서는 픽셀이 울퉁불퉁해지지 않게 크게 늘린 뒤 줄인다
            whole = math.ceil(scale)
            big = self._buffer("big", (SIZE[0] * whole, SIZE[1] * whole))
            pygame.transform.scale(self.canvas, big.get_size(), big)
            image = self._buffer("out", size)
            pygame.transform.smoothscale(big, size, image)
        else:
            image = self._buffer("out", size)
            pygame.transform.scale(self.canvas, size, image)
        window.fill(BLACK)
        window.blit(image, (left, top))
