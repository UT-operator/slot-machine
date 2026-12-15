"""게임 안 설정(F2). 바꾸면 바로 적용되고 options.json 에 저장된다."""
import json
from pathlib import Path
from typing import Callable, NamedTuple

from config import settings as cfg
from config import texts
from core import machine, rewards
from core.bets import BETS

FILE = Path(__file__).resolve().parent.parent / "options.json"

OFF, ON = "끔", "켬"
AUTO = "자동"                  # 레버가 연결되면 레버, 아니면 키보드로 안내


class Row(NamedTuple):
    key: str                   # 저장 이름
    label: str                 # 화면에 보이는 이름
    choices: list              # 고를 수 있는 값
    default: object
    show: Callable = str       # 값을 화면에 보여주는 방법
    is_number: bool = False    # 숫자는 끝에서 처음으로 돌아가지 않고, 누르고 있으면 계속 바뀐다


def _pick(key, label, choices):
    return Row(key, label, choices, choices[0])


def _number(key, label, choices, default, show=str):
    # settings.py에서 목록에 없는 값을 적어도 고를 수 있게 넣어준다
    return Row(key, label, sorted({*choices, default}), default, show, True)


def _percent(value):
    return f"{value * 100:g}%"


def _symbol_value(i):
    return lambda weight: f"{weight:g} ({machine.WEIGHTS[i] / sum(machine.WEIGHTS):.1%})"


# 목표 코인. 높은 등급부터 보여준다. 저장 이름은 goal_0(맨 아래 등급)부터
DEFAULT_GOALS = [need for need, _ in cfg.REWARD_TIERS]
TOP_LEAST = 2 * max(bet.coins for bet in BETS)      # 맨 위 목표는 가장 큰 배팅의 두 배 이상
GOALS = [_number(f"goal_{i}", texts.fill(texts.MENU_GOAL, 등급=name), [*range(20, 200, 10), *range(200, 999, 50), 999], need)
         for i, (need, name) in enumerate(cfg.REWARD_TIERS)]

LOOKS = [
    _pick("title", "제목", list(texts.TITLES) or [""]),
    _pick("tone", "말투", list(texts.TONES)),
    _pick("controls", "조작 안내", [AUTO, *texts.CONTROLS]),
    _pick("big_text", "글자 크고 또렷하게", [OFF, ON]),
    _pick("bright", "전체를 밝게", [OFF, ON]),
    _pick("scary", "더 무섭게", [OFF, ON]),
    _pick("flashy", "당첨을 더 화려하게", [OFF, ON]),
]
RISKS = [row for i, bet in enumerate(BETS) for row in (
    _number(f"risk_{i}", texts.fill(texts.MENU_RISK, 배팅=bet.coins), [n / 100 for n in range(91)], bet.risk, _percent),
    _number(f"step_{i}", texts.fill(texts.MENU_STEP, 배팅=bet.coins), [n / 100 for n in range(31)], bet.step,
            lambda v: "+" + _percent(v)),
    _number(f"bonus_{i}", texts.fill(texts.MENU_BONUS, 배팅=bet.coins), [n / 10 for n in range(31)], bet.bonus,
            lambda v: f"+{v:g}"),
)]
PICTURES = [
    *(_number(f"weight_{i}", texts.fill(texts.MENU_SYMBOL, 그림=name), [n / 10 for n in range(1, 31)], weight,
              _symbol_value(i)) for i, (name, weight, _) in enumerate(cfg.SYMBOLS)),
    _number("luck", texts.MENU_LUCK, [n / 100 for n in range(51)], cfg.LUCKY_CHANCE, _percent),
    _number("jackpot", texts.MENU_JACKPOT, [0, 0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05],
            cfg.JACKPOT_CHANCE, _percent),
]
PAGES = [
    (texts.MENU_TITLE, LOOKS + GOALS[::-1]),
    (texts.MENU_TITLE_RISK, RISKS),
    (texts.MENU_TITLE_PICTURES, PICTURES),
]
ROWS = {row.key: row for _, rows in PAGES for row in rows}


