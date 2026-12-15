"""브라우저 버전 만들기. web/template.html 에 설정, 글자, 그림을 넣어 slot-machine.html 한 파일로 만든다.

    python -m tools.build_web

config/settings.py, config/texts.py, assets/images/, assets/sounds/ 를 고친 뒤에는 이 명령으로 다시 만드세요.
만들어진 slot-machine.html 은 인터넷 없이 더블클릭만으로 실행됩니다.
"""
import base64
import json
from pathlib import Path

from config import settings as cfg
from config import texts

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "web" / "template.html"
OUTPUT = ROOT / "slot-machine.html"
IMAGES = ROOT / "assets" / "images"
SOUNDS = ROOT / "assets" / "sounds"
SOUND_NAMES = ["spin", "reel_stop", "win", "jackpot", "six", "cashout"]       # ui/sound.py 와 같은 이름
SOUND_TYPES = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg"}  # 파이썬 버전과 같은 순서로 찾는다


def _constants(module):
    """대문자로 된 값 중 자바스크립트로 옮길 수 있는 것만."""
    values = {}
    for name, value in vars(module).items():
        if name.isupper():
            try:
                json.dumps(value)
            except TypeError:
                continue
            values[name] = value
    return values


def _script_value(value, indent=None):
    # 글자 안에 </script> 가 있어도 페이지가 깨지지 않게
    return json.dumps(value, ensure_ascii=False, indent=indent).replace("</", "<\\/")


def _sounds():
    """효과음 파일. 이름마다 wav, ogg, mp3 순서로 먼저 있는 것 하나."""
    found = {}
    for name in SOUND_NAMES:
        for ext, kind in SOUND_TYPES.items():
            path = SOUNDS / (name + ext)
            if path.exists():
                found[name] = f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
                break
    return found


def build():
    """만들어질 페이지의 글자."""
    page = TEMPLATE.read_text(encoding="utf-8")
    images = {path.stem: "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
              for path in sorted(IMAGES.glob("*.png"))}
    parts = {
        "SETTINGS": _script_value(_constants(cfg), indent=1),
        "TEXTS": _script_value(_constants(texts), indent=1),
        "IMAGES": _script_value(images, indent=0),
        "SOUNDS": _script_value(_sounds(), indent=0),
    }
    for name, value in parts.items():
        marker = f"/*@{name}@*/null"
        if page.count(marker) != 1:
            raise ValueError(f"web/template.html 에 {marker} 가 한 번 있어야 합니다")
        page = page.replace(marker, value)
    return page


def main():
    OUTPUT.write_text(build(), encoding="utf-8", newline="\n")
    print(f"만들었습니다: {OUTPUT.name} ({OUTPUT.stat().st_size // 1024}KB)")


if __name__ == "__main__":
    main()
