"""효과음. assets/sounds 에 파일이 있으면 재생하고 없으면 조용히 넘어간다."""
from pathlib import Path

import pygame

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "sounds"
NAMES = ["spin", "reel_stop", "win", "jackpot", "six", "cashout"]


class Sounds:
    def __init__(self):
        self._sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
        except pygame.error:
            return                      # 소리 장치가 없어도 게임은 진행
        for name in NAMES:
            for ext in (".wav", ".ogg", ".mp3"):
                path = FOLDER / (name + ext)
                if path.exists():
                    try:
                        self._sounds[name] = pygame.mixer.Sound(str(path))
                        break
                    except pygame.error:
                        continue

    def play(self, name):
        if name in self._sounds:
            self._sounds[name].play()
