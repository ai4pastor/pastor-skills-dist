"""움직이는 디자인 공통 엔진 — 프레임마다 그리는 렌더러의 부품.

시간 모델 (HTML 시안과 같다): T = 완성 영상의 시각(초).
    0 ~ dur            영상·소리. 시작 화면은 그 위에 겹친다(0 ~ intro).
    dur ~ dur+outro    끝 화면. 영상은 마지막 프레임에 멈춘다.
형식마다 frame(T, src) 가 T 만 보고 한 장을 그린다 → 미리보기(정지 그림)와 렌더 결과가 같다.
"""
from __future__ import annotations

from pathlib import Path
import math
import os
import re
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import shorts_env as env

MAX_UPSCALE = 1.8  # 원본을 이보다 크게 키우면 흐려진다 (1080p 유튜브판 기준, 2026-10-02 실측)


# ---------- 시간 ----------
def clamp(v, a, b):
    return a if v < a else b if v > b else v


def prog(T, a, b):
    """a~b 구간에서 0→1 (구간 밖은 0 또는 1)."""
    if b <= a:
        return 1.0 if T >= b else 0.0
    return clamp((T - a) / (b - a), 0.0, 1.0)


def ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = clamp(t, 0.0, 1.0)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_back(t):
    t = clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def lerp(a, b, t):
    return a + (b - a) * t


# ---------- 색 ----------
def col(spec) -> tuple:
    """'#RRGGBB' · '#RRGGBBAA' · 'rgba(r,g,b,a)' · (r,g,b[,a]) → (r,g,b,a)."""
    if isinstance(spec, tuple):
        return spec if len(spec) == 4 else spec + (255,)
    s = spec.strip()
    if s.startswith("#"):
        h = s[1:]
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        a = int(h[6:8], 16) if len(h) == 8 else 255
        return (r, g, b, a)
    m = re.match(r"rgba?\(([^)]+)\)", s)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        r, g, b = (int(float(p)) for p in parts[:3])
        a = int(round(float(parts[3]) * 255)) if len(parts) > 3 else 255
        return (r, g, b, a)
    raise ValueError(f"색을 읽을 수 없습니다: {spec}")


def mix(c1, c2, t):
    a, b = col(c1), col(c2)
    return tuple(int(round(lerp(a[i], b[i], t))) for i in range(4))


# ---------- 글꼴 ----------
FONT_FILES = {
    "serif_xb": "NanumMyeongjo-ExtraBold.ttf",
    "serif_b": "NanumMyeongjo-Bold.ttf",
    "serif_r": "NanumMyeongjo-Regular.ttf",
    "sans_black": "Pretendard-Black.otf",
    "sans_xb": "Pretendard-ExtraBold.otf",
    "sans_b": "Pretendard-Bold.otf",
    "sans_sb": "Pretendard-SemiBold.otf",
    "sans_m": "Pretendard-Medium.otf",
    "sans_r": "Pretendard-Regular.otf",
    "sans_l": "Pretendard-Light.otf",
    "batang_b": "GowunBatang-Bold.ttf",
    "batang_r": "GowunBatang-Regular.ttf",
    "latin": "Marcellus-Regular.ttf",
}
# 새로 더한 글꼴이 아직 없을 때(옛 설치) 비슷한 글꼴로 대신한다 — 설치를 다시 하면 제 글꼴로 돌아간다
FONT_FALLBACK = {"sans_black": "sans_xb", "sans_b": "sans_xb", "batang_b": "serif_b", "batang_r": "serif_r"}
_font_cache: dict = {}


def fonts_dir() -> Path:
    return Path(os.environ.get("PASTOR_SHORTS_FONTS") or env.fonts_dir())


def font(key: str, size) -> ImageFont.FreeTypeFont:
    size = max(6, int(round(size)))
    k = (key, size)
    if k not in _font_cache:
        path = fonts_dir() / FONT_FILES[key]
        if not path.is_file() and key in FONT_FALLBACK:
            return font(FONT_FALLBACK[key], size)
        _font_cache[k] = ImageFont.truetype(str(path), size)
    return _font_cache[k]


