import time
import unittest

from controls.lever import CONNECTED, JAM, LOST, NONE, Lever


class FakePort:
    """미리 정한 글자를 보내는 시리얼 포트. None을 만나면 선이 뽑힌다."""
    in_waiting = 0

    def __init__(self, *chunks):
        self.chunks, self.sent, self.closed = list(chunks), b"", False

    def read(self, size):
        time.sleep(0.001)
        if not self.chunks:
            return b""
        chunk = self.chunks.pop(0)
        if chunk is None:
            raise OSError("뽑힘")
        return chunk

    def write(self, data):
        self.sent += data

    def close(self):
        self.closed = True


class LeverTest(unittest.TestCase):
    def start(self, *ports, names=("COM9",)):
        ports = list(ports)
        self.opened = []

        def open_port(name):
            self.opened.append(name)
            if not ports:
                raise OSError("없음")
            return ports.pop(0)

        lever = Lever("", open_port, lambda: list(names), retry=0.01)
        self.addCleanup(lever.close)
        lever.start()
        return lever

    def wait(self, check):
        end = time.monotonic() + 3
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.005)
        self.fail("시간 안에 되지 않음")

    def test_split_lines_and_position(self):
        port = FakePort(b"\xff\x00REA", b"DY\r\nPOS:4", b"0\r\nPU", b"LL\r\n")
        lever = self.start(port)
        self.wait(lever.poll)
        self.assertEqual((lever.status, lever.position), (CONNECTED, 0.4))
        self.assertFalse(lever.poll())          # 한 번 당기면 한 번만
        lever.unlock()
        self.assertEqual(port.sent, b"U\n")

    def test_jam_then_ready(self):
        lever = self.start(FakePort(b"READY\n", b"JAM\n"))
        self.wait(lambda: lever.status == JAM)
        self.assertTrue(lever.connected)

    def test_unplug_and_reconnect(self):
        lever = self.start(FakePort(b"READY\n", None), FakePort(), FakePort())
        self.wait(lambda: lever.status == LOST)
        lever.unlock()                          # 끊긴 상태에서도 멈추지 않는다
        self.wait(lambda: len(self.opened) >= 2)

    def test_other_devices_are_opened_only_once(self):
        import controls.lever as module
        before, module.HELLO_TIMEOUT = module.HELLO_TIMEOUT, 0.05
        self.addCleanup(setattr, module, "HELLO_TIMEOUT", before)
        other = FakePort(b"temperature 21\n")
        lever = self.start(other, FakePort(), FakePort())
        self.wait(lambda: other.closed)
        time.sleep(0.1)
        self.assertEqual((self.opened, lever.status), (["COM9"], NONE))

    def test_no_lever(self):
        lever = self.start(names=())
        self.assertFalse(lever.poll() or lever.connected)
        lever.unlock()


if __name__ == "__main__":
    unittest.main()
