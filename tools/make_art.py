"""게임 그림(PNG)을 코드로 그려 assets/images 에 저장한다.

    python -m pip install numpy pillow
    python -m tools.make_art

게임을 실행할 때는 필요 없다. 만들어진 PNG를 직접 그린 그림으로 바꿔도 된다(크기만 유지).
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "assets" / "images"
W, H = 640, 360
rng = np.random.default_rng(7)

yy, xx = np.mgrid[0:H, 0:W].astype(float)


# ---------------------------------------------------------------- 공통 도구
def noise(h, w, block):
    small = rng.random((h // block + 2, w // block + 2))
    return np.repeat(np.repeat(small, block, 0), block, 1)[:h, :w]


def smooth_noise(h, w, size):
    small = Image.fromarray((rng.random((h // size + 3, w // size + 3)) * 255).astype("uint8"))
    big = small.resize((w + size * 2, h + size * 2), Image.BICUBIC)
    return np.asarray(big, float)[size:size + h, size:size + w] / 255


def texture(base, spread=0.5, stain=0.5):
    """낡은 금속·콘크리트 느낌의 거친 픽셀 질감."""
    n = 0.55 * noise(H, W, 2) + 0.3 * noise(H, W, 4) + 0.15 * noise(H, W, 10)
    value = 1 + spread * (n - 0.5) * 2
    dirt = smooth_noise(H, W, 26)
    value *= 1 - stain * np.clip((dirt - 0.5) * 3, 0, 1)
    return np.asarray(base, float)[None, None] * value[..., None]


def polygon(points):
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return np.asarray(mask) > 127


def glow(x, y, radius, power=2.0):
    d = np.sqrt((xx - x) ** 2 + (yy - y) ** 2) / radius
    return np.clip(1 - d, 0, 1) ** power


class Scene:
    def __init__(self):
        self.img = np.zeros((H, W, 3))
        self.emit = np.zeros((H, W, 3))     # 조명을 받지 않고 스스로 빛나는 부분

    def fill(self, points, base, spread=0.5, stain=0.5, shade=1.0):
        mask = polygon(points)
        self.img[mask] = (texture(base, spread, stain) * np.broadcast_to(
            np.asarray(shade, float)[..., None] if np.ndim(shade) else shade, (H, W, 3)
            if not np.ndim(shade) else (H, W, 1)))[mask]
        return mask

    def line(self, points, color, width=1):
        layer = Image.new("L", (W, H), 0)
        ImageDraw.Draw(layer).line(points, fill=255, width=width)
        mask = np.asarray(layer) > 127
        wear = 0.6 + 0.8 * noise(H, W, 3)
        self.img[mask] = (np.asarray(color, float)[None, None] * wear[..., None])[mask]

    def rivet(self, x, y):
        self.img[y - 1:y + 2, x - 1:x + 2] = (30, 10, 8)
        self.img[y - 1:y + 1, x - 1:x + 1] = (190, 90, 60)


def mirror(points):
    return [(W - x, y) for x, y in points]


# ---------------------------------------------------------------- 방과 기계
def make_room():
    s = Scene()
    full = [(0, 0), (W, 0), (W, H), (0, H)]

    # 콘크리트 벽과 타일 줄눈
    s.fill(full, (74, 82, 66), 0.55, 0.65)
    for x in range(-20, W, 74):
        s.line([(x, 0), (x, H)], (26, 30, 24), 2)
    for y in range(34, H, 62):
        s.line([(0, y), (W, y)], (26, 30, 24), 2)
    # 흘러내린 녹물 자국
    for _ in range(26):
        x, top, length = rng.integers(0, W), rng.integers(0, 120), rng.integers(50, 230)
        width = rng.integers(2, 7)
        fade = np.clip(1 - (yy - top) / length, 0, 1) * (yy >= top) * (np.abs(xx - x) < width)
        fade = fade * (0.4 + 0.6 * noise(H, W, 2))
        s.img = s.img * (1 - 0.75 * fade[..., None]) + np.array((58, 24, 12)) * 0.5 * fade[..., None]

    # 천장 파이프
    for y, r, base in ((10, 7, (92, 58, 40)), (26, 4, (70, 74, 62))):
        band = np.abs(yy - y) <= r
        round_shade = np.sqrt(np.clip(1 - ((yy - y + r * 0.3) / (r * 1.3)) ** 2, 0, 1))
        s.img[band] = (texture(base, 0.5, 0.6) * round_shade[..., None] * 1.1)[band]
        for x in (96, 560):
            s.img[int(y - r - 1):int(y + r + 2), x:x + 8] *= 0.55

    # 왼쪽: 벽에 못 박힌 낡은 종이 (배수표)
    s.fill([(14, 66), (166, 70), (166, 278), (14, 274)], (10, 10, 8), 0.2, 0)
    edge = [(10, 60)]
    edge += [(x, 60 + rng.integers(-1, 3)) for x in range(18, 160, 8)] + [(162, 62)]
    edge += [(162 + rng.integers(-3, 2), y) for y in range(70, 266, 8)] + [(160, 270)]
    edge += [(x, 270 + rng.integers(-3, 3)) for x in range(152, 12, -8)] + [(10, 268)]
    s.fill([(int(a), int(b)) for a, b in edge], (232, 208, 156), 0.12, 0.2)
    for x, y in ((18, 67), (154, 69), (18, 262), (153, 263)):
        s.rivet(x, y)

    # 오른쪽: 낡은 모니터(보상표)와 선반
    s.fill([(528, 86), (636, 86), (640, 94), (640, 238), (524, 238), (524, 94)], (96, 92, 74), 0.35, 0.5)
    s.line([(526, 92), (526, 236)], (150, 142, 110), 2)
    s.line([(528, 87), (638, 87)], (160, 150, 118), 2)
    s.fill([(531, 95), (633, 95), (633, 217), (531, 217)], (18, 18, 14), 0.3, 0)
    for x in (546, 560):
        s.rivet(x, 227)
    for x in range(590, 630, 5):
        s.line([(x, 222), (x, 232)], (30, 28, 22), 2)
    s.fill([(508, 238), (W, 238), (W, 250), (500, 250)], (86, 56, 36), 0.5, 0.4)
    s.line([(500, 250), (W, 250)], (10, 7, 5), 2)
    s.line([(508, 238), (W, 238)], (140, 92, 58), 1)

    # 아래쪽 어둠 속 선반 물건: 초와 병
    s.fill([(500, 340), (W, 340), (W, 352), (494, 352)], (70, 46, 30), 0.5, 0.4)
    for x, top, width in ((590, 296, 12), (612, 310, 9), (40, 306, 12), (64, 318, 9)):
        s.fill([(x - width // 2, top), (x + width // 2, top), (x + width // 2 + 1, 341),
                (x - width // 2 - 1, 341)], (196, 178, 138), 0.2, 0.2, 0.8)
        for _ in range(3):
            dx, drop = rng.integers(-width // 2, width // 2), rng.integers(6, 20)
            s.line([(x + int(dx), top), (x + int(dx), top + int(drop))], (236, 220, 180), 2)
        s.line([(x, top - 3), (x, top)], (20, 14, 10), 1)
    bottle = [(528, 292), (536, 292), (536, 304), (543, 314), (543, 341), (521, 341), (521, 314), (528, 304)]
    s.fill(bottle, (52, 92, 58), 0.35, 0.2)
    s.line([(525, 316), (525, 338)], (130, 180, 130), 1)
    s.fill([(523, 320), (541, 320), (541, 334), (523, 334)], (190, 170, 130), 0.2, 0.3)
    s.fill([(0, 340), (134, 340), (140, 352), (0, 352)], (70, 46, 30), 0.5, 0.4)

    make_cabinet(s)

    # ---------------- 조명 ----------------
    light = np.zeros((H, W, 3)) + np.array((0.15, 0.16, 0.15))
    light += glow(320, 150, 250, 1.5)[..., None] * np.array((1.1, 0.72, 0.42)) * 0.95
    light += glow(320, 270, 220, 1.6)[..., None] * np.array((0.9, 0.5, 0.3)) * 0.7
    light += glow(88, 130, 170, 1.2)[..., None] * np.array((0.98, 0.88, 0.64)) * 1.15
    light += glow(88, 220, 130, 1.4)[..., None] * np.array((0.95, 0.8, 0.5)) * 0.65
    light += glow(582, 150, 150, 1.1)[..., None] * np.array((0.55, 1.0, 0.6)) * 1.0
    light += glow(590, 300, 120, 1.1)[..., None] * np.array((1.2, 0.8, 0.4)) * 1.1
    light += glow(50, 312, 90, 1.4)[..., None] * np.array((1.2, 0.75, 0.35)) * 0.9
    vignette = np.clip(1.25 - 0.75 * np.sqrt(((xx - 320) / 400) ** 2 + ((yy - 180) / 260) ** 2), 0.15, 1)
    result = s.img * light * vignette[..., None]
    return posterize(result, 26, 0.55)


def make_cabinet(s):
    red, dark = (168, 40, 24), (96, 24, 16)

    # 뒤쪽 그림자
    s.fill([(164, 60), (476, 60), (500, 360), (140, 360)], (8, 5, 4), 0.2, 0)

    # 머리 부분
    head = [(202, 4), (438, 4), (464, 54), (176, 54)]
    s.fill(head, red, 0.55, 0.45, 0.85)
    s.fill([(202, 4), (214, 4), (200, 54), (176, 54)], red, 0.5, 0.4, 1.25)
    s.fill(mirror([(202, 4), (214, 4), (200, 54), (176, 54)]), red, 0.5, 0.4, 0.7)
    s.line([(202, 4), (438, 4)], (235, 110, 70), 2)
    s.line([(202, 4), (176, 54)], (225, 95, 60), 2)
    s.line([(214, 4), (200, 54)], (40, 8, 6), 2)
    s.line([(426, 4), (440, 54)], (40, 8, 6), 2)

    # 기둥
    left = [(176, 54), (198, 64), (198, 234), (168, 250)]
    s.fill(left, red, 0.55, 0.5, 1.0)
    s.fill(mirror(left), red, 0.55, 0.5, 0.75)
    s.line([(176, 54), (168, 250)], (225, 95, 60), 2)
    s.line([(198, 64), (198, 234)], (30, 6, 5), 2)
    s.line([(442, 64), (442, 234)], (200, 80, 50), 2)
    s.line([(464, 54), (472, 250)], (30, 6, 5), 2)
    for y in (78, 118, 158, 198, 226):
        s.rivet(184 - (y - 78) // 40, y)
        s.rivet(456 + (y - 78) // 40, y)

    # 램프가 들어가는 가로대
    s.fill([(176, 54), (464, 54), (442, 66), (198, 66)], dark, 0.5, 0.3, 1.1)
    s.line([(176, 54), (464, 54)], (30, 6, 5), 2)
    s.line([(198, 66), (442, 66)], (220, 90, 55), 1)

    # 릴이 들어가는 검은 화면
    inner = [(198, 66), (442, 66), (442, 234), (198, 234)]
    s.fill(inner, (16, 8, 8), 0.4, 0)
    s.fill([(206, 72), (434, 72), (434, 226), (206, 226)], (5, 3, 4), 0.2, 0)

    # 아래턱, 조작대
    s.fill([(198, 234), (442, 234), (472, 250), (168, 250)], red, 0.55, 0.4, 1.35)
    s.line([(198, 234), (442, 234)], (30, 6, 5), 2)
    desk = [(168, 250), (472, 250), (492, 292), (148, 292)]
    s.fill(desk, red, 0.7, 0.45, 1.15)
    s.line([(168, 250), (472, 250)], (20, 5, 4), 2)
    s.fill([(148, 292), (492, 292), (492, 360), (148, 360)], dark, 0.6, 0.5, 1.0)
    s.line([(148, 292), (492, 292)], (240, 110, 70), 2)
    s.line([(148, 295), (492, 295)], (25, 6, 5), 2)
    for x in (156, 484):
        for y in (306, 330, 352):
            s.rivet(x, y)

    # 표시창 두 개 (코인, 안내문)
    for box in ((216, 10, 424, 49), (182, 246, 458, 288)):
        x0, y0, x1, y1 = box
        s.fill([(x0 - 3, y0 - 3), (x1 + 3, y0 - 3), (x1 + 3, y1 + 3), (x0 - 3, y1 + 3)], (52, 44, 40), 0.4, 0.3)
        s.line([(x0 - 3, y0 - 3), (x1 + 3, y0 - 3)], (130, 104, 88), 1)
        s.fill([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (6, 5, 6), 0.2, 0)

    # 버튼 받침: 노랑 검정 빗금
    for x0 in (170, 326):
        x1, y0, y1 = x0 + 144, 300, 356
        mask = polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        stripes = ((xx + yy) // 9) % 2 == 0
        s.img[mask] = (texture((220, 165, 40), 0.4, 0.5) * stripes[..., None]
                       + texture((26, 22, 18), 0.4, 0) * ~stripes[..., None])[mask]
        s.line([(x0, y0), (x1, y0)], (250, 210, 100), 1)
        s.line([(x0, y1), (x1, y1)], (10, 8, 6), 2)

    # 레버 축
    s.fill([(470, 132), (492, 138), (492, 204), (470, 212)], (70, 60, 54), 0.45, 0.4)
    s.line([(470, 132), (492, 138)], (150, 130, 112), 2)
    s.fill([(478, 148), (487, 150), (487, 194), (478, 196)], (8, 6, 6), 0.2, 0)


def make_board():
    """기계 옆에서 미끄러져 나오는 확률판."""
    s = Scene()
    w, h = 168, 344
    s.fill([(0, 0), (w, 0), (w, h), (0, h)], (74, 40, 30), 0.45, 0.5)
    s.fill([(6, 6), (w - 6, 6), (w - 6, h - 6), (6, h - 6)], (22, 14, 13), 0.35, 0.2)
    s.line([(0, 0), (w, 0)], (190, 100, 66), 2)
    s.line([(0, 0), (0, h)], (170, 86, 56), 2)
    s.line([(0, h - 2), (w, h - 2)], (12, 6, 5), 3)
    for x in (3, w - 4):
        for y in (4, h // 2, h - 5):
            s.rivet(x, y)
    return posterize(s.img[:h, :w], 26, 0.5)


def make_grain():
    speck = rng.random((256, 256)) ** 3 * 15
    return np.repeat(speck[..., None], 3, 2).astype("uint8")


def posterize(rgb, levels, dither):
    """색 단계를 줄이고 점묘를 섞어 옛날 3D 게임 같은 거친 느낌을 낸다."""
    h, w = rgb.shape[:2]
    bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.47
    pattern = np.tile(bayer, (h // 4 + 1, w // 4 + 1))[:h, :w]
    step = 255 / levels
    out = np.round(np.clip(rgb, 0, 255) / step + pattern[..., None] * dither) * step
    return np.clip(out, 0, 255).astype("uint8")


# ---------------------------------------------------------------- 심볼
SYM, SS = 46, 10                # 완성 크기, 확대해서 그리는 배율
BIG = SYM * SS


class Icon:
    """크게 그려 입체 조명을 넣은 뒤 줄여서 픽셀 그림으로 만든다."""
    def __init__(self):
        self.rgb = np.zeros((BIG, BIG, 3))
        self.alpha = np.zeros((BIG, BIG))

    def mask(self, draw):
        layer = Image.new("L", (BIG, BIG), 0)
        draw(ImageDraw.Draw(layer), SS)
        return layer

    def part(self, draw, color, puff=3.0, shine=0.9, flat=False):
        self.part_mask(self.mask(draw), color, puff, shine, flat)

    def part_mask(self, layer, color, puff=3.0, shine=0.9, flat=False):
        solid = np.asarray(layer, float) / 255
        color = np.asarray(color, float)
        if flat:
            shaded = np.broadcast_to(color, (BIG, BIG, 3))
        else:
            height = np.asarray(layer.filter(ImageFilter.GaussianBlur(puff * SS)), float) / 255
            height = np.sqrt(np.clip(height * 2 - 0.9, 0, 1.2)) * puff * SS * 1.5
            gy, gx = np.gradient(height)
            norm = np.sqrt(gx ** 2 + gy ** 2 + 1)
            light = np.array((-0.5, -0.65, 0.58))
            dot = (-gx * light[0] - gy * light[1] + light[2]) / norm
            # 어두운 쪽은 보라색, 밝은 쪽은 노란색으로 치우치게 해서 색을 풍부하게
            lit = np.clip(dot, 0, 1)[..., None]
            shaded = color * (0.28 + 0.95 * lit) + np.array((34, 4, 46)) * (1 - lit) * 0.7
            shaded = shaded + np.clip(dot - 0.86, 0, 1)[..., None] * 7 * shine * np.array((170, 165, 140))
        a = solid[..., None]
        self.rgb = self.rgb * (1 - a) + shaded * a
        self.alpha = np.maximum(self.alpha, solid)

    def finish(self, outline=(20, 6, 14)):
        rgba = np.dstack([np.clip(self.rgb, 0, 255), self.alpha * 255]).astype("uint8")
        # 가장자리 색이 검게 섞이지 않게 알파를 곱해서 줄인다
        pre = self.rgb * self.alpha[..., None]
        small = np.asarray([np.asarray(Image.fromarray(pre[..., i].astype("float32")).resize(
            (SYM, SYM), Image.BOX)) for i in range(3)]).transpose(1, 2, 0)
        alpha = np.asarray(Image.fromarray(rgba[..., 3]).resize((SYM, SYM), Image.BOX), float) / 255
        small = small / np.maximum(alpha, 0.01)[..., None]
        color = posterize(small, 11, 0.5)
        solid = alpha > 0.45
        out = np.zeros((SYM, SYM, 4), "uint8")
        # 겉에 어두운 테두리 한 줄
        pad = np.pad(solid, 1)
        near = pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
        out[near & ~solid] = (*outline, 255)
        out[solid, :3] = color[solid]
        out[solid, 3] = 255
        return Image.fromarray(out)


def ellipse(cx, cy, rx, ry=None, angle=0):
    ry = rx if ry is None else ry

    def draw(d, s):
        pts = []
        for i in range(120):
            t = i / 120 * math.tau
            x, y = rx * math.cos(t), ry * math.sin(t)
            a = math.radians(angle)
            pts.append(((cx + x * math.cos(a) - y * math.sin(a)) * s,
                        (cy + x * math.sin(a) + y * math.cos(a)) * s))
        d.polygon(pts, fill=255)
    return draw


def poly(*points):
    return lambda d, s: d.polygon([(x * s, y * s) for x, y in points], fill=255)


def stroke(points, width):
    def draw(d, s):
        pts = [(x * s, y * s) for x, y in points]
        d.line(pts, fill=255, width=int(width * s), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = width * s / 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return draw


def curve(p0, p1, p2, n=24):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in np.linspace(0, 1, n)]


def both(*draws):
    def draw(d, s):
        for one in draws:
            one(d, s)
    return draw


def leaf(x0, y0, x1, y1, bulge):
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    nx, ny = -(y1 - y0), x1 - x0
    length = math.hypot(nx, ny)
    nx, ny = nx / length * bulge, ny / length * bulge
    return poly(*(curve((x0, y0), (mx + nx, my + ny), (x1, y1))
                  + curve((x1, y1), (mx - nx, my - ny), (x0, y0))))


def small(image, size=18):
    """확률판에 쓰는 작은 아이콘."""
    return image.resize((size, size), Image.LANCZOS)


def lemon():
    i = Icon()
    i.part(leaf(27, 12, 41, 6, 6), (60, 170, 50), 1.5)
    body = both(ellipse(22, 26, 16, 11.5, -28), ellipse(36, 18.5, 4.5, 3.2, -28), ellipse(8, 33.5, 4, 3, -28))
    i.part(body, (255, 214, 30), 4)
    return i.finish()


def cherry():
    i = Icon()
    i.part(stroke(curve((14, 30), (16, 14), (30, 7)), 2.2), (120, 170, 50), 1)
    i.part(stroke(curve((32, 32), (32, 16), (30, 7)), 2.2), (120, 170, 50), 1)
    i.part(leaf(29, 8, 9, 6, 7), (50, 185, 60), 1.6)
    i.part(ellipse(13.5, 32, 9.5), (240, 24, 44), 3.6, 1.1)
    i.part(ellipse(32.5, 34, 9.5), (240, 24, 44), 3.6, 1.1)
    return i.finish()


def clover():
    i = Icon()
    i.part(stroke(curve((23, 24), (24, 36), (32, 43)), 3), (40, 140, 50), 1)
    for angle in (45, 135, 225, 315):
        a = math.radians(angle)

        def place(x, y):
            return (23 + x * math.cos(a) - y * math.sin(a), 21 + x * math.sin(a) + y * math.cos(a))
        (x1, y1), (x2, y2) = place(12, -5), place(12, 5)
        heart = both(ellipse(x1, y1, 6.4), ellipse(x2, y2, 6.4),
                     poly(place(0.5, 0), place(8.5, -10.6), place(15, -3), place(15, 3), place(8.5, 10.6)))
        i.part(heart, (44, 205, 70), 2.8, 0.7)
    return i.finish()


def bell():
    i = Icon()
    i.part(ellipse(23, 39, 4.6), (220, 120, 30), 1.8)
    i.part(ellipse(23, 7, 4), (235, 160, 30), 1.5)
    side = curve((19, 8), (9, 11), (9.5, 26)) + curve((9.5, 26), (9, 32), (4, 35.5))
    body = poly(*(side + [(46 - x, y) for x, y in reversed(side)]))
    i.part(body, (255, 178, 28), 4.4, 1.1)
    i.part(stroke([(6, 35.5), (40, 35.5)], 3.6), (255, 205, 70), 1.2)
    return i.finish()


def diamond():
    i = Icon()
    top, girdle, bottom = 10, 19, 41
    facets = [
        (((12, top), (19, top), (15, girdle), (4, girdle)), (150, 240, 255)),
        (((19, top), (27, top), (31, girdle), (15, girdle)), (225, 255, 255)),
        (((27, top), (34, top), (42, girdle), (31, girdle)), (90, 190, 245)),
        (((4, girdle), (15, girdle), (23, bottom)), (70, 190, 245)),
        (((15, girdle), (31, girdle), (23, bottom)), (130, 225, 255)),
        (((31, girdle), (42, girdle), (23, bottom)), (30, 110, 210)),
    ]
    for points, color in facets:
        i.part(poly(*points), color, flat=True)
    i.part(poly((15, 19), (19.5, 19), (22, 33)), (235, 255, 255), flat=True)
    return i.finish((8, 14, 40))


def chest():
    i = Icon()
    i.part(poly((5, 22), (41, 22), (39, 41), (7, 41)), (150, 78, 34), 2.4, 0.4)
    i.part(poly(*(curve((5, 18), (6, 5), (16, 5)) + curve((30, 5), (40, 5), (41, 18)))), (176, 92, 40), 3, 0.5)
    for x, y in ((11, 20), (17, 18), (23, 17), (29, 18), (35, 20), (14, 22), (20, 21), (27, 21), (32, 22)):
        i.part(ellipse(x, y, 3.6, 3), (255, 208, 50), 1.2, 1.2)
    i.part(poly((5, 23), (41, 23), (41, 26), (5, 26)), (250, 180, 50), 0.9)
    for x in (8, 34):
        i.part(poly((x, 26), (x + 4, 26), (x + 4, 41), (x, 41)), (235, 160, 45), 0.9)
    i.part(poly((18.5, 24), (27.5, 24), (27.5, 34), (18.5, 34)), (255, 205, 70), 1.4)
    i.part(both(ellipse(23, 28, 1.6), poly((22.3, 28), (23.7, 28), (24, 32), (22, 32))), (40, 14, 10), flat=True)
    return i.finish()


def seven():
    shape = [(7, 6), (39, 6), (39, 14), (27, 41), (15, 41), (26, 16), (14, 16), (14, 19), (7, 19)]
    i = Icon()
    layer = i.mask(poly(*shape)).filter(ImageFilter.MaxFilter(SS * 4 + 1))
    i.part_mask(layer, (255, 190, 50), 1.6, 1.1)
    i.part(poly(*shape), (235, 22, 34), 2.6, 1.0)
    return i.finish()


def six():
    ring = curve((32, 5), (10, 10), (10, 29), 40)
    i = Icon()
    shape = both(stroke(ring, 8.5), ellipse(23, 30, 14.5, 12.5),
                 poly((12, 38), (15, 38), (13.5, 45)), poly((20, 41), (24, 41), (22, 46)),
                 poly((29, 39), (33, 39), (31, 44)))
    layer = i.mask(shape)
    ImageDraw.Draw(layer).ellipse((17 * SS, 25.5 * SS, 29 * SS, 35.5 * SS), fill=0)
    i.part_mask(layer, (255, 26, 20), 2.6, 0.9)
    return i.finish((50, 0, 4))


# ---------------------------------------------------------------- 레버 공, 버튼
def lever_ball():
    i = Icon()
    i.part(ellipse(23, 23, 20), (215, 26, 22), 7.5, 1.2)
    return i.finish()


def button(color, w=128, h=40):
    scale = 6
    layer = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(layer).rounded_rectangle((0, 0, w * scale - 1, (h - 4) * scale), 12 * scale, fill=255)
    solid = np.asarray(layer, float) / 255
    y = np.linspace(0, 1, h * scale)[:, None]
    shade = 1.25 - 0.75 * y
    shade = shade + 0.5 * np.clip(1 - np.abs(y - 0.14) / 0.08, 0, 1)
    rgb = np.asarray(color, float) * (shade * np.ones((1, w * scale)))[..., None]
    rgb = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).resize((w, h), Image.BOX), float)
    rgb = rgb * (1 + 0.22 * (noise(h, w, 2) - 0.5))[..., None]
    top = np.asarray(layer.resize((w, h), Image.BOX)) > 110
    out = np.zeros((h, w, 4), "uint8")
    side = np.zeros_like(top)
    side[4:] = top[:-4]                                  # 버튼 옆면(두께)
    out[side] = (*[int(c * 0.28) for c in color], 255)
    out[top, :3] = posterize(rgb, 16, 0.5)[top]
    out[top, 3] = 255
    return Image.fromarray(out)


def save(image, name):
    OUT.mkdir(parents=True, exist_ok=True)
    if isinstance(image, np.ndarray):
        image = Image.fromarray(image)
    image.save(OUT / f"{name}.png")


def main():
    save(make_room(), "room")
    save(make_board(), "odds_board")
    save(make_grain(), "grain")
    for name, draw in (("lemon", lemon), ("cherry", cherry), ("clover", clover), ("bell", bell),
                       ("diamond", diamond), ("treasure", chest), ("seven", seven), ("six", six),
                       ("lever_ball", lever_ball)):
        icon = draw()
        save(icon, name)
        save(small(icon), name + "_small")
    save(button((205, 34, 28)), "button_pull")
    save(button((38, 150, 66)), "button_stop")
    print(f"{OUT} 에 저장했습니다")


if __name__ == "__main__":
    main()
