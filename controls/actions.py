"""게임이 알아듣는 동작. 키보드든 레버든 이 동작으로 바꿔서 전달한다."""
from enum import Enum, auto


class Action(Enum):
    PULL = auto()         # 레버 당기기
    STOP = auto()         # 멈추고 코인 받기
    ODDS = auto()         # 확률판 열고 닫기
    RESET = auto()        # 운영자: 즉시 대기 화면으로
    STATS = auto()        # 운영자: 오늘 기록 보기
    FULLSCREEN = auto()
    MENU = auto()         # 운영자: 설정 화면 열고 닫기
    UP = auto()           # 아래 다섯은 설정 화면에서만 쓰임
    DOWN = auto()
    LEFT = auto()
    RIGHT = auto()
    CLOSE = auto()
    QUIT = auto()