def text_w(text: str, f, tracking: float = 0.0) -> float:
    """글자 폭(진행 폭). tracking 은 글꼴 크기에 대한 비율(CSS letter-spacing em)."""
    if not text:
        return 0.0
    if not tracking:
        return f.getlength(text)
    return sum(f.getlength(c) for c in text) + tracking * f.size * (len(text) - 1)


class Sprite:
    """미리 그려 둔 글자·도형 조각. (ox, oy) = 그림 안에서 기준점(글자 왼쪽 · 기준선) 자리."""

    def __init__(self, img: Image.Image, ox: float, oy: float, w: float, asc: float = 0, desc: float = 0):
        self.img, self.ox, self.oy, self.w, self.asc, self.desc = img, ox, oy, w, asc, desc

    def scaled(self, k: float) -> "Sprite":
        if abs(k - 1) < 1e-3:
            return self
        w, h = max(1, round(self.img.width * k)), max(1, round(self.img.height * k))
        return Sprite(self.img.resize((w, h), Image.LANCZOS), self.ox * k, self.oy * k, self.w * k,
                      self.asc * k, self.desc * k)


def text_sprite(text: str, f, fill, tracking: float = 0.0, pad: int = 12, shadow=None) -> Sprite:
    asc, desc = f.getmetrics()
    w = text_w(text, f, tracking)
    img = Image.new("RGBA", (int(math.ceil(w)) + pad * 2, asc + desc + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fill = col(fill)

    def draw(dx, dy, color):
        if not tracking:
            d.text((pad + dx, pad + asc + dy), text, font=f, fill=color, anchor="ls")
            return
        x = pad + dx
        for c in text:
            d.text((x, pad + asc + dy), c, font=f, fill=color, anchor="ls")
            x += f.getlength(c) + tracking * f.size

    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d2 = ImageDraw.Draw(sh)
        dx, dy, blur, scol = shadow
        if not tracking:
            d2.text((pad + dx, pad + asc + dy), text, font=f, fill=col(scol), anchor="ls")
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)) if blur else sh)
    draw(0, 0, fill)
    return Sprite(img, pad, pad + asc, w, asc, desc)


def paste(base: Image.Image, sp: Sprite, x: float, baseline: float, opacity: float = 1.0, anchor: str = "l"):
    """sp 를 글자 왼쪽 x(anchor='l') 또는 가운데 x(anchor='c') · 기준선 baseline 에 붙인다."""
    if opacity <= 0.003:
        return
    if anchor == "c":
        x -= sp.w / 2
    elif anchor == "r":
        x -= sp.w
    img = sp.img if opacity >= 0.997 else with_opacity(sp.img, opacity)
    blit(base, img, x - sp.ox, baseline - sp.oy)


def blit(base: Image.Image, img: Image.Image, x: float, y: float):
    """조각 붙이기 — 투명한 판(RGBA)에는 알파 합성으로(paste 를 쓰면 알파가 제곱돼 가장자리가 옅어진다),
    RGB 판에는 알파를 가림판으로. 판 밖으로 나간 부분은 잘라 낸다."""
    x, y = int(round(x)), int(round(y))
    if base.mode == "RGBA" and img.mode == "RGBA":
        sx, sy, dx, dy = max(0, -x), max(0, -y), max(0, x), max(0, y)
        w, h = min(img.width - sx, base.width - dx), min(img.height - sy, base.height - dy)
        if w > 0 and h > 0:
            base.alpha_composite(img, (dx, dy), (sx, sy, sx + w, sy + h))
    else:
        base.paste(img, (x, y), img if img.mode == "RGBA" else None)


def paste_img(base: Image.Image, img: Image.Image, x: float, y: float, opacity: float = 1.0):
    if opacity <= 0.003:
        return
    if img.mode != "RGBA":
        if opacity >= 0.997:
            blit(base, img, x, y)
            return
        img = img.convert("RGBA")
    blit(base, img if opacity >= 0.997 else with_opacity(img, opacity), x, y)


