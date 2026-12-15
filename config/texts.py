"""화면에 나오는 글자. 따옴표 " " 안의 글자만 고치고 저장한 뒤 게임을 다시 켜면 됩니다.

- {코인}처럼 중괄호로 된 부분은 게임이 숫자나 말로 바꿔 넣습니다. 위치를 옮기거나 지워도 됩니다.
- 글자를 아예 없애려면 ""처럼 비워두세요.
- 길어서 칸을 넘치면 자동으로 작아집니다.
- 등급 이름(1등, 2등...)은 settings.py 의 REWARD_TIERS 에 있고, 목표 코인은 설정 화면(F2)에서 바꿉니다.
- 제목, 말투, 조작 안내는 게임 안 설정 화면(F2)에서 고릅니다.
"""

# ================ 제목 후보 ================
# 추천받은 제목을 여기에 추가하면 설정 화면(F2)에서 고를 수 있습니다.
TITLES = ["슬롯머신", "한 번만 더", "멈춰", "666"]

# ================ 말투별 글자 ================
TONES = {
    "으스스하게": dict(
        # 대기 화면
        INTRO_1="{시작코인}코인을 {최고코인}코인까지 불려라",
        INTRO_2="첫 666 확률 {확률}, 돌릴 때마다 +{증가}",
        INTRO_3="666이 나오면 전부 잃는다",
        TAGLINE="멈출 줄 아는 자만 가져간다",
        PRESS_START="{조작} 시작해라",
        # 버튼
        BUTTON_START="시작",
        BUTTON_BET="배팅 바꾸기",
        BUTTON_AGAIN="한 번 더",
        BUTTON_STOP="멈춘다",
        BUTTON_RESTART="다시 덤빈다",
        BUTTON_HOME="처음으로",
        # 게임 중
        MISS="꽝. 아직 살아 있다",
        WIN="{모양}. 운이 좋군",
        JACKPOT="잭팟. 전부 네 것이다",
        NEXT_SAFE="다음 한 번은 안전하다",
        NEXT_RISK="다음 666 확률 {확률}",
        TO_NEXT_TIER="{등급}까지 {코인}코인 남았다",
        AUTO_STOP="{초}초 뒤 저절로 멈춘다",
        # 666이 나왔을 때
        SIX_MESSAGE="전부 잃었다",
        GAME_OVER_REASON="욕심이 과했다. 코인이 모두 사라졌다",
        PRESS_RESTART="{조작} 다시 덤벼라",
        # 코인을 받고 끝났을 때
        RESULT_NO_TIER="여기까지",
        RESULT_GUIDE="직원에게 이 화면을 보여라",
    ),
    "담백하게": dict(
        INTRO_1="{시작코인}코인으로 {최고코인}코인 만들기",
        INTRO_2="666 확률 {확률}부터 +{증가}씩",
        INTRO_3="666이 나오면 코인을 모두 잃음",
        TAGLINE="666이 나오기 전에 멈추기",
        PRESS_START="{조작} 시작",
        BUTTON_START="시작",
        BUTTON_BET="배팅 바꾸기",
        BUTTON_AGAIN="한 번 더",
        BUTTON_STOP="멈추기",
        BUTTON_RESTART="다시 시작",
        BUTTON_HOME="처음으로",
        MISS="꽝",
        WIN="{모양} 당첨",
        JACKPOT="잭팟",
        NEXT_SAFE="다음 666 확률 0%",
        NEXT_RISK="다음 666 확률 {확률}",
        TO_NEXT_TIER="{등급}까지 {코인}코인",
        AUTO_STOP="{초}초 뒤 자동으로 멈춤",
        SIX_MESSAGE="코인 0",
        GAME_OVER_REASON="666! 코인을 모두 잃음",
        PRESS_RESTART="{조작} 다시 시작",
        RESULT_NO_TIER="게임 끝",
        RESULT_GUIDE="직원에게 화면 보여주기",
    ),
    "친근하게": dict(
        INTRO_1="{시작코인}코인으로 {최고코인}코인에 도전해보세요!",
        INTRO_2="666 확률은 {확률}부터 {증가}씩 올라가요",
        INTRO_3="666이 나오면 코인이 모두 사라져요",
        TAGLINE="언제 멈출지가 가장 중요해요",
        PRESS_START="{조작} 시작하세요!",
        BUTTON_START="시작",
        BUTTON_BET="배팅 바꾸기",
        BUTTON_AGAIN="한 번 더!",
        BUTTON_STOP="그만할래요",
        BUTTON_RESTART="다시 도전",
        BUTTON_HOME="처음으로",
        MISS="아쉬워요! 코인은 그대로예요",
        WIN="{모양} 당첨이에요!",
        JACKPOT="잭팟! 정말 대단해요!",
        NEXT_SAFE="다음 한 번은 안전해요",
        NEXT_RISK="다음에 666이 나올 확률은 {확률}",
        TO_NEXT_TIER="{등급}까지 {코인}코인 남았어요",
        AUTO_STOP="{초}초 뒤에 자동으로 멈춰요",
        SIX_MESSAGE="앗, 코인이 모두 사라졌어요",
        GAME_OVER_REASON="666이 나왔어요. 코인이 모두 사라졌어요",
        PRESS_RESTART="{조작} 다시 도전하세요!",
        RESULT_NO_TIER="수고했어요",
        RESULT_GUIDE="직원에게 이 화면을 보여주세요",
    ),
}

