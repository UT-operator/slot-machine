"""슬롯 한 번 돌리기: 그림 뽑기와 당첨 모양 판정. 화면과는 무관."""
import math
from dataclasses import dataclass

from config import settings as cfg
from config import texts

ROWS, COLS = 3, 5
SIX = -1                 # 666이 나올 때만 쓰는 특별한 칸

SYMBOL_NAMES = [symbol[0] for symbol in cfg.SYMBOLS]
WEIGHTS = [symbol[1] for symbol in cfg.SYMBOLS]


def _build_shapes():
    shapes = []
    for length, kind in ((3, "line3"), (4, "line4"), (5, "line5")):
        for r in range(ROWS):
            for c in range(COLS - length + 1):
                shapes.append((kind, tuple((r, c + i) for i in range(length))))
    for c in range(COLS):
        shapes.append(("column", tuple((r, c) for r in range(ROWS))))
    for c in range(COLS - 2):
        shapes.append(("diagonal", tuple((i, c + i) for i in range(3))))
        shapes.append(("diagonal", tuple((2 - i, c + i) for i in range(3))))
    shapes.append(("zigzag", ((0, 0), (1, 1), (2, 2), (1, 3), (0, 4))))
    shapes.append(("zigzag", ((2, 0), (1, 1), (0, 2), (1, 3), (2, 4))))
    return shapes


SHAPES = _build_shapes()
ALL_CELLS = tuple((r, c) for r in range(ROWS) for c in range(COLS))


@dataclass(frozen=True)
class Line:
    """맞은 줄 하나."""
    kind: str
    symbol: int
    multiplier: float    # 잭팟은 배수 대신 바로 최고 코인이므로 0
    cells: tuple


@dataclass(frozen=True)
class Win:
    """한 번 돌려서 동시에 맞은 줄 모두. 배수가 작은 것부터 놓인다."""
    lines: tuple

    @property
    def multiplier(self):
        return math.prod(line.multiplier for line in self.lines)

    @property
    def cells(self):
        return frozenset(cell for line in self.lines for cell in line.cells)

    @property
    def label(self):
        names = [texts.SHAPES[line.kind] for line in self.lines]
        if len(names) == 1:
            return names[0]
        if len(names) == 2:
            return texts.fill(texts.COMBO_TWO, 첫째=names[0], 둘째=names[1])
        return texts.fill(texts.COMBO_MANY, 개수=len(names))

    @property
    def is_jackpot(self):
        return self.lines[0].kind == "jackpot"


def roll_grid(rng, luck=0):
    """grid[행][열]에 그림 번호를 채운다. luck만큼의 칸은 같은 그림으로 맞춘다."""
    flat = rng.choices(range(len(SYMBOL_NAMES)), WEIGHTS, k=ROWS * COLS)
    if luck > 0:
        lucky_symbol = rng.choices(range(len(SYMBOL_NAMES)), WEIGHTS)[0]
        for i in rng.sample(range(ROWS * COLS), min(luck, ROWS * COLS)):
            flat[i] = lucky_symbol
    return [flat[r * COLS:(r + 1) * COLS] for r in range(ROWS)]


def six_grid(rng):
    """가운데 줄에 666이 놓인 화면. 당첨처럼 보이는 모양은 섞이지 않게 한다."""
    for _ in range(100):     # 보통 한두 번이면 되지만 절대 멈추지 않게 횟수를 제한
        grid = roll_grid(rng)
        for c in (1, 2, 3):
            grid[1][c] = SIX
        if find_win(grid) is None:
            break
    return grid


def find_win(grid, bonus=0.0):
    """동시에 맞은 줄을 모두 찾는다. 없으면 None. bonus는 배팅에 따라 줄마다 더해지는 배수."""
    first = grid[0][0]
    if first != SIX and all(grid[r][c] == first for r, c in ALL_CELLS):
        return Win((Line("jackpot", first, 0, ALL_CELLS),))

    matched = []
    for kind, cells in SHAPES:
        symbol = grid[cells[0][0]][cells[0][1]]
        if symbol != SIX and all(grid[r][c] == symbol for r, c in cells):
            matched.append((kind, symbol, cells))
    lines = []
    for kind, symbol, cells in matched:
        # 가로 5칸 속의 가로 3칸처럼 더 큰 모양에 들어 있는 줄은 세지 않는다
        if any(set(cells) < set(other) for _, _, other in matched):
            continue
        double = cfg.BONUS_MULTIPLIER if SYMBOL_NAMES[symbol] == cfg.BONUS_SYMBOL else 1
        lines.append(Line(kind, symbol, round((cfg.MULTIPLIERS[kind] + bonus) * double, 4), cells))
    return Win(tuple(sorted(lines, key=lambda line: line.multiplier))) if lines else None