def with_opacity(img: Image.Image, op: float) -> Image.Image:
    a = img.getchannel("A").point(lambda v: int(v * op))
    out = img.copy()
    out.putalpha(a)
    return out


def line_baseline(top: float, line_h: float, f) -> float:
    """CSS 줄 상자(top, line-height) 안의 기준선 — 위아래 여백을 반씩 나누는 CSS 와 같게."""
    asc, desc = f.getmetrics()
    return top + (line_h - (asc + desc)) / 2 + asc


# ---------- 도형 ----------
def rounded_mask(w: int, h: int, r: float, scale: int = 3) -> Image.Image:
    """매끈한 둥근 사각형 가림판 — 크게 그려 줄여서 계단이 없게."""
    big = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius=r * scale, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def diamond(size: float, fill=None, outline=None, width: float = 1.5, scale: int = 4) -> Image.Image:
    """45° 돌린 정사각형(마름모). size = 돌리기 전 한 변."""
    d = size * math.sqrt(2)
    n = int(math.ceil(d)) + 4
    big = Image.new("RGBA", (n * scale, n * scale), (0, 0, 0, 0))
    dr = ImageDraw.Draw(big)
    c = n * scale / 2
    r = d * scale / 2
    pts = [(c, c - r), (c + r, c), (c, c + r), (c - r, c)]
    if fill is not None:
        dr.polygon(pts, fill=col(fill))
    if outline is not None:
        dr.polygon(pts, outline=col(outline), width=max(1, int(round(width * scale))))
    return big.resize((n, n), Image.LANCZOS)


def drop_shadow(size, box, radius=0, offset=(0, 24), blur=30, color=(0, 0, 0, 140)) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(layer).rounded_rectangle([x0 + offset[0], y0 + offset[1], x1 + offset[0], y1 + offset[1]],
                                            radius=radius, fill=col(color))
    return layer.filter(ImageFilter.GaussianBlur(blur))


def radial_bg(size, inner, outer, center, radii, stop=0.72) -> Image.Image:
    """CSS radial-gradient(ellipse rx ry at cx cy, inner 0%, outer stop) 과 같은 배경."""
    import numpy as np
    w, h = size
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xs - center[0]) / radii[0]) ** 2 + ((ys - center[1]) / radii[1]) ** 2)
    t = np.clip(d / stop, 0, 1)[..., None]
    a, b = np.array(col(inner)[:3], np.float32), np.array(col(outer)[:3], np.float32)
    return Image.fromarray((a + (b - a) * t).astype(np.uint8), "RGB")


def vgradient(size, top, bottom, stops=(0.0, 1.0)) -> Image.Image:
    """세로 그라데이션 RGBA. stops = (시작 비율, 끝 비율) — 그 밖은 끝 색 그대로."""
    import numpy as np
    w, h = size
    t = np.clip((np.linspace(0, 1, h, dtype=np.float32) - stops[0]) / max(1e-6, stops[1] - stops[0]), 0, 1)
    a, b = np.array(col(top), np.float32), np.array(col(bottom), np.float32)
    rows = (a + (b - a) * t[:, None]).astype(np.uint8)
    return Image.fromarray(np.repeat(rows[:, None, :], w, axis=1), "RGBA")


# ---------- 줄 나눔 (모든 형식이 같은 규칙) ----------
# 줄 끝에 두면 어색한 낱말 (관형사·한 글자·의존 명사 앞 꾸밈말)
NO_END = {"한", "두", "세", "네", "그", "이", "저", "수", "줄", "것", "데", "안", "못", "잘", "된", "갈", "더", "또",
          "좀", "꼭", "참", "내", "제", "각", "온", "뭐", "몇", "약", "새", "옛", "첫", "총", "아주", "정말", "너무", "참으로"}