# ================ 조작 안내 ================
# 조작: 위의 {조작} 자리에 들어갈 말 / 당기기, 멈추기: 버튼 아래 작은 글자
CONTROLS = {
    "키보드": dict(조작="스페이스바를 눌러", 당기기="스페이스바", 멈추기="엔터"),
    "레버": dict(조작="레버를 당겨", 당기기="레버", 멈추기="엔터"),
    "화면 버튼": dict(조작="빨간 버튼을 눌러", 당기기="", 멈추기=""),
    "숨기기": dict(조작="", 당기기="", 멈추기=""),
}

# ================ 말투와 상관없는 글자 ================
LAST_GUEST = "직전 손님 #{번호}  {코인}코인  {등급}"
SPINNING = "....."                        # 릴이 도는 동안 한 글자씩 나타남
JACKPOT_BIG = "JACKPOT"
GAME_OVER = "GAME OVER"
RESULT_COINS = "{코인}코인"
RESULT_NUMBER = "번호 #{번호}  배팅 {배팅}"
BET_LABEL = "배팅"

# 기계와 벽에 붙은 글자
COIN_LABEL = "코인"
PAYTABLE_TITLE = "배수표"
PAYTABLE_JACKPOT = "바로 {최고코인}"
PAYTABLE_BONUS = "{그림}로 맞추면 배수가 {배수}배"
PAYTABLE_COMBO = "동시에 맞으면 곱하기"
REWARD_TITLE = "보상"
ODDS_BUTTON = "확률 보기 (Tab)"

# 확률판
ODDS_TITLE = "확률"
ODDS_CLOSE = "닫기 (Tab)"
ODDS_SYMBOLS = "그림이 나올 확률 (한 칸)"
ODDS_SHAPES = "한 번 돌릴 때 (평균)"
ODDS_COMBO = "두 줄 이상 동시"
ODDS_MISS = "꽝"
ODDS_SIX = "666이 나올 확률"
ODDS_SIX_MAX = "최대 {확률}"

# 당첨 모양 이름 (안내와 확률판에 같이 쓰임)
SHAPES = {
    "line3": "가로 3칸",
    "column": "세로 3칸",
    "diagonal": "대각선 3칸",
    "line4": "가로 4칸",
    "line5": "가로 5칸",
    "zigzag": "지그재그",
    "jackpot": "잭팟",
}

# 여러 줄이 동시에 맞았을 때
COMBO_TWO = "{첫째} + {둘째}"
COMBO_MANY = "{개수}줄 동시"

# 레버 상태
LEVER_CONNECTED = "레버 연결됨"
LEVER_LOST = "레버 끊김, 다시 찾는 중"
LEVER_JAM = "레버 걸림, 손으로 올려주세요"
LEVER_NONE = "레버 없음 (키보드로 진행)"

# 설정 화면 (F2)
MENU_BUTTON = "설정 (F2)"                  # 대기 화면 구석의 작은 글자
MENU_TITLE = "설정"
MENU_TITLE_RISK = "666과 배수"
MENU_TITLE_PICTURES = "그림과 잭팟"
MENU_HELP = "상하 고르기, 좌우 바꾸기, Tab 다음 장, F2 닫기"
MENU_RESET = "이 장을 처음 값으로"
MENU_RISK = "배팅 {배팅}  첫 666 확률"
MENU_STEP = "배팅 {배팅}  돌릴 때마다"
MENU_BONUS = "배팅 {배팅}  추가 배수"
MENU_SYMBOL = "{그림} 비율"
MENU_LUCK = "행운 (당첨이 잦아짐)"
MENU_JACKPOT = "잭팟 확률"
MENU_RETURN = "잘 멈추는 손님이 평균 가져가는 양 (건 것의)"
MENU_RETURN_BET = "배팅 {배팅}: {평균}배"
MENU_COUNTING = "계산 중"
MENU_GOAL = "{등급} 목표 코인"

# 운영자용 기록 (F1)
NO_TIER = "등급 없음"                      # 기록 파일과 대기 화면에도 쓰임
STATS_TITLE = "오늘 기록 (F1)"
STATS_SUMMARY = "{판수}판, 최고 {코인}코인"
STATS_CHIPS = "받은 칩 {받은}, 준 칩 {준}"
STATS_COUNT = "{명}명"


def fill(text, **values):
    """중괄호 자리에 값을 넣는다. 잘못 고친 중괄호가 있어도 게임이 멈추지 않는다."""
    try:
        return text.format(**values).strip()
    except (KeyError, IndexError, ValueError, AttributeError):
        return text
