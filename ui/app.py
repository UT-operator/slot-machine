"""게임 진행: 대기 -> 회전 -> 결과 공개 -> 선택 -> ... -> 최종 결과."""
import math
from pathlib import Path

import pygame

from config import settings as cfg
from controls import keyboard
from controls import lever as lever_module
from controls.actions import Action
from controls.lever import Lever
from core import machine, odds, records
from core.bets import BETS
from core.game import Game, multiply
from ui import draw, options
from ui.reels import Reels
from ui.sound import Sounds

ATTRACT, SPIN, REVEAL, DECIDE, RESULT = "attract", "spin", "reveal", "decide", "result"
# 처음 켰을 때 릴에 놓인 그림
IDLE_GRID = [[(r * 2 + c) % len(machine.SYMBOL_NAMES) for c in range(machine.COLS)]
             for r in range(machine.ROWS)]
DANGER_FULL = 0.6            # 666 확률이 이만큼이면 방이 가장 붉다
HOLD_DELAY, HOLD_GAP = 0.4, 0.05    # 설정 화면에서 좌우 키를 누르고 있을 때
COMBO_FASTEST = 0.16         # 줄이 아주 많을 때 터지는 간격
RECORD_FOLDER = Path(__file__).resolve().parent.parent / "records"


class App:
    def __init__(self, record_folder=RECORD_FOLDER, rng=None, settings=None, lever=None):
        self.rng = rng
        self.options = settings or options.Options()
        self.lever = lever or Lever()  # start()를 부르기 전에는 연결하지 않는다
        self.bet_index = 0            # 대기 화면에서 고른 배팅
        self.pop_times = []           # 맞은 줄이 하나씩 터지는 시각
        self._pops_heard = 0
        self._lever_waiting = False   # 당겨진 레버를 아직 풀어주지 않았는지
        self.menu_open = False
        self.menu_page = 0
        self.menu_row = 0
        self._held = 0.0
        self.menu_time = 0.0
        self.records = records.RecordBook(record_folder)
        self.sounds = Sounds()
        self.running = True
        self.show_stats = False
        self.last_record = None       # 방금 끝난 손님의 기록
        self.clock = 0.0              # 켜진 뒤 흐른 시간 (촛불, 조명용)
        self.grid = IDLE_GRID         # 지금 릴에 놓인 그림
        self.odds_open = False
        self.odds_time = 0.0
        self.estimate = odds.Estimate()
        self._to_attract()

    # ---------------- 입력 ----------------
    def handle(self, action):
        if action is Action.QUIT:
            self.running = False
        elif action is Action.STATS:
            self.show_stats = not self.show_stats
        elif action is Action.RESET:
            self._show_menu(False)
            self._reset()
        elif action is Action.MENU:
            self._show_menu(not self.menu_open)
        elif self.menu_open:
            self._use_menu(action)
        elif action is Action.CLOSE:
            if self.odds_open:
                self._show_odds(False)
        elif action is Action.ODDS:
            self._show_odds(not self.odds_open)
        elif action in (Action.LEFT, Action.DOWN):
            self.choose_bet(self.bet_index - 1)
        elif action in (Action.RIGHT, Action.UP):
            self.choose_bet(self.bet_index + 1)
        elif action is Action.PULL:
            if self.state == ATTRACT or (self.can_leave_result and self.result.is_six):
                self.game = Game(self.rng, self.bet)     # 게임오버 뒤에는 같은 배팅으로 바로 다시 시작
                self._spin()
            elif self.state == DECIDE:
                self._spin()
            elif self.can_leave_result:
                self._to_attract()
            # 회전 중이거나 결과 공개 중이면 무시
        elif action is Action.STOP:
            if self.state == ATTRACT:
                self.choose_bet(self.bet_index + 1)
            elif self.state == DECIDE:
                self.game.stop()
                self._finish()
            elif self.can_leave_result:
                self._to_attract()

    @property
    def bet(self):
        return BETS[self.bet_index]

    def choose_bet(self, index):
        """대기 화면에서만 바꿀 수 있다. 끝을 넘으면 처음으로 돌아간다."""
        if self.state == ATTRACT:
            self.bet_index = index % len(BETS)
            self.time = 0.0

    @property
    def can_leave_result(self):
        if self.state != RESULT:
            return False
        return self.time >= (cfg.GAMEOVER_HOLD if self.result.is_six else cfg.RESULT_HOLD)

    @property
    def can_pull(self):
        return self.state in (ATTRACT, DECIDE) or self.can_leave_result

    # ---------------- 설정 화면 ----------------
    def _show_menu(self, is_open):
        self.menu_open = is_open
        self.menu_time = 0.0

    def _use_menu(self, action):
        self.menu_time = 0.0
        rows = len(self.menu_rows) + 1          # 마지막 줄은 처음 값으로 되돌리기
        if action is Action.ODDS:               # Tab
            self.menu_page = (self.menu_page + 1) % len(options.PAGES)
            self.menu_row = 0
        elif action is Action.UP:
            self.menu_row = (self.menu_row - 1) % rows
        elif action is Action.DOWN:
            self.menu_row = (self.menu_row + 1) % rows
        elif action is Action.CLOSE:
            self._show_menu(False)
        elif action in (Action.LEFT, Action.RIGHT, Action.PULL, Action.STOP):
            mix = self.options.mix
            if self.menu_item:
                self.options.step(self.menu_item.key, -1 if action is Action.LEFT else 1)
            elif action is not Action.LEFT:
                self.options.reset(self.menu_page)
            if self.options.mix != mix:
                self.estimate.restart()

    @property
    def menu_rows(self):
        return options.PAGES[self.menu_page][1]

    @property
    def menu_item(self):
        """고른 설정 줄. 되돌리기 줄이면 None."""
        return self.menu_rows[self.menu_row] if self.menu_row < len(self.menu_rows) else None

    def click_menu(self, row, action):
        """마우스로 설정 화면을 눌렀을 때. row가 None이면 줄이 아닌 곳."""
        if row is not None and row <= len(self.menu_rows):
            self.menu_row = row
        if action is not None:
            self._use_menu(action)

    def hold(self, action, dt):
        """설정 화면에서 좌우 키를 누르고 있으면 숫자가 계속 바뀐다."""
        if action is None or not self.menu_open or not self.menu_item or not self.menu_item.is_number:
            self._held = 0.0
            return
        self._held += dt
        while self._held >= HOLD_DELAY:
            self._held -= HOLD_GAP
            self._use_menu(action)

    # ---------------- 실물 레버 ----------------
    def _update_lever(self):
        if self.lever.poll():
            self._lever_waiting = True
            if not self.menu_open:
                self.handle(Action.PULL)
        # 다시 당겨도 되는 때가 오면 잠금을 풀어준다
        if self._lever_waiting and (self.can_pull or self.menu_open):
            self._lever_waiting = False
            self.lever.unlock()

    @property
    def lever_trouble(self):
        """직원이 알아야 하는 레버 문제. 없으면 None."""
        status = self.lever.status
        return status if status in (lever_module.LOST, lever_module.JAM) else None

    # ---------------- 시간 흐름 ----------------
    def update(self, dt):
        self.clock += dt
        self._update_lever()
        self.estimate.work()
        if self.menu_open:              # 설정을 바꾸는 동안 게임은 멈춰 있다
            self.menu_time += dt
            if self.menu_time >= cfg.MENU_TIMEOUT:
                self._show_menu(False)
            return
        self.time += dt
        self.odds_time += dt
        if self.odds_open and self.odds_time >= cfg.ODDS_TIMEOUT:
            self._show_odds(False)
        if self.state == SPIN:
            stopped = self.stopped_reels
            if stopped > self._reels_heard:
                self._reels_heard = stopped
                self.sounds.play("reel_stop")
            if self.time >= self.reels.duration:
                self._set(REVEAL)
                self._pops_heard = 0
                self._play_result_sound()
        elif self.state == REVEAL:
            if self.popped > self._pops_heard:       # 한 줄 터질 때마다
                self._pops_heard = self.popped
                self.sounds.play("win")
            if self.time >= self.reveal_time:
                if self.game.is_over:
                    self._finish()
                else:
                    self._set(DECIDE)
        elif self.state == ATTRACT and self.time >= cfg.BET_TIMEOUT:
            self.choose_bet(0)
        elif self.state == DECIDE and self.time >= cfg.DECIDE_TIMEOUT:
            self.handle(Action.STOP)
        elif self.state == RESULT and self.time >= cfg.RESULT_TIMEOUT:
            self._to_attract()

    # ---------------- 화면이 읽어 가는 값 ----------------
    @property
    def stopped_reels(self):
        return self.reels.stopped(self.time) if self.state == SPIN else machine.COLS

    @property
    def danger(self):
        """방이 얼마나 붉어질지. 0 ~ 1."""
        if self.menu_open and self.menu_item and self.menu_item.key == "scary":
            return 1.0                  # 무서운 연출을 미리 보여준다
        if self.game is None:            # 많이 걸수록 시작 전부터 조금씩 붉다
            return 0.35 * self.bet_index / max(1, len(BETS) - 1)
        if self.result.is_six and self.state in (REVEAL, RESULT):
            return 1.0
        spin = self.game.spins + (1 if self.state == DECIDE else 0)
        return min(1.0, self.game.bet.risk_for(spin) / DANGER_FULL) if self.state != RESULT else 0.0

    @property
    def shown_coins(self):
        """회전 중에는 결과를 미리 보여주지 않는다."""
        if self.game is None:
            return self.bet.coins
        if self.state == SPIN:
            return self.result.coins_before
        if self.state == REVEAL:
            if self.popped:              # 줄이 터질 때마다 그만큼씩 올라간다
                before, after = self._coins_after(self.popped - 1), self._coins_after(self.popped)
                ratio = min(1, self.pop_age / 0.2)
            else:
                before, after = self.result.coins_before, self.result.coins_after
                ratio = min(1, self.time / (cfg.REVEAL_TIME * 0.6))
            return round(before + (after - before) * ratio)
        return self.game.coins

    # 동시에 맞은 줄은 한 줄씩 차례로 터진다
    @property
    def popped(self):
        """지금까지 터진 줄 수."""
        if self.result is None or self.result.win is None or self.state == SPIN:
            return 0
        if self.state != REVEAL:
            return len(self.pop_times)
        return sum(self.time >= t for t in self.pop_times)

    @property
    def pop_age(self):
        """마지막 줄이 터지고 흐른 시간."""
        return self.time - self.pop_times[self.popped - 1]

    @property
    def reveal_time(self):
        if self.result.is_six:
            return cfg.SIX_REVEAL_TIME
        return cfg.REVEAL_TIME + (self.pop_times[-1] if self.pop_times else 0)

    def running_multiplier(self, count):
        """앞에서부터 count줄까지 곱한 배수."""
        return math.prod(line.multiplier for line in self.result.win.lines[:count])

    def _coins_after(self, count):
        if count == len(self.pop_times):
            return self.result.coins_after
        return multiply(self.result.coins_before, self.running_multiplier(count), self.game.top)

    @staticmethod
    def _plan_pops(count):
        times, gap = [], cfg.COMBO_STEP
        for _ in range(count):
            times.append(times[-1] + gap if times else 0.0)
            if len(times) > 1:
                gap = max(min(COMBO_FASTEST, cfg.COMBO_STEP), gap * 0.85)
        return times

    # ---------------- 내부 ----------------
    def _set(self, state):
        self.state = state
        self.time = 0.0

    def _to_attract(self):
        self.game = None
        self.result = None
        self.reels = None
        self.bet_index = 0               # 다음 손님이 모르고 큰 배팅으로 시작하지 않게
        self._show_odds(False)
        self._set(ATTRACT)

    def _show_odds(self, is_open):
        self.odds_open = is_open
        self.odds_time = 0.0
        if is_open and self.state == DECIDE:
            self.time = 0.0              # 확률을 읽는 동안 자동으로 멈추지 않게

    def _spin(self):
        can_be_six = self.game.next_risk > 0
        self.result = self.game.pull()
        self.pop_times = self._plan_pops(len(self.result.win.lines) if self.result.win else 0)
        self.reels = Reels(self.grid, self.result, can_be_six)
        self.grid = self.result.grid
        self._reels_heard = 0
        self._set(SPIN)
        self.sounds.play("spin")

    def _play_result_sound(self):
        if self.result.is_six:
            self.sounds.play("six")
        elif self.result.win and self.result.win.is_jackpot:
            self._pops_heard = 1         # 잭팟은 줄 소리 대신 잭팟 소리만
            self.sounds.play("jackpot")

    def _finish(self):
        self.last_record = self.records.add(self.game.coins, self.game.spins, self.game.end_reason,
                                            self.game.bet.coins)
        self._set(RESULT)
        if self.game.coins > 0:
            self.sounds.play("cashout")

    def _reset(self):
        if self.game is not None and self.state != RESULT:
            self.records.add(self.shown_coins, self.game.spins, records.RESET, self.game.bet.coins)
        self._to_attract()