# 줄 첫머리에 오면 안 되는 의존 명사 (+토씨)
NO_START = re.compile(r"^(수|줄|것|거|걸|건|게|데|때|뿐|듯|만큼|바|적|채|척|리)(가|는|은|을|를|이|도|에|에는|로|만)?$")
PUNCT = "“”\"'‘’,.?!…"


def _bare(w: str) -> str:
    return w.strip(PUNCT)


def break_cost(prev: str, nxt: str) -> float:
    """prev 뒤에서 줄을 끊을 때의 벌점 — 0 이면 괜찮은 자리."""
    a, b = _bare(prev), _bare(nxt)
    cost = 0.0
    if a in NO_END or (len(a) <= 1 and a not in ("걸", "건")):
        cost += 5000
    if NO_START.match(b):
        cost += 3000
    if re.search(r"고$", a) and re.match(r"^(있|없|싶|계)", b):  # 「받고 / 있다는」 보조 용언을 떼지 않는다
        cost += 3000
    if re.search(r"(는|은|을|ㄹ|던|한|된|할|갈|올|볼|있는|없는|다는)$", a) and len(a) >= 2 and NO_START.match(b):
        cost += 1000
    if prev.rstrip("”\"’'").endswith((",", ".", "?", "!")):
        cost -= 120
    return cost


def split_lines(words: list, widths: list, space: float, max_w: float, max_lines: int = 2):
    """낱말 폭을 재서 고르게 나눈다. 돌려줌: [(시작, 끝), …] 또는 None(안 들어감)."""
    n = len(words)

    def lw(a, b):
        return sum(widths[a:b]) + space * max(0, b - a - 1)

    if lw(0, n) <= max_w:
        return [(0, n)]
    best = None
    if max_lines >= 2:
        for k in range(1, n):
            w1, w2 = lw(0, k), lw(k, n)
            if w1 > max_w or w2 > max_w:
                continue
            cost = abs(w1 - w2) + break_cost(words[k - 1], words[k]) + (20 if w1 < w2 else 0)
            if best is None or cost < best[0]:
                best = (cost, [(0, k), (k, n)])
    if best is None and max_lines >= 3:
        for k in range(1, n - 1):
            for j in range(k + 1, n):
                ws = (lw(0, k), lw(k, j), lw(j, n))
                if max(ws) > max_w:
                    continue
                cost = max(ws) - min(ws) + break_cost(words[k - 1], words[k]) + break_cost(words[j - 1], words[j])
                if best is None or cost < best[0]:
                    best = (cost, [(0, k), (k, j), (j, n)])
    return best[1] if best else None