class Options:
    def __init__(self, path=FILE):
        self.path = Path(path)
        self.values = self.defaults()
        self._load()
        self.apply()

    @staticmethod
    def defaults():
        return {key: row.default for key, row in ROWS.items()}

    def __getitem__(self, key):
        return self.values[key]

    def is_on(self, key):
        return self.values[key] == ON

    def shown(self, key):
        return ROWS[key].show(self.values[key])

    @property
    def goals(self):
        """등급별 목표 코인. 낮은 등급부터."""
        return [self.values[row.key] for row in GOALS]

    @property
    def mix(self):
        """당첨이 얼마나 자주 나오는지를 정하는 값들."""
        return [self.values[f"weight_{i}"] for i in range(len(cfg.SYMBOLS))] + [self.values["luck"]]

    def word(self, name, lever=False, **values):
        """고른 말투의 글자. lever는 실물 레버가 연결돼 있는지."""
        first = next(iter(texts.TONES.values()))
        text = texts.TONES[self["tone"]].get(name, first.get(name, ""))
        return texts.fill(text, 조작=self.control("조작", lever), **values)

    def control(self, name, lever=False):
        """조작 안내에 쓰는 말 (조작, 당기기, 멈추기)."""
        chosen = self["controls"]
        if chosen == AUTO:
            chosen = "레버" if lever else "키보드"
        return texts.CONTROLS.get(chosen, {}).get(name, "")

    def apply(self):
        """목표 코인과 확률을 게임 규칙에 넣는다. 이미 시작한 판의 666 확률과 목표는 바뀌지 않는다."""
        rewards.set_goals(self.goals)
        for i, bet in enumerate(BETS):
            BETS[i] = bet._replace(risk=self[f"risk_{i}"], step=self[f"step_{i}"], bonus=self[f"bonus_{i}"])
        machine.WEIGHTS[:] = [self[f"weight_{i}"] for i in range(len(cfg.SYMBOLS))]
        cfg.LUCKY_CHANCE, cfg.JACKPOT_CHANCE = self["luck"], self["jackpot"]

    def step(self, key, amount):
        """설정을 다음(+1) 또는 이전(-1) 값으로."""
        row = ROWS[key]
        choices = self._goal_choices(key) if row in GOALS else row.choices
        i = choices.index(self.values[key]) + amount
        self.values[key] = choices[max(0, min(len(choices) - 1, i)) if row.is_number else i % len(choices)]
        self.apply()
        self._save()

    def reset(self, page):
        """한 장을 처음 값으로."""
        self.values.update({row.key: row.default for row in PAGES[page][1]})
        self.apply()
        self._save()

    def _goal_choices(self, key):
        """위아래 등급의 목표를 넘어가지 않는 값만."""
        goals, i = self.goals, int(key[5:])
        low = goals[i - 1] if i else 0
        if i + 1 == len(goals):
            low = max(low, TOP_LEAST - 1)
        high = goals[i + 1] if i + 1 < len(goals) else 1000
        return [c for c in ROWS[key].choices if low < c < high]

    def _load(self):
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return                      # 파일이 없거나 깨졌으면 기본값으로
        if not isinstance(saved, dict):
            return
        for key, row in ROWS.items():
            if saved.get(key) in row.choices and not isinstance(saved[key], bool):
                self.values[key] = saved[key]       # 지워진 제목이나 말투는 기본값으로
        goals = self.goals
        if goals != sorted(set(goals)) or goals[-1] < TOP_LEAST:     # 손으로 고치다 순서가 꼬였으면
            self.values.update({row.key: row.default for row in GOALS})

    def _save(self):
        try:
            self.path.write_text(json.dumps(self.values, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass                        # 저장하지 못해도 이번 실행에는 적용된다