def _make_window(fullscreen):
    if fullscreen:
        return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    return pygame.display.set_mode(cfg.WINDOW_SIZE, pygame.RESIZABLE)


def run():
    pygame.init()
    fullscreen = cfg.FULLSCREEN
    window = _make_window(fullscreen)
    app = App()
    app.lever.start()
    painter = draw.Painter()
    clock = pygame.time.Clock()
    caption = None

    while app.running:
        # 창을 끌거나 잠깐 멈췄을 때 시간이 건너뛰지 않게 제한
        dt = min(clock.tick(cfg.FPS) / 1000, 0.1)
        if caption != app.options["title"]:
            caption = app.options["title"]
            pygame.display.set_caption(caption)
        for event in pygame.event.get():
            action = keyboard.to_action(event)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and app.menu_open:
                app.click_menu(*painter.menu_at(app, event.pos, window.get_size()))
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                bet = painter.bet_at(app, event.pos, window.get_size())
                if bet is not None:
                    app.choose_bet(bet)
                else:
                    action = painter.button_at(app, event.pos, window.get_size())
            if action is Action.FULLSCREEN:
                fullscreen = not fullscreen
                window = _make_window(fullscreen)
            elif action is not None:
                app.handle(action)
        app.hold(keyboard.held_arrow(), dt)
        app.update(dt)
        painter.draw(app, window)
        pygame.display.flip()
    app.lever.close()
    pygame.quit()