# ---------- 낱말 차오르는 자막 ----------
class KaraokeCaption:
    """한 줄(cue) 자막 — 흐린 판(아직 안 한 말)·찬 판(한 말)을 미리 그려 두고 낱말 진행만큼 찬 판을 잘라 덮는다.

    style: dict(key, sizes=[…], line_ratio, max_w, tracking, dim, ink, accent, underline(높이) , ul_bottom, max_lines, shadow)
    """

    def __init__(self, words: list, style: dict):
        self.words = words  # [[낱말, 시작, 끝, 강조], …]
        st = style
        toks = [w[0] for w in words]
        lines = None
        for px in st["sizes"]:
            f = font(st["key"], px)
            widths = [text_w(t, f, st.get("tracking", 0)) for t in toks]
            space = f.getlength(" ")
            lines = split_lines(toks, widths, space, st["max_w"], st.get("max_lines", 2))
            if lines:
                break
        if not lines:  # 가장 작은 글자로도 안 들어가면 세 줄까지
            lines = split_lines(toks, widths, space, st["max_w"], 3) or [(0, len(toks))]
        self.f, self.px, self.lines = f, px, lines
        lh = round(px * st.get("line_ratio", 1.37))
        self.line_h = lh
        pad = 24
        self.pad = pad
        self.w = int(st["max_w"] + pad * 2)
        self.h = int(lh * len(lines) + pad * 2)
        self.dim = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        self.full = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        dd, df = ImageDraw.Draw(self.dim), ImageDraw.Draw(self.full)
        self.boxes = []  # 낱말마다 (x0, x1, 줄 위, 줄 아래, 기준선)
        tr = st.get("tracking", 0)
        shadow = st.get("shadow")
        for li, (a, b) in enumerate(lines):
            top = pad + li * lh
            base = line_baseline(top, lh, f)
            lw = sum(widths[a:b]) + space * (b - a - 1)
            x = pad + (st["max_w"] - lw) / 2
            for i in range(a, b):
                t = toks[i]
                hl = bool(words[i][3])
                fill = col(st["accent"] if hl else st["ink"])
                self._text(dd, x, base, t, f, col(st["dim"]), tr)
                if shadow:
                    self._text(df, x + shadow[0], base + shadow[1], t, f, col(shadow[2]), tr)
                self._text(df, x, base, t, f, fill, tr)
                self.boxes.append((x, x + widths[i], top, top + lh, base))
                x += widths[i] + space
        self.style = st

    @staticmethod
    def _text(d, x, base, t, f, fill, tr):
        if not tr:
            d.text((x, base), t, font=f, fill=fill, anchor="ls")
            return
        for c in t:
            d.text((x, base), c, font=f, fill=fill, anchor="ls")
            x += f.getlength(c) + tr * f.size

    @property
    def text_h(self):
        return self.line_h * len(self.lines)

    def image(self, T: float) -> Image.Image:
        """T 시각의 자막 그림 (흐린 판 위에 말한 만큼 찬 판)."""
        out = self.dim.copy()
        st = self.style
        for (w, s, e, hl), (x0, x1, top, bot, base) in zip(self.words, self.boxes):
            p = prog(T, s, max(s + 0.12, e))
            if p <= 0:
                continue
            cx = x0 + (x1 - x0) * p
            l, r = int(x0 - 6), int(math.ceil(cx if p < 1 else x1 + 6))
            if r > l:
                region = self.full.crop((l, int(top) - 4, r, int(bot) + 4))
                out.paste(region, (l, int(top) - 4), region)
            if hl and st.get("underline"):
                u = ease_out(prog(T, s + 0.08, s + 0.5))
                if u > 0:
                    uy = bot - st.get("ul_bottom", 2) - st["underline"]
                    ImageDraw.Draw(out).rounded_rectangle(
                        [x0 - 2, uy, x0 - 2 + (x1 - x0 + 4) * u, uy + st["underline"]],
                        radius=st["underline"] / 2, fill=col(st["accent"]))
        return out


# ---------- 영상 잘라 넣기 ----------
def crop_box(src_w, src_h, box_w, box_h, focus, height_ratio, zoom=1.0, face_x=0.5, face_y=0.4, keep_in=None):
    """창(box_w×box_h)에 넣을 원본 영역 (x0, y0, x1, y1) — 소수점까지 (천천히 당길 때 떨리지 않게).

    height_ratio: 원본 높이의 몇 배를 창 높이로 보여 줄지(작을수록 확대). zoom: 더 당기기.
    어떤 경우에도 창 픽셀 / 원본 픽셀 ≤ MAX_UPSCALE. keep_in: 원본에서 벗어나면 안 되는 영역(옆 화면 글씨 피하기).
    """
    ar = box_w / box_h
    ch = src_h * height_ratio / zoom
    ch = max(ch, box_h / MAX_UPSCALE)
    cw = ch * ar
    if cw > src_w:
        cw, ch = src_w, src_w / ar
    if ch > src_h:
        ch, cw = src_h, src_h * ar
    kx0, ky0, kx1, ky1 = keep_in or (0, 0, src_w, src_h)
    kx0, ky0, kx1, ky1 = max(0, kx0), max(0, ky0), min(src_w, kx1), min(src_h, ky1)
    # 허용 영역보다 넓으면 한도 안에서 더 당겨 맞춘다
    if cw > kx1 - kx0:
        cw2 = max(kx1 - kx0, box_w / MAX_UPSCALE)
        if cw2 < cw:
            cw, ch = cw2, cw2 / ar
    x0 = clamp(focus[0] - cw * face_x, kx0, max(kx0, kx1 - cw))
    y0 = clamp(focus[1] - ch * face_y, ky0, max(ky0, ky1 - ch))
    x0 = clamp(x0, 0, src_w - cw)
    y0 = clamp(y0, 0, src_h - ch)
    return (x0, y0, x0 + cw, y0 + ch)


