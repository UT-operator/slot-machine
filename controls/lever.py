"""실물 레버(아두이노) 연결. 없거나 끊겨도 게임은 키보드로 계속된다.

시리얼 읽기는 별도 스레드에서 하고, 게임은 poll()로 쌓인 신호만 가져간다.
"""
import queue
import threading
import time

from config import settings as cfg

try:
    import serial
    from serial.tools import list_ports
except ImportError:                      # pyserial이 없으면 키보드만 사용
    serial = list_ports = None

NONE, CONNECTED, LOST, JAM = "none", "connected", "lost", "jam"

# 아두이노와 호환 보드에 쓰이는 USB 칩. 다른 시리얼 장치는 건드리지 않는다
ARDUINO_USB = {0x2341, 0x2A03, 0x1A86, 0x10C4, 0x0403}
HELLO_TIMEOUT = 6.0                      # 우노는 연결하면 재부팅하므로 넉넉히 기다린다
KNOWN = ("READY", "PULL", "LOCKED", "JAM", "POS:")


class Lever:
    def __init__(self, port=None, open_port=None, find_ports=None, retry=2.0):
        self.port = cfg.LEVER_PORT if port is None else port
        self.status = NONE
        self.position = None             # 0(위) ~ 1(아래). 모르면 None
        self._open = open_port or self._open_serial
        self._find = find_ports or self._find_arduino
        self._retry = retry
        self._pulls = queue.Queue()
        self._serial = None
        self._rejected = set()          # 레버가 아니었던 포트. 뽑았다 꽂으면 다시 확인
        self._stop = threading.Event()
        self._thread = None

    # ---------------- 게임이 쓰는 것 ----------------
    def start(self):
        if serial is None and self._open == self._open_serial:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    @property
    def connected(self):
        return self.status in (CONNECTED, JAM)

    def poll(self):
        """지난번 이후 레버가 당겨졌는지."""
        pulled = False
        while True:
            try:
                self._pulls.get_nowait()
                pulled = True
            except queue.Empty:
                return pulled

    def unlock(self):
        """스핀이 끝났으니 레버를 풀어 달라고 알린다."""
        port = self._serial
        if port is not None:
            try:
                port.write(b"U\n")
            except OSError:              # 끊김은 읽기 스레드가 처리한다
                pass

    # ---------------- 별도 스레드 ----------------
    def _run(self):
        while not self._stop.is_set():
            found = [self.port] if self.port else list(self._find())
            self._rejected &= set(found)
            for name in found:
                if name in self._rejected:
                    continue
                self._session(name)
                if self._stop.is_set():
                    return
            self._stop.wait(self._retry)

    def _session(self, name):
        """포트 하나를 열어 끊길 때까지 읽는다."""
        try:
            port = self._open(name)
        except (OSError, ValueError):
            return
        greeted, opened = False, time.monotonic()
        buffer = b""
        try:
            while not self._stop.is_set():
                buffer += port.read(max(1, port.in_waiting))
                *lines, buffer = buffer.split(b"\n")
                buffer = buffer[-200:]
                for line in lines:
                    text = line.decode("ascii", "ignore").strip()
                    if not greeted and text.startswith(KNOWN):
                        greeted = True
                        self._serial = port
                        self.status = CONNECTED
                    if greeted:
                        self._read(text)
                if not greeted and time.monotonic() - opened > HELLO_TIMEOUT:
                    if not self.port:
                        self._rejected.add(name)     # 남의 장치를 계속 열지 않는다
                    return
        except OSError:                  # SerialException도 OSError의 한 종류
            pass
        finally:
            self._serial = None
            self.position = None
            if greeted:
                self.status = LOST
            try:
                port.close()
            except OSError:
                pass

    def _read(self, text):
        if text == "PULL":
            self.status = CONNECTED
            self._pulls.put(True)
        elif text == "JAM":
            self.status = JAM
        elif text == "READY":
            self.status = CONNECTED
        elif text.startswith("POS:"):
            try:
                self.position = min(100, max(0, int(text[4:]))) / 100
            except ValueError:
                pass

    @staticmethod
    def _open_serial(name):
        return serial.Serial(name, 115200, timeout=0.1, write_timeout=0.5)

    @staticmethod
    def _find_arduino():
        return [p.device for p in list_ports.comports() if p.vid in ARDUINO_USB]
