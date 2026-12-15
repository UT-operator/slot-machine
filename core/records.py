"""플레이 기록을 날짜별 CSV로 저장. 엑셀에서 바로 열 수 있다."""
import csv
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core import rewards

FIELDS = ["번호", "시각", "코인", "등급", "돌린 횟수", "끝난 이유", "배팅"]
OLD_BET = 10             # 배팅 칸이 없던 때의 기록은 모두 10코인으로 시작했다
RESET = "운영자 초기화"


@dataclass(frozen=True)
class Record:
    number: int
    time: str
    coins: int
    tier: str
    spins: int
    reason: str
    bet: int


class RecordBook:
    def __init__(self, folder, now=datetime.now):
        self.folder = Path(folder)
        self.now = now
        self.warning = None      # 저장에 문제가 있으면 운영자에게 보여줄 문구
        self._day = None
        self.today = []
        self._roll_day()

    def add(self, coins, spins, reason, bet):
        self._roll_day()
        tier = rewards.NO_TIER if reason == RESET else rewards.tier_for(coins)
        number = max((r.number for r in self.today), default=0) + 1
        record = Record(number, self.now().strftime("%H:%M:%S"), coins, tier, spins, reason, bet)
        self.today.append(record)
        self._write(record)
        return record

    def stats(self):
        """오늘의 (플레이 수, 등급별 수, 최고 코인). 초기화된 판은 뺀다."""
        self._roll_day()
        played = [r for r in self.today if r.reason != RESET]
        best = max((r.coins for r in played), default=0)
        return len(played), Counter(r.tier for r in played), best

    def chips(self):
        """오늘 (받은 칩, 돌려준 칩). 초기화된 판은 뺀다."""
        self._roll_day()
        played = [r for r in self.today if r.reason != RESET]
        return sum(r.bet for r in played), sum(r.coins for r in played)

    def _paths(self):
        # 엑셀로 파일을 열어두면 쓰기가 막히므로 두 번째 파일에 이어서 적는다
        return [self.folder / f"{self._day}.csv", self.folder / f"{self._day}-2.csv"]

    def _roll_day(self):
        day = self.now().strftime("%Y-%m-%d")
        if day != self._day:
            self._day = day
            self.today = self._load()

    def _load(self):
        records = []
        for path in self._paths():
            if not path.exists():
                continue
            try:
                with path.open(encoding="utf-8-sig", newline="") as f:
                    for row in csv.DictReader(f):
                        try:
                            records.append(Record(
                                int(row["번호"]), row["시각"], int(row["코인"]),
                                row["등급"], int(row["돌린 횟수"]), row["끝난 이유"], self._bet(row)))
                        except (KeyError, TypeError, ValueError):
                            continue     # 손으로 고치다 깨진 줄은 건너뜀
            except (OSError, UnicodeDecodeError):
                self.warning = f"기록 파일을 읽지 못했습니다: {path.name}"
        return sorted(records, key=lambda r: r.number)

    @staticmethod
    def _bet(row):
        # 예전 제목 줄이 있는 파일에 이어 적으면 배팅은 이름 없는 마지막 칸(None)에 들어 있다
        extra = row.get(None) or [None]
        return int(row.get("배팅") or extra[0] or OLD_BET)

    def _write(self, record):
        for path in self._paths():
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                is_new = not path.exists()
                with path.open("a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
                    writer = csv.writer(f)
                    if is_new:
                        writer.writerow(FIELDS)
                    writer.writerow([record.number, record.time, record.coins,
                                     record.tier, record.spins, record.reason, record.bet])
                self.warning = None
                return
            except OSError:
                continue
        self.warning = f"기록을 저장하지 못했습니다 (#{record.number}, {record.coins}코인)"