def crop_resize(frame: Image.Image, box, size) -> Image.Image:
    return frame.resize(size, Image.BICUBIC, box=box)


def upscale_of(box, size) -> float:
    return size[1] / (box[3] - box[1])


# ---------- 프레임 읽기·쓰기 (ffmpeg 관) ----------
class FrameReader:
    """master.mp4 를 처음부터 한 장씩 (RGB) 읽는다."""

    def __init__(self, ff: str, path: Path, w: int, h: int):
        self.w, self.h = w, h
        self.p = subprocess.Popen([ff, "-hide_banner", "-loglevel", "error", "-i", str(path), "-f", "rawvideo",
                                   "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = w * h * 3
        self.last = None

    def next(self) -> Image.Image:
        buf = self.p.stdout.read(self.n)
        if buf and len(buf) == self.n:
            self.last = Image.frombytes("RGB", (self.w, self.h), buf)
        return self.last

    def close(self):
        try:
            self.p.stdout.close()
        except Exception:
            pass
        self.p.wait()


class FrameWriter:
    """그린 프레임을 ffmpeg 로 흘려 mp4 를 만든다. 소리는 master 에서, 끝 화면 동안은 무음."""

    def __init__(self, ff: str, dest: Path, w: int, h: int, fps: float, audio_src: Path, total: float):
        self.err = open(os.devnull, "wb")
        self.p = subprocess.Popen(
            [ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{w}x{h}", "-r", f"{fps:g}", "-i", "-", "-i", str(audio_src),
             "-filter_complex", f"[1:a]apad,atrim=0:{total:.3f}[a]", "-map", "0:v", "-map", "[a]",
             "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dest)],
            stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, img: Image.Image):
        self.p.stdin.write(img.tobytes())

    def close(self):
        self.p.stdin.close()
        err = self.p.stderr.read().decode("utf-8", "replace")
        if self.p.wait() != 0:
            raise RuntimeError("ffmpeg 인코딩 실패: " + err[-800:])


# ---------- 자료 정리 ----------
class Ctx:
    """형식이 쓰는 자료 — 자막(낱말 시간)·핵심 문장·장·설교 정보·원본 크기·초점."""

    def __init__(self, clip: dict, cues: list, dur: float, src_size, fps: float, outro: float, intro: float = 1.4):
        self.clip, self.meta = clip, clip.get("meta", {})
        self.cues, self.dur, self.fps = cues, dur, fps
        self.src_w, self.src_h = src_size
        self.focus = clip.get("focus") or [self.src_w / 2, self.src_h * 0.42]
        self.keep_in = clip.get("keep_in")
        self.intro, self.outro = intro, outro
        self.key_lines = [i for i in clip.get("key_lines", []) if 0 <= i < len(cues)]
        tl = clip.get("turn_line")
        self.turn_line = tl if isinstance(tl, int) and 0 <= tl < len(cues) else None
        self.chapters = []
        for ch in clip.get("chapters", []):
            ci = ch.get("cue", 0)
            if 0 <= ci < len(cues):
                self.chapters.append({"title": ch["title"], "start": 0.0 if ci == 0 else cues[ci]["start"]})
        self.chapters.sort(key=lambda c: c["start"])

    @property
    def total(self):
        return self.dur + self.outro

    def cue_at(self, T):
        """지금 보일 줄 — 말하는 줄, 쉼 동안은 앞 줄을 0.35초 더. 돌려줌 (번호, 줄) 또는 (-1, None)."""
        if T >= self.dur:
            return -1, None
        for i, c in enumerate(self.cues):
            nxt = self.cues[i + 1]["start"] if i + 1 < len(self.cues) else 1e9
            if c["start"] <= T < min(c["end"] + 0.35, nxt):
                return i, c
        return -1, None

    def last_started(self, T):
        idx = -1
        for i, c in enumerate(self.cues):
            if c["start"] <= T:
                idx = i
        return idx

    def chapter_at(self, T):
        cur = None
        for i, ch in enumerate(self.chapters):
            if T >= ch["start"]:
                cur = (i, ch)
        return cur

    def scene_times(self) -> dict:
        """미리보기 장면 — 시작·말하는 중·강조·핵심 문장·끝."""
        cues = [c for c in self.cues if c["words"]] or [{"words": [["", 1.0, 1.5, 0]]}]  # 낱말 없는 줄은 건너뜀
        t = {"시작": 0.55}
        mid = cues[min(len(cues) - 1, max(0, len(cues) // 4))]
        w = mid["words"][min(2, len(mid["words"]) - 1)]
        t["말하는중"] = min(w[1] + 0.05, max(0.6, self.dur - 0.4))
        hl = next(((c, w) for c in cues for w in c["words"] if w[3]), None)
        t["강조"] = hl[1][1] + 0.45 if hl else t["말하는중"]
        kc = self.cues[self.key_lines[0]] if self.key_lines else None
        if kc and kc["words"]:
            t["핵심"] = kc["words"][min(3, len(kc["words"]) - 1)][1] + 0.3
        t["끝"] = self.dur + min(1.6, self.outro * 0.55)
        return t


def words_for_cues(cues_timed: list, words: list, highlight: list) -> list:
    """align() 로 시간이 붙은 줄마다 낱말 시간을 붙인다: [[낱말, 시작, 끝, 강조], …].

    재인식 낱말(words)을 글자 단위로 펼쳐 줄 글자와 맞춘 뒤, 줄 안 낱말마다 첫 글자 시작·끝 글자 끝을 쓴다.
    못 맞춘 낱말은 앞뒤 낱말 사이를 글자 수로 나눈다.
    """
    import difflib

    def norm(s):
        return re.sub(r"[^0-9A-Za-z가-힣]", "", s)

    chars = []
    for w in words:
        t = norm(w["word"])
        if not t:
            continue
        step = (w["end"] - w["start"]) / len(t)
        chars += [(c, w["start"] + k * step, w["start"] + (k + 1) * step) for k, c in enumerate(t)]
    heard = "".join(c for c, _, _ in chars)
    toks_all = [[tok for tok in c["text"].split(" ") if tok] for c in cues_timed]
    script = "".join(norm(t) for toks in toks_all for t in toks)
    sm = difflib.SequenceMatcher(None, script, heard, autojunk=False)
    mapping = {}
    for a0, b0, size in sm.get_matching_blocks():
        for k in range(size):
            mapping[a0 + k] = b0 + k
    out, pos = [], 0
    for c, toks in zip(cues_timed, toks_all):
        ws = []
        for tok in toks:
            n = len(norm(tok))
            idx = [mapping[i] for i in range(pos, pos + n) if i in mapping]
            pos += n
            s = chars[idx[0]][1] if idx else None
            e = chars[idx[-1]][2] if idx else None
            bare = tok.lstrip("“\"‘'(")  # 강조 낱말은 낱말 첫머리가 같을 때만 (「은혜를」 ○ · 「기은혜」 ×)
            ws.append([tok, s, e, 1 if any(h and bare.startswith(h) for h in highlight) else 0])
        # 빈 시간 채우기 — 줄 시간 안에서 글자 수 비례
        cs, ce = c["start"], c["end"]
        known = [(i, w[1], w[2]) for i, w in enumerate(ws) if w[1] is not None]
        lens = [max(1, len(norm(w[0]))) for w in ws]
        for i, w in enumerate(ws):
            if w[1] is not None:
                continue
            prev = next(((j, s, e) for j, s, e in reversed(known) if j < i), None)
            nxt = next(((j, s, e) for j, s, e in known if j > i), None)
            a = prev[2] if prev else cs
            b = nxt[1] if nxt else ce
            j0 = prev[0] + 1 if prev else 0
            j1 = nxt[0] if nxt else len(ws)
            tot = sum(lens[j0:j1]) or 1
            before = sum(lens[j0:i])
            w[1] = a + (b - a) * before / tot
            w[2] = a + (b - a) * (before + lens[i]) / tot
        for w in ws:  # 음성 인식이 numpy 숫자를 줄 수 있다 — 보통 float 로 (Pillow 가 numpy 숫자를 거부한다)
            w[1] = float(round(max(cs, w[1]), 3))
            w[2] = float(round(max(w[1], min(w[2], ce + 0.3)), 3))
        out.append({"text": c["text"], "start": float(cs), "end": float(ce), "words": ws})
    return out


# ---------- 유튜브 화면 덮개 (대략 — 무엇이 가려지는지 보여 주기) ----------
def youtube_ui(img: Image.Image, channel: str = "@채널이름", title: str = "쇼츠 제목") -> Image.Image:
    W, H = img.size
    ui = img.convert("RGBA")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    wt, sh = (255, 255, 255, 235), (0, 0, 0, 120)
    if W > H:  # 롱폼 — 아래 재생 막대·버튼
        layer.alpha_composite(vgradient((W, 220), (0, 0, 0, 0), (0, 0, 0, 190)), (0, H - 220))
        d.rectangle([24, H - 100, W - 24, H - 94], fill=(255, 255, 255, 90))
        d.rectangle([24, H - 100, int(W * 0.38), H - 94], fill=(255, 0, 0, 255))
        f = font("sans_m", 30)
        d.text((30, 30), title, font=font("sans_m", 34), fill=wt)
        d.text((150, H - 52), "0:24 / 6:12", font=f, fill=wt, anchor="lm")
        for i, x in enumerate((40, 90)):
            d.polygon([(x, H - 66), (x + 26, H - 52), (x, H - 38)], fill=wt)
        for x in (W - 220, W - 150, W - 80):
            d.rounded_rectangle([x, H - 68, x + 40, H - 36], radius=6, outline=wt, width=3)
        ui.alpha_composite(layer)
        return ui.convert("RGB")
    for x in (900, 980, 1040):
        d.ellipse([x - 20, 42, x + 20, 82], outline=wt, width=4)
    d.line([(36, 62), (62, 40)], fill=wt, width=5)
    d.line([(36, 62), (62, 84)], fill=wt, width=5)
    fs = font("sans_m", 22)
    for i, label in enumerate(["좋아요", "싫어요", "댓글", "공유", "리믹스"]):
        cy = int(H * 0.50) + i * 128
        d.ellipse([974, cy - 36, 1046, cy + 36], fill=(255, 255, 255, 60), outline=wt, width=3)
        lw = d.textlength(label, font=fs)
        d.text((1010 - lw / 2 + 1, cy + 46), label, font=fs, fill=sh)
        d.text((1010 - lw / 2, cy + 44), label, font=fs, fill=wt)
    d.ellipse([36, 1612, 96, 1672], fill=(200, 200, 200, 255))
    d.text((112, 1622), channel, font=font("sans_sb", 30), fill=wt)
    cw = d.textlength(channel, font=font("sans_sb", 30))
    d.rounded_rectangle([132 + cw, 1618, 232 + cw, 1668], radius=25, fill=(255, 255, 255, 240))
    d.text((182 + cw, 1643), "구독", font=font("sans_sb", 28), fill=(15, 15, 15, 255), anchor="mm")
    d.text((36, 1700), title, font=font("sans_m", 30), fill=wt)
    d.rectangle([0, H - 120, W, H], fill=(15, 15, 15, 235))
    for i in range(5):
        cx = 108 + i * 216
        d.rounded_rectangle([cx - 22, H - 86, cx + 22, H - 46], radius=8, outline=wt, width=3)
    ui.alpha_composite(layer)
    return ui.convert("RGB")
