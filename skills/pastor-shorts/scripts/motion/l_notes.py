"""롱폼 형식 「노트」 (시안 L2 말씀 노트) — 왼쪽 설교 노트 한 장 + 오른쪽 영상 창 + 그 아래 두 줄 자막.

시작(0~4초): 영상·소리는 0초부터 오른쪽 창에서. 노트 종이가 위에서 아래로 펼쳐지고 설교 제목이 한 글자씩 적힌 뒤 밑줄,
  본문·차례·기억할 문장 칸·본문 말씀이 차례로 나타난다.
말하는 중: 자막 두 줄 — 지금 줄은 말한 낱말까지 차오르고(강조 낱말은 살짝 커졌다 돌아오며 뒤에 형광 띠),
  줄이 바뀌면 앞 줄이 작아지며 위로 올라간다. 영상은 컷마다 아주 천천히 당겨진다(넓게 1.56→1.62배 · 가깝게 1.70→1.78배).
장 바뀜: 여백선 위 표시 막대가 다음 장으로 내려가고 지난 장 번호는 체크, 새 장 제목에 형광 띠 · 영상은 넓게↔가깝게 한 번 끊어 바뀜.
핵심 문장: 노트 「기억할 문장」 칸에 펜이 낱말 시각대로 지나가며 적힌다(강조 낱말엔 형광 띠, 적히는 동안 그 칸이 은은하게 밝아짐).
끝(20초): 0~1초 영상 창이 오른쪽 위 빈 틀 자리로 줄며 사라지고 노트가 넓어짐 → 0.8~1.9초 빈 틀 3개(동영상 2칸 704×396 ·
  구독 원 지름 136 — 유튜브 최종 화면 요소 자리) → 1~3.8초 「오늘의 노트」가 차례로 적힘 → 그대로 → 마지막 1초 어둡게 닫힘.

칸이 넘칠 때 (차례·기억할 문장이 많을 때) — _plan() 이 정한다:
  1) 괘선 간격을 56 → 52 → 48 → 44 로 좁히며 노트 글자도 같은 비율로 줄인다(말하는 동안의 노트와 끝 화면이 같은 괘선).
  2) 「본문 말씀」 칸은 남는 줄이 있으면 늘 보이고, 모자라면 노트 맨 아래에 두었다가 기억할 문장이 그 줄까지 내려오기
     직전에 접혀 자리를 내준다(끝 화면 「오늘의 노트」에는 그대로 있다).
  3) 그래도 모자라면(44 에서도) 기억할 문장 칸이 위로 밀리며 오래된 문장부터 접힌다(끝 화면에는 들어가는 만큼 다시 적힌다).
  차례가 6장을 넘으면 지금 장 둘레 6줄만 보이고 장이 바뀔 때 한 줄씩 밀린다.
"""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import core as C

W, H = 1920, 1080
PX, PY, PW, PH, PR = 64, 64, 660, 952, 18      # 노트 종이 (끝 화면에서 폭이 PW_END 로 넓어진다)
PW_END = 992
R0, G0 = 290, 56                              # 첫 괘선 자리(종이 안 y) · 기본 괘선 간격
TX, TW = 108, 516                             # 노트 글 왼쪽 x · 폭
WX, WY, WW, WH, WR = 772, 64, 1084, 672, 22   # 영상 창
CUR_Y, PREV_Y, CAP_LH, CAP_MAX = 826, 758, 66, WW - 60   # 자막: 지금 줄 · 앞 줄 위쪽 y (아래 13% 위)
SLOT1, SLOT2 = (1116, 92, 704, 396), (1116, 524, 704, 396)
SUB = (880, 788, 136)                         # 구독 원 (노트 오른쪽 아래)
SHOTS = {"wide": (1.56, 1.62), "close": (1.70, 1.78)}   # 원본 1080 기준 확대 (한 컷 안에서 천천히)
FACE_Y = 0.31                                 # 초점(얼굴)을 창 높이의 31% 에 — 시안의 focus[240,590]·0.38 과 같은 자리
INTRO_END = 3.95                              # 시작 화면 움직임이 다 끝나는 때
OUT_DONE = 3.85                               # 끝 화면이 다 적히는 때 (끝 화면 시작부터)
CH_CAP = 6                                    # 차례에 한 번에 보이는 장
FAR = 1e9
END_ZONE = (SUB[1] - PY - 8, SUB[1] - PY + SUB[2] + 8)   # 끝 화면 구독 원·채널 이름이 있는 줄 (종이 안 y)
HANDLE_Y = (SUB[1] - PY + SUB[2] / 2 - 28 + 16, SUB[1] - PY + SUB[2] / 2 - 28 + 46)   # 채널 이름 글자 높이
BOTTOM = 12                                   # 마지막 괘선 줄 아래 여백 (종이 끝에 붙지 않게)

PALETTES = [
    dict(name="종이 노트", bg1="#EEE8DC", bg2="#DFD7C6", paper="#FCFAF4", pline="rgba(60,50,30,.08)",
         pshadow="rgba(70,55,25,.22)", ink="#22262E", ink2="#65635D", rule="rgba(43,92,148,.17)",
         margin="rgba(43,92,148,.30)", acc="#2B5C94", accInk="#FCFAF4", mark="rgba(43,92,148,.15)",
         kmark="rgba(43,92,148,.19)", glow="rgba(43,92,148,.055)", cap="#1F232A", capdim="#5F5C55",
         caphl="#24558F", capmark="rgba(43,92,148,.18)", wline="rgba(30,30,30,.10)", wshadow="rgba(60,45,20,.30)",
         frame="rgba(34,38,46,.30)", frameFill="rgba(34,38,46,.035)", subFrame="rgba(34,38,46,.30)",
         subFill="rgba(34,38,46,.03)", vf=1.0),
    dict(name="청록", bg1="#124749", bg2="#0A2C2E", paper="#F1F6F2", pline="rgba(255,255,255,0)",
         pshadow="rgba(0,18,18,.45)", ink="#15302E", ink2="#4D6965", rule="rgba(14,122,116,.18)",
         margin="rgba(14,122,116,.34)", acc="#0E7671", accInk="#F1F6F2", mark="rgba(14,118,113,.15)",
         kmark="rgba(14,118,113,.21)", glow="rgba(14,118,113,.06)", cap="#F3FAF7", capdim="#87A8A3",
         caphl="#8FE6D0", capmark="rgba(143,230,208,.22)", wline="rgba(255,255,255,.10)", wshadow="rgba(0,15,15,.55)",
         frame="rgba(241,246,242,.38)", frameFill="rgba(241,246,242,.05)", subFrame="rgba(14,118,113,.42)",
         subFill="rgba(14,118,113,.05)", vf=1.0),
    dict(name="밤", bg1="#141C32", bg2="#090E1B", paper="#1A2440", pline="rgba(241,232,214,.10)",
         pshadow="rgba(0,0,0,.50)", ink="#F2E9D8", ink2="#A9A392", rule="rgba(241,232,214,.09)",
         margin="rgba(230,196,135,.30)", acc="#E6C487", accInk="#1A2440", mark="rgba(230,196,135,.16)",
         kmark="rgba(230,196,135,.22)", glow="rgba(230,196,135,.06)", cap="#F4ECDF", capdim="#8F8C85",
         caphl="#EDC97F", capmark="rgba(237,201,127,.20)", wline="rgba(241,232,214,.10)", wshadow="rgba(0,0,0,.6)",
         frame="rgba(242,233,216,.32)", frameFill="rgba(242,233,216,.04)", subFrame="rgba(242,233,216,.32)",
         subFill="rgba(242,233,216,.04)", vf=0.95),
]

E_OUT, E_IO, P_ = C.ease_out, C.ease_in_out, C.prog


# ---------- 작은 도구 (core 로 옮기면 좋을 것) ----------
def _tw(text, f, tr=0.0):
    """CSS 폭 — 자간이 글자마다 뒤에 붙는다(마지막 글자 뒤 포함)."""
    if not text:
        return 0.0
    return C.text_w(text, f, tr) + (tr * f.size if tr else 0.0)


def _rows(G):
    """괘선 간격 G 일 때 종이에 들어가는 줄 수."""
    return int((PH - R0 - BOTTOM) // G)


def _fmt(t):
    t = max(0, int(t))
    return f"{t // 60}:{t % 60:02d}"


def _last_end(c):
    return c["words"][-1][2] if c.get("words") else c["end"]


def _rgb(color):
    return C.col(color)[:3]


def _amul(mask: Image.Image, k: float) -> Image.Image:
    if k >= 0.997:
        return mask
    return mask.point(lambda v: int(v * k + 0.5))


def _paste_color(base: Image.Image, color, x, y, mask: Image.Image, k: float = 1.0):
    """색 한 가지를 가림판(L)대로 칠한다 — 판 밖은 잘라 낸다. color 의 알파 × k 만큼."""
    c = C.col(color)
    a = c[3] / 255 * k
    if a <= 0.003:
        return
    x, y = int(round(x)), int(round(y))
    sx, sy = max(0, -x), max(0, -y)
    w, h = min(mask.width - sx, base.width - x - sx), min(mask.height - sy, base.height - y - sy)
    if w <= 0 or h <= 0:
        return
    m = mask if (sx, sy, w, h) == (0, 0, mask.width, mask.height) else mask.crop((sx, sy, sx + w, sy + h))
    base.paste(c[:3], (x + sx, y + sy, x + sx + w, y + sy + h), _amul(m, a))


def _comp(cv: Image.Image, img, x, y, op=1.0):
    """RGBA 조각을 RGB(또는 RGBA) 판에 투명도와 함께 붙인다."""
    if img is None or op <= 0.003:
        return
    C.paste_img(cv, img, x, y, op)


# 둥근 사각형 가림판 — 모서리 본만 늘 같은 것을 쓰고 가운데는 채운다(크기가 매 장 바뀌어도 빠르게)
_RR: dict = {}


def _rr_corner(r: float):
    key = round(r * 4) / 4
    if key not in _RR:
        c = int(math.ceil(key)) + 1
        n = 2 * c + 1
        S = 6
        big = Image.new("L", (n * S, n * S), 0)
        ImageDraw.Draw(big).rounded_rectangle([0, 0, n * S - 1, n * S - 1], radius=key * S, fill=255)
        _RR[key] = (big.resize((n, n), Image.BOX), c)
    return _RR[key]


def rr_mask(w, h, r) -> Image.Image:
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    r = max(0.0, min(r, w / 2, h / 2))
    if r < 0.5:
        return Image.new("L", (w, h), 255)
    t, c = _rr_corner(r)
    n = 2 * c + 1
    if w < n or h < n:
        S = 4
        big = Image.new("L", (w * S, h * S), 0)
        ImageDraw.Draw(big).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=r * S, fill=255)
        return big.resize((w, h), Image.BOX)
    out = Image.new("L", (w, h), 255)
    out.paste(t.crop((0, 0, c, c)), (0, 0))
    out.paste(t.crop((n - c, 0, n, c)), (w - c, 0))
    out.paste(t.crop((0, n - c, c, n)), (0, h - c))
    out.paste(t.crop((n - c, n - c, n, n)), (w - c, h - c))
    return out


def ring_mask(w, h, r, t=1) -> Image.Image:
    """상자 바깥 t 픽셀 테(CSS box-shadow 0 0 0 1px) — 크기 (w+2t)×(h+2t)."""
    outer = rr_mask(w + 2 * t, h + 2 * t, r + t)
    inner = Image.new("L", outer.size, 0)
    inner.paste(rr_mask(w, h, r), (t, t))
    return ImageChops.subtract(outer, inner)


def shadow_mask(w, h, r, spread, blur, k=4):
    """CSS box-shadow(0 0 blur spread) 의 가림판 — 4분의 1 크기로 흐려 키운다. 돌려줌 (가림판, pad): 상자 왼쪽 위가 (pad, pad)."""
    sig = blur / 2
    pad = int(math.ceil(sig * 3)) + max(0, int(spread))
    W2, H2 = int(math.ceil(w)) + 2 * pad, int(math.ceil(h)) + 2 * pad
    sw, sh = max(1, math.ceil(W2 / k)), max(1, math.ceil(H2 / k))
    m = Image.new("L", (sw, sh), 0)
    x0, y0 = (pad - spread) / k, (pad - spread) / k
    x1, y1 = (pad + w + spread) / k, (pad + h + spread) / k
    if x1 - x0 > 0.5 and y1 - y0 > 0.5:
        ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1, y1], radius=max(0.0, min(r + spread, (x1 - x0) * k / 2,
                                                                                   (y1 - y0) * k / 2)) / k, fill=255)
    m = m.filter(ImageFilter.GaussianBlur(sig / k)).resize((sw * k, sh * k), Image.BILINEAR)
    return m.crop((0, 0, W2, H2)), pad


def band_sprite(w, h, r, color, S=4) -> Image.Image:
    """형광펜 띠·밑줄 한 조각(매끈한 둥근 모서리) — 자라는 동안은 왼쪽부터 잘라 쓴다."""
    w, h = max(2, int(math.ceil(w))), max(2, int(math.ceil(h)))
    big = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=min(r, h / 2) * S, fill=255)
    c = C.col(color)
    img = Image.new("RGBA", (w, h), c[:3] + (0,))
    img.putalpha(_amul(big.resize((w, h), Image.LANCZOS), c[3] / 255))
    return img


def _grow(cv, sp, x, y, k, op=1.0):
    """band_sprite 를 왼쪽부터 폭의 k 만큼 보이게 붙인다(형광 띠·밑줄이 칠해지는 모습)."""
    if sp is None or k <= 0.002 or op <= 0.003:
        return
    w = int(round(min(sp.width, sp.width * k)))
    if w < 1:
        return
    _comp(cv, sp if w >= sp.width else sp.crop((0, 0, w, sp.height)), x, y, op)


def _wrap(toks, widths, space, max_w):
    """줄 나눔 — core.split_lines(세 줄까지 고르게) 를 먼저, 그래도 안 되면 줄 수를 늘려 고르게(줄 끝은 core.break_cost)."""
    n = len(toks)
    if n == 0:
        return []
    got = C.split_lines(toks, widths, space, max_w, 3)
    if got:
        return got

    def lw(a, b):
        return sum(widths[a:b]) + space * max(0, b - a - 1)

    best = [0.0] + [None] * n
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            w = lw(i, j)
            if w > max_w and j - i > 1:
                break
            if best[i] is None:
                continue
            cost = best[i] + 2000 + (max_w - min(w, max_w)) ** 2 / 200 + (C.break_cost(toks[j - 1], toks[j]) if j < n else 0)
            if best[j] is None or cost < best[j]:
                best[j], back[j] = cost, i
    out, j = [], n
    while j > 0:
        out.append((back[j], j))
        j = back[j]
    return out[::-1]


def _block(toks, key, size, max_w, max_lines=None, min_size=None):
    """왼쪽 맞춤 글 덩어리 배치 — 줄이 max_lines 를 넘으면 글자를 줄인다. 돌려줌 dict(f, lines, xs, li, widths, n)."""
    size = float(size)
    min_size = min_size or size * 0.72
    while True:
        f = C.font(key, size)
        widths = [f.getlength(t) for t in toks]
        space = f.getlength(" ")
        lines = _wrap(toks, widths, space, max_w)
        if max_lines is None or len(lines) <= max_lines or size <= min_size:
            break
        size -= 1
    xs, li = [0.0] * len(toks), [0] * len(toks)
    for n, (a, b) in enumerate(lines):
        x = 0.0
        for i in range(a, b):
            xs[i], li[i] = x, n
            x += widths[i] + space
    return dict(f=f, lines=lines, xs=xs, li=li, widths=widths, space=space, n=max(1, len(lines)), size=size)


def _fit_font(text, key, size, max_w, tr=0.0, min_size=12):
    size = int(round(size))
    while size > min_size and _tw(text, C.font(key, size), tr) > max_w:
        size -= 1
    return C.font(key, size)


class _Lay:
    """종이(또는 무대) 좌표로 그려 두고 그린 곳만 잘라 쓰는 투명 판."""

    def __init__(self, w=PW_END + 40, h=PH + 40):
        self.img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def text(self, x, base, text, f, fill, tr=0.0):
        if not text:
            return x
        fill = C.col(fill)
        if not tr:
            self.d.text((x, base), text, font=f, fill=fill, anchor="ls")
            return x + f.getlength(text)
        for ch in text:
            self.d.text((x, base), ch, font=f, fill=fill, anchor="ls")
            x += f.getlength(ch) + tr * f.size
        return x

    def cut(self):
        bb = self.img.getbbox()
        if not bb:
            return None
        return (self.img.crop(bb), bb[0], bb[1])


def _put(cv, item, k=1.0, dy=0.0, dx=0.0):
    """_Lay.cut() 조각을 제자리에 — k = 투명도, dy = (1-k)*dy 만큼 아래에서."""
    if item is None or k <= 0.003:
        return
    img, x, y = item
    _comp(cv, img, x + dx, y + (1 - k) * dy, k)


def _sweep(cv, item, k, x_left, width):
    """왼→오른 쓸기 — 요소 폭(width) 기준 -3% ~ k 까지 보인다(CSS clip-path inset)."""
    if item is None or k <= 0.002:
        return
    img, x, y = item
    if k >= 0.999:
        _comp(cv, img, x, y)
        return
    right = x_left + width * k
    w = int(round(right - x))
    if w >= 1:
        _comp(cv, img.crop((0, 0, min(img.width, w), img.height)), x, y)


# ---------- 그림 조각 ----------
def _pen_img(P, size=40, S=4):
    """펜 (시안 SVG viewBox 48) — 몸통 ink · 촉 acc."""
    k = size * S / 48
    big = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)

    def q(p0, p1, p2, n=10):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(1, n + 1))]

    body = [(8, 30), (34, 4)] + q((34, 4), (39, -1), (44, 4)) + q((44, 4), (49, 9), (44, 14)) + [(18, 40)]
    d.polygon([(x * k, y * k) for x, y in body], fill=C.col(P["ink"]))
    d.polygon([(x * k, y * k) for x, y in [(2, 46), (7, 31), (17, 41)]], fill=C.col(P["acc"]))
    d.line([(2.5 * k, 45.5 * k), (10 * k, 38 * k)], fill=C.col(P["paper"]), width=max(1, int(1.6 * k)))
    return big.resize((size, size), Image.LANCZOS)


def _num_img(P, no, state, d=30, S=4):
    """차례 번호 동그라미 — no: 테(ink2) · nf: 채움(acc) · nd: 테(acc)+체크 · sum: 테(acc)+번호(acc)."""
    n = int(math.ceil(d)) + 2
    big = Image.new("RGBA", (n * S, n * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(big)
    o = S * (n - d) / 2
    box = [o, o, o + d * S - 1, o + d * S - 1]
    ring = P["ink2"] if state == "no" else P["acc"]
    if state == "nf":
        dr.ellipse(box, fill=C.col(P["acc"]))
    else:
        dr.ellipse(box, outline=C.col(ring), width=int(round(1.5 * S)))
    if state == "nd":
        k = d * S / 30
        pts = [(o + 8.5 * k, o + 15.5 * k), (o + 13 * k, o + 20 * k), (o + 21.5 * k, o + 10.5 * k)]
        wd = int(round(3 * k))
        dr.line(pts, fill=C.col(P["acc"]), width=wd, joint="curve")
        for px, py in (pts[0], pts[-1]):
            dr.ellipse([px - wd / 2, py - wd / 2, px + wd / 2, py + wd / 2], fill=C.col(P["acc"]))
    img = big.resize((n, n), Image.LANCZOS)
    if state != "nd":
        f = C.font("sans_b", 16 * d / 30)
        dd = ImageDraw.Draw(img)
        t = str(no)
        tw = f.getlength(t)
        color = P["accInk"] if state == "nf" else (P["ink2"] if state == "no" else P["acc"])
        dd.text((n / 2 - tw / 2, C.line_baseline(n / 2 - f.size / 2, f.size, f)), t, font=f, fill=C.col(color), anchor="ls")
    return img


def _dashed(w, h, r, color, fill, width=2, dash=6, gap=5, circle=False, S=3):
    """CSS border: 2px dashed — 점선 둥근 틀(또는 원) + 옅은 채움."""
    W2, H2 = int(w) + 4, int(h) + 4
    big = Image.new("RGBA", (W2 * S, H2 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    o = 2 * S
    if circle:
        d.ellipse([o, o, o + w * S - 1, o + h * S - 1], fill=C.col(fill))
    else:
        d.rounded_rectangle([o, o, o + w * S - 1, o + h * S - 1], radius=r * S, fill=C.col(fill))
    # 테두리 가운데 선을 따라 점선
    cx0, cy0 = o + width * S / 2, o + width * S / 2
    iw, ih = (w - width) * S, (h - width) * S
    pts = []
    if circle:
        R = iw / 2
        n = max(64, int(2 * math.pi * R / S))
        pts = [(cx0 + R + R * math.cos(2 * math.pi * i / n - math.pi / 2),
                cy0 + R + R * math.sin(2 * math.pi * i / n - math.pi / 2)) for i in range(n + 1)]
    else:
        rr = max(0.0, (r - width / 2) * S)
        segs = [((cx0 + rr, cy0), (cx0 + iw - rr, cy0), None), (None, None, (cx0 + iw - rr, cy0 + rr, -90, 0)),
                ((cx0 + iw, cy0 + rr), (cx0 + iw, cy0 + ih - rr), None), (None, None, (cx0 + iw - rr, cy0 + ih - rr, 0, 90)),
                ((cx0 + iw - rr, cy0 + ih), (cx0 + rr, cy0 + ih), None), (None, None, (cx0 + rr, cy0 + ih - rr, 90, 180)),
                ((cx0, cy0 + ih - rr), (cx0, cy0 + rr), None), (None, None, (cx0 + rr, cy0 + rr, 180, 270))]
        for a, b, arc in segs:
            if arc is None:
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                m = max(1, int(L / S))
                pts += [(a[0] + (b[0] - a[0]) * i / m, a[1] + (b[1] - a[1]) * i / m) for i in range(m)]
            else:
                ax, ay, t0, t1 = arc
                m = max(4, int(rr * math.pi / 2 / S))
                pts += [(ax + rr * math.cos(math.radians(t0 + (t1 - t0) * i / m)),
                         ay + rr * math.sin(math.radians(t0 + (t1 - t0) * i / m))) for i in range(m)]
        pts.append(pts[0])
    # 길이를 따라 dash·gap 번갈아
    col = C.col(color)
    on, left = True, dash * S
    cur = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        t = 0.0
        while seg - t > 1e-6:
            step = min(left, seg - t)
            t += step
            left -= step
            p = (x0 + (x1 - x0) * t / seg, y0 + (y1 - y0) * t / seg)
            if on:
                cur.append(p)
            if left <= 1e-6:
                if on and len(cur) > 1:
                    d.line(cur, fill=col, width=int(width * S))
                on = not on
                left = (dash if on else gap) * S
                cur = [p]
    if on and len(cur) > 1:
        d.line(cur, fill=col, width=int(width * S))
    return big.resize((W2, H2), Image.LANCZOS)


def _lin_grad(size, c1, c2, deg):
    """CSS linear-gradient(deg, c1, c2) 배경."""
    import numpy as np
    w, h = size
    a = math.radians(deg)
    dx, dy = math.sin(a), -math.cos(a)
    L = abs(w * dx) + abs(h * dy)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip(((xs + 0.5 - w / 2) * dx + (ys + 0.5 - h / 2) * dy) / L + 0.5, 0, 1)[..., None]
    a1, a2 = np.array(_rgb(c1), np.float32), np.array(_rgb(c2), np.float32)
    return Image.fromarray((a1 + (a2 - a1) * t + 0.5).astype(np.uint8), "RGB")


# ---------- 자막 한 줄 ----------
class _Cap:
    """자막 한 줄(cue) — 흐린 글자 위에 말한 만큼 진한 글자. 강조 낱말은 강조색 · 뒤에 형광 띠 · 말하는 순간 살짝 커짐(1.07배)."""
    PAD = 18

    def __init__(self, words, P):
        self.words = words
        toks = [w[0] for w in words]
        tr = -0.005

        def measure(px):
            f = C.font("sans_b", px)
            widths = [_tw(t, f, tr) for t in toks]
            space = f.getlength(" ") + tr * f.size
            return f, widths, space, sum(widths) + space * max(0, len(toks) - 1)

        f, widths, space, total = measure(50)
        # 시안은 줄 상자 폭(1084)과 내용 폭 가운데 큰 쪽을 1024 에 맞춰 줄인다 → 보통 47px, 긴 줄은 40px 까지
        f, widths, space, total = measure(max(40, int(50 * CAP_MAX / max(WW, total))))
        lines = [(0, len(toks))]
        if total > CAP_MAX:  # 40px 로도 넘치면 두 줄(core 줄 나눔)
            lines = _wrap(toks, widths, space, CAP_MAX)
        self.n = len(lines)
        pad = self.PAD
        self.w, self.h = WW + 2 * pad, CAP_LH * self.n + 2 * pad
        self.dim = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        self.full = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        dd, df = ImageDraw.Draw(self.dim), ImageDraw.Draw(self.full)
        self.plain, self.hl = [], []
        bp = 14
        for li, (a, b) in enumerate(lines):
            top = pad + li * CAP_LH
            base = C.line_baseline(top, CAP_LH, f)
            lw = sum(widths[a:b]) + space * (b - a - 1)
            x = pad + (WW - lw) / 2
            for i in range(a, b):
                ww = widths[i]
                if words[i][3]:
                    cw, ch = int(math.ceil(ww)) + 2 * bp + 8, CAP_LH + 2 * bp
                    wd = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
                    wf = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
                    KC = C.KaraokeCaption
                    KC._text(ImageDraw.Draw(wd), bp, bp + base - top, toks[i], f, C.col(P["capdim"]), tr)
                    KC._text(ImageDraw.Draw(wf), bp, bp + base - top, toks[i], f, C.col(P["caphl"]), tr)
                    band = band_sprite(ww + 8, 17, 4, P["capmark"])
                    self.hl.append(dict(i=i, x=x, top=top, ww=ww, wd=wd, wf=wf, band=band, bp=bp))
                else:
                    C.KaraokeCaption._text(dd, x, base, toks[i], f, C.col(P["capdim"]), tr)
                    C.KaraokeCaption._text(df, x, base, toks[i], f, C.col(P["cap"]), tr)
                    self.plain.append((i, x, ww, top))
                x += ww + space
        ends = [w[2] for w in words] + [max(w[2] + 0.32, w[1] + 0.5) for w in words if w[3]]
        self.t_done = (max(ends) if ends else 0) + 0.02
        self._done = None
        self._scaled = {}

    def _hl_canvas(self, h, T, full):
        w = self.words[h["i"]]
        bp = h["bp"]
        cv = Image.new("RGBA", h["wd"].size, (0, 0, 0, 0))
        mk = 1.0 if full else E_OUT(P_(T, w[2] - 0.05, w[2] + 0.32))
        _grow(cv, h["band"], bp - 4, bp + CAP_LH - 7 - 17, mk)
        cv.alpha_composite(h["wd"])
        p = 1.0 if full else P_(T, w[1], w[2])
        if p >= 0.999:
            cv.alpha_composite(h["wf"])
        elif p > 0:
            r = int(math.ceil(bp + h["ww"] * p))
            if r > 0:
                cv.alpha_composite(h["wf"].crop((0, 0, r, cv.height)), (0, 0))
        sc = 1.0 if full else 1 + 0.07 * math.sin(math.pi * P_(T, w[1], w[1] + 0.5))
        return cv, sc

    def image(self, T):
        if T >= self.t_done:
            return self.done()
        out = self.dim.copy()
        for i, x0, ww, top in self.plain:
            w = self.words[i]
            p = P_(T, w[1], w[2])
            if p <= 0:
                continue
            l = max(0, int(x0 - 0.02 * ww) - 1)
            r = int(math.ceil(x0 + ww * p)) if p < 1 else int(math.ceil(x0 + ww + 3))
            if r > l:
                t0 = int(top) - 8
                out.alpha_composite(self.full.crop((l, t0, r, int(top + CAP_LH) + 8)), (l, t0))
        for h in self.hl:
            cv, sc = self._hl_canvas(h, T, False)
            ox, oy = h["x"] - h["bp"], h["top"] - h["bp"]
            if sc > 1.001:
                cw, ch = cv.size
                nw, nh = int(round(cw * sc)), int(round(ch * sc))
                cv = cv.resize((nw, nh), Image.BILINEAR)
                # 기준점: 낱말 가운데 · 줄 상자 80% 높이
                px, py = h["bp"] + h["ww"] / 2, h["bp"] + CAP_LH * 0.8
                ox, oy = ox + px - px * nw / cw, oy + py - py * nh / ch
            _comp(out, cv, ox, oy)
        return out

    def done(self):
        if self._done is None:
            out = self.dim.copy()
            out.alpha_composite(self.full)
            for h in self.hl:
                cv, _ = self._hl_canvas(h, 0, True)
                _comp(out, cv, h["x"] - h["bp"], h["top"] - h["bp"])
            self._done = out
        return self._done

    def scaled(self, sc):
        """다 찬 줄을 sc 배로 (앞 줄) — 기준점은 줄 상자 가운데."""
        key = round(sc, 3)
        if key >= 0.999:
            return self.done()
        if key not in self._scaled:
            if len(self._scaled) > 4:
                self._scaled = {k: v for k, v in self._scaled.items() if abs(k - 0.8) < 1e-3}
            d = self.done()
            self._scaled[key] = d.resize((max(1, int(round(d.width * key))), max(1, int(round(d.height * key)))),
                                         Image.BILINEAR)
        return self._scaled[key]


# ---------- 형식 ----------
class Design:
    key, kind, size = "노트", "long", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        self.dur = ctx.dur
        self.m = ctx.meta or {}
        self.chs = ctx.chapters
        self.keys = [i for i in sorted(set(ctx.key_lines)) if ctx.cues[i].get("words")]
        self.verse = (self.m.get("verse") or "").strip()
        self._caps: dict = {}
        self._bk = (None, None)
        self._outro_img = None
        self._plain_cache: dict = {}
        self._plan()
        self._prep_common()
        self._prep_talk()
        self._prep_end()
        self._prep_window()
        self._plan_shots()

    # ================= 계획 (칸 넘침 규칙) =================
    def _plan(self):
        chosen = None
        for G in (56, 52, 48, 44):
            talk, end = self._talk_layout(G), self._end_layout(G)
            chosen = (G, talk, end)
            if talk["fits"] and end["fits"]:
                break
        self.G, self.TL, self.EL = chosen
        self.s = self.G / G0
        self.n_rows = _rows(self.G)

    def band(self, n):
        return R0 + self.G * n

    def _talk_layout(self, G):
        s = G / G0
        n_rows = _rows(G)
        nCh = len(self.chs)
        ch_vis = min(nCh, CH_CAP)
        ch_rows = 1 + ch_vis if nCh else 0
        kl, row = [], 0
        for ci in self.keys:
            k = _block([w[0] for w in self.ctx.cues[ci]["words"]], "batang_b", 34 * s, TW)
            k.update(ci=ci, row=row)
            kl.append(k)
            row += k["n"]
        krows = row
        key_first = ch_rows + 1 if self.keys else ch_rows
        cap = max(1, n_rows - key_first)
        fold = bool(self.keys) and krows > cap
        lay = dict(G=G, s=s, n_rows=n_rows, ch_rows=ch_rows, ch_vis=ch_vis, ch_scroll=nCh > CH_CAP, kl=kl,
                   krows=krows, key_first=key_first, cap=cap, fold=fold, fits=not fold, verse=None)
        if self.verse:
            vl = _block(self.verse.split(), "batang_r", 30 * s, TW, max_lines=3)
            vrows = 1 + vl["n"]
            b_all = key_first + krows
            vb, mode, t_fold = None, "static", None
            if not self.keys:
                vb = ch_rows + (1 if ch_rows else 0)
                if vb + vrows > n_rows:
                    vb = ch_rows
                if vb + vrows > n_rows:
                    vb = None
            else:
                cand = max(b_all + 1, key_first + 4)
                if cand + vrows <= n_rows:
                    vb = cand
                elif b_all + vrows <= n_rows:
                    vb = b_all
                elif not fold and n_rows - vrows >= key_first + 1:
                    vb, mode = n_rows - vrows, "fold"
                    for k in kl:  # 이 문장이 본문 말씀 줄까지 내려오면 그 직전에 접는다
                        if key_first + k["row"] + k["n"] > vb:
                            t_fold = self.ctx.cues[k["ci"]]["start"]
                            break
            if vb is not None:
                lay["verse"] = dict(vb=vb, lay=vl, mode=mode, t_fold=t_fold)
        return lay

    def _end_layout(self, G):
        s = G / G0
        n_rows = _rows(G)
        nCh = len(self.chs)
        vx, vw = (572, 380) if nCh else (TX, 840)
        vl = _block(self.verse.split(), "batang_r", 30 * s, vw, max_lines=5) if self.verse else None
        vr = vl["n"] if vl else 0
        ch = self.m.get("channel") or ""
        hx = PW_END - 186 - _tw(ch, C.font("sans_sb", 22), 0.03) if ch else None   # 채널 이름 왼쪽 끝

        def zone(r):
            """r 줄이 구독 원·채널 이름과 겹치면 (쓸 수 있는 폭, 채널 이름과 같은 높이인가)."""
            y0, y1 = R0 + G * r, R0 + G * (r + 1)
            if not (y1 > END_ZONE[0] and y0 < END_ZONE[1]):
                return 840, False
            clash = hx is not None and (y0 + 0.25 * G < HANDLE_Y[1] and y1 > HANDLE_Y[0])
            right = (hx - 64) if clash else (SUB[0] - PX - 24)
            return right - TX, clash

        cands = []
        for gap in (1, 0):
            top = max(nCh, vr, 2 if gap else 1) if (nCh or vr) else 0
            ekey = (1 + top + gap) if top else 0
            r = ekey + 1 if self.keys else ekey
            ks, clashes = [], 0
            for ci in self.keys:
                toks = [w[0] for w in self.ctx.cues[ci]["words"]]
                mw, cl = zone(r)
                size = 34 * s
                while True:
                    f = C.font("batang_b", size)
                    total = sum(f.getlength(t) for t in toks) + f.getlength(" ") * (len(toks) - 1)
                    if total <= mw or size <= 27 * s:
                        break
                    size -= 1
                if total <= mw:
                    b = _block(toks, "batang_b", size, mw + 1)
                else:  # 한 줄에 안 들어가면 두 줄로
                    mw = min(mw, zone(r + 1)[0])
                    cl = cl or zone(r + 1)[1]
                    b = _block(toks, "batang_b", 30 * s, mw)
                clashes += cl
                b.update(ci=ci, row=r, ew=mw)
                ks.append(b)
                r += b["n"]
            cands.append(dict(G=G, s=s, n_rows=n_rows, vx=vx, vw=vw, vl=vl, ekey=ekey, ks=ks, fits=r <= n_rows,
                              clashes=clashes, gap=gap, n_ch=min(nCh, max(0, n_rows - 1))))
        # 들어가는 것 → 채널 이름과 같은 높이에 문장이 덜 오는 것 → 빈 줄이 있는 것(시안)
        return min(cands, key=lambda c: (not c["fits"], c["clashes"], -c["gap"]))

    def _plan_shots(self):
        """컷 — 장마다 넓게/가깝게 번갈아(첫 장 넓게), 50초 넘는 장은 30초쯤마다 줄 머리에서 바꾸고, 핵심 문장은 가깝게."""
        ctx, dur = self.ctx, self.dur
        bounds = sorted({0.0} | {ch["start"] for ch in self.chs if 0.05 < ch["start"] < dur - 0.5})
        bounds.append(max(dur, bounds[-1] + 0.1))
        other = {"wide": "close", "close": "wide"}
        shots = []
        for i in range(len(bounds) - 1):
            a, b = bounds[i], bounds[i + 1]
            kind = "wide" if i % 2 == 0 else "close"
            cuts = [a]
            if b - a > 50:
                for c in ctx.cues:
                    if a < c["start"] < b and c["start"] - cuts[-1] >= 30 and b - c["start"] >= 15:
                        cuts.append(c["start"])
            for j, t0 in enumerate(cuts):
                t1 = cuts[j + 1] if j + 1 < len(cuts) else b
                shots.append([t0, t1, kind if j % 2 == 0 else other[kind]])
        for ki in self.keys:
            ks = ctx.cues[ki]["start"]
            for n, sh in enumerate(shots):
                if sh[0] <= ks < sh[1] and sh[2] == "wide":
                    if ks - sh[0] < 4:
                        sh[2] = "close"
                    else:
                        shots.insert(n + 1, [ks, sh[1], "close"])
                        sh[1] = ks
                    break
        merged = []
        for sh in shots:
            if merged and merged[-1][2] == sh[2]:
                merged[-1][1] = sh[1]
            else:
                merged.append(sh)
        self.shots = merged

    def _zoom(self, T):
        T = min(T, self.dur)
        shot = next((sh for sh in self.shots if T < sh[1]), self.shots[-1])
        a, b = SHOTS[shot[2]]
        return a + (b - a) * P_(T, shot[0], shot[1])

    # ================= 미리 그리기 =================
    def _prep_common(self):
        P, m = self.P, self.m
        self.bg = _lin_grad((W, H), P["bg1"], P["bg2"], 158)
        # 종이 그림자 · 테 (평소 크기)
        self.p_sh, self.p_pad = shadow_mask(PW, PH, PR, -12, 60)
        self.p_ring = ring_mask(PW, PH, PR)
        self.p_mask = rr_mask(PW, PH, PR)
        # 영상 창 그림자 · 테
        self.w_sh, self.w_pad = shadow_mask(WW, WH, WR, -14, 60)
        self.w_ring = ring_mask(WW, WH, WR)
        self.w_mask = rr_mask(WW, WH, WR)
        # 리본 · 머리글
        S = 4
        rb = Image.new("RGBA", (24 * S, 84 * S), (0, 0, 0, 0))
        ImageDraw.Draw(rb).polygon([(0, 0), (24 * S, 0), (24 * S, 84 * S), (12 * S, 84 * 0.78 * S), (0, 84 * S)],
                                   fill=C.col(P["acc"]))
        self.ribbon = rb.resize((24, 84), Image.LANCZOS)
        self.hdr_lt = self._latin("Sermon Notes", 28, P["acc"])
        date = m.get("date") or ""
        self.hdr_dt = C.text_sprite(date, C.font("sans_m", 19), P["ink2"], tracking=0.06) if date else None
        self.hdr_dt_base = C.line_baseline(30, 44, C.font("sans_m", 19))
        self.pen = _pen_img(P, int(round(40 * self.s)))
        # 앞으로 그릴 일이 많은 띠·막대
        s = self.s
        self.kb = band_sprite(22 * s, 3, 1.5, P["acc"])
        self.ind = band_sprite(6, 40 * s, 3, P["acc"])
        self.roll = None

    def _latin(self, text, size, color, shear=0.2):
        """시안의 Cormorant Garamond 기울임 → Marcellus 를 살짝 기울여 쓴다."""
        sp = C.text_sprite(text, C.font("latin", size), color, pad=16)
        img = sp.img
        w, h = img.size
        img = img.transform((w + int(h * shear) + 2, h), Image.AFFINE, (1, shear, -shear * sp.oy, 0, 1, 0),
                            resample=Image.BICUBIC)
        return C.Sprite(img, sp.ox, sp.oy, sp.w, sp.asc, sp.desc)

    def _plain(self, w, hdr_k=1.0):
        """빈 노트 종이(RGB) — 괘선·여백선·리본·머리글. 폭 w."""
        w = int(round(w))
        key = (w, round(hdr_k, 3))
        if key in self._plain_cache:
            return self._plain_cache[key].copy()
        P, G = self.P, self.G
        cv = Image.new("RGB", (w, PH), _rgb(P["paper"]))
        d = ImageDraw.Draw(cv, "RGBA")
        rule = C.col(P["rule"])
        y = R0
        while y < PH:
            d.rectangle([0, y, w, y], fill=rule)
            d.rectangle([0, y + 1, w, y + 1], fill=rule[:3] + (rule[3] // 2,))
            y += G
        d.rectangle([84, 0, 85, PH], fill=C.col(P["margin"]))
        _comp(cv, self.ribbon, w - 64, 0)
        if hdr_k > 0.003:
            dy = (1 - hdr_k) * 6
            C.paste(cv, self.hdr_lt, TX, C.line_baseline(28, 44, C.font("latin", 28)) + dy, hdr_k)
            if self.hdr_dt is not None:
                C.paste(cv, self.hdr_dt, w - 86 - 0.06 * 19, self.hdr_dt_base + dy, hdr_k, anchor="r")
        if len(self._plain_cache) < 6 and (hdr_k >= 0.999 and w in (PW, PW_END)):
            self._plain_cache[key] = cv.copy()
        return cv

    # ---------- 말하는 동안의 노트 ----------
    def _prep_talk(self):
        P, m, TL, s, G = self.P, self.m, self.TL, self.s, self.G
        band = self.band
        # 교회
        self.t_church = None
        if m.get("church"):
            L = _Lay()
            f = _fit_font(m["church"], "sans_sb", 21, 500, 0.08)
            L.text(TX, C.line_baseline(84, 30, f), m["church"], f, P["ink2"], 0.08)
            self.t_church = L.cut()
        # 설교 제목 — 한 글자씩
        title = m.get("sermon_title") or m.get("title") or ""
        self.t_chars, self.t_title_w = [], 0.0
        if title:
            tr = -0.01
            size = 54
            while size > 40 and _tw(title, C.font("batang_b", size), tr) > 512:
                size -= 1
            f = C.font("batang_b", size)
            if _tw(title, f, tr) <= 512:
                rows = [(title, 118, 72)]
            else:  # 아주 긴 제목 — 두 줄
                toks = title.split()
                size = 36
                while True:
                    f = C.font("batang_b", size)
                    ws = [_tw(t, f, tr) for t in toks]
                    sp = f.getlength(" ")
                    lines = _wrap(toks, ws, sp, 512)
                    if len(lines) <= 2 or size <= 22:
                        break
                    size -= 1
                lh = 72 / max(2, len(lines))
                rows = [(" ".join(toks[a:b]), 118 + i * lh, lh) for i, (a, b) in enumerate(lines)]
            for text, top, lh in rows:
                x = 106.0
                base = C.line_baseline(top, lh, f)
                for ch in text:
                    if ch != " ":
                        L = _Lay(int(x + f.size * 2) + 40, PH)
                        L.text(x, base, ch, f, P["ink"])
                        self.t_chars.append(L.cut())
                    else:
                        self.t_chars.append(None)
                    x += f.getlength(ch) + tr * f.size
                self.t_title_w = max(self.t_title_w, x - 106)
        self.t_uline = band_sprite(max(4, self.t_title_w - 4), 3, 2, P["acc"]) if title else None
        # 본문 · 설교자
        self.t_bon = self._bonmun()
        # 차례
        nCh = len(self.chs)
        self.t_lab_ch = self._label("차례", TX, band(0) + 6 * s) if nCh else None
        f_ct = C.font("batang_r", 30 * s)
        f_tm = C.font("sans_m", 19 * s)
        self.t_rows = []
        for i, ch in enumerate(self.chs):
            tm = _fmt(ch["start"])
            tmw = _tw(tm, f_tm, 0.04)
            fct = _fit_font(ch["title"], "batang_r", 30 * s, 624 - tmw - 20 - TX, 0, 16)
            y0 = 0  # 줄 위 기준 (그릴 때 더한다)
            base = C.line_baseline(y0 + 4 * s, G, fct)
            row = {}
            for nm, color in (("ct", P["ink2"]), ("on", P["ink"])):
                L = _Lay(PW + 40, int(G) + 60)
                L.text(TX, base + 20, ch["title"], fct, color)
                row[nm] = L.cut()
            L = _Lay(PW + 40, int(G) + 60)
            L.text(624 - tmw, C.line_baseline(4 * s, G, f_tm) + 20, tm, f_tm, P["ink2"], 0.04)
            row["tm"] = L.cut()
            row["ctw"] = fct.getlength(ch["title"])
            row["band"] = band_sprite(row["ctw"] + 10, 16 * s, 3, P["mark"])
            row["no"], row["nf"] = _num_img(P, i + 1, "no", 30 * s), _num_img(P, i + 1, "nf", 30 * s)
            self.t_rows.append(row)
        self.t_nd = _num_img(P, 0, "nd", 30 * s)
        self.ch_starts = [ch["start"] for ch in self.chs]
        # 기억할 문장
        self.t_lab_key = self._label("기억할 문장", TX, band(TL["key_first"] - 1) + 6 * s) if self.keys else None
        self.t_keys = []
        for k in TL["kl"]:
            c = self.ctx.cues[k["ci"]]
            words = c["words"]
            f = k["f"]
            BP = 14
            n = k["n"]
            img = Image.new("RGBA", (TW + 2 * BP + 60, int(G * n + 5 * s) + 2 * BP), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            marks, lines = [], {}
            for j, w in enumerate(words):
                x, li = k["xs"][j], k["li"][j]
                top = 5 * s + G * li
                base = C.line_baseline(top, G, f)
                d.text((BP + x, BP + base), w[0], font=f, fill=C.col(P["acc"] if w[3] else P["ink"]), anchor="ls")
                lines.setdefault(li, []).append(j)
                if w[3]:
                    marks.append((j, x - 3, top + G - 9 * s - 16 * s, band_sprite(k["widths"][j] + 6, 16 * s, 3, P["kmark"])))
            self.t_keys.append(dict(k=k, c=c, img=img, BP=BP, marks=marks, lines=lines, last=_last_end(c)))
        # 본문 말씀
        self.t_verse = None
        V = TL["verse"]
        if V:
            vl = V["lay"]
            lab = self._label("본문 말씀", TX, band(V["vb"]) + 6 * s, small=self.m.get("verse_ref") or "")
            L = _Lay()
            toks = self.verse.split()
            for j, t in enumerate(toks):
                li = vl["li"][j]
                L.text(TX + vl["xs"][j], C.line_baseline(band(V["vb"] + 1) + 5 * s + G * li, G, vl["f"]), t, vl["f"],
                       P["ink"])
            self.t_verse = dict(lab=lab, txt=L.cut(), mode=V["mode"], t_fold=V["t_fold"])
        self.t_static = None

    def _label(self, text, x, top, small="", right=620):
        """칸 이름(acc · 자간 .16em) + 작은 글(ink2) — right 를 넘지 않게."""
        P, s, G = self.P, self.s, self.G
        L = _Lay()
        f = C.font("sans_b", 18 * s)
        base = C.line_baseline(top, G, f)
        x2 = L.text(x, base, text, f, P["acc"], 0.16) + 0.16 * f.size
        if small:
            fs = _fit_font(small, "sans_m", 19 * s, right - x2 - 12 * s, 0.03, 12)
            L.text(x2 + 12 * s, base, small, fs, P["ink2"], 0.03)
        return L.cut()

    def _bonmun(self):
        P, m = self.P, self.m
        parts = [p for p in (m.get("scripture"), m.get("preacher")) if p]
        if not parts:
            return None
        L = _Lay()
        fp = C.font("sans_b", 16)
        pw = int(math.ceil(_tw("본문", fp, 0.08) + 22))
        f = C.font("sans_m", 23)
        dot = "·"
        avail = 616 - TX - pw - 12   # 리본 아래 여백(616) 안에서
        tot = sum(f.getlength(p) for p in parts) + (f.getlength(dot) + 24) * (len(parts) - 1)
        if tot > avail:
            f = C.font("sans_m", max(14, int(23 * avail / tot)))
        # 알약 (안쪽 테 1.5px acc)
        S = 4
        big = Image.new("RGBA", (pw * S, 30 * S), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * S - 1, 30 * S - 1], radius=15 * S, outline=C.col(P["acc"]),
                                              width=int(1.5 * S))
        L.img.alpha_composite(big.resize((pw, 30), Image.LANCZOS), (TX, 225))
        L.text(TX + 11, C.line_baseline(232, 16, fp), "본문", fp, P["acc"], 0.08)
        x = TX + pw + 12
        base = C.line_baseline(220, 40, f)
        for i, p in enumerate(parts):
            if i:
                x = L.text(x, base, dot, f, P["ink2"]) + 12
            x = L.text(x, base, p, f, P["ink"]) + 12
        return L.cut()

    # ---------- 그리기: 말하는 동안의 노트 ----------
    def _ch_vals(self, T, i):
        st = self.ch_starts[i]
        nx = self.ch_starts[i + 1] if i + 1 < len(self.ch_starts) else FAR
        d = P_(T, nx, nx + 0.4)
        a = (1.0 if i == 0 else P_(T, st, st + 0.4)) * (1 - d)
        bs = 2.55 if i == 0 else st + 0.3
        return a, d, E_OUT(P_(T, bs, bs + 0.6))

    def _ch_off(self, T):
        """차례가 CH_CAP 을 넘을 때 — 지금 장이 아래에서 둘째 줄에 오도록 밀린 줄 수."""
        if not self.TL["ch_scroll"]:
            return 0.0
        nCh = len(self.chs)

        def want(i):
            return C.clamp(i - (CH_CAP - 2), 0, nCh - CH_CAP)

        off = want(0)
        for i in range(1, nCh):
            off += (want(i) - want(i - 1)) * E_IO(P_(T, self.ch_starts[i], self.ch_starts[i] + 0.6))
        return off

    def _key_off(self, T):
        """기억할 문장이 칸을 넘을 때 — 오래된 문장부터 통째로 위로 접혀 밀린 줄 수."""
        TL = self.TL
        if not TL["fold"]:
            return 0.0
        kl, cap = TL["kl"], TL["cap"]
        off, prev = 0.0, 0.0
        for j, k in enumerate(kl):
            end = k["row"] + k["n"]
            req = 0
            if end > cap:  # 이 문장이 들어가도록 앞 문장들을 통째로 접는다
                req = next((kl[i]["row"] for i in range(j + 1) if end - kl[i]["row"] <= cap), k["row"])
            if req > prev:
                st = self.ctx.cues[k["ci"]]["start"]
                off += (req - prev) * E_IO(P_(T, st - 0.7, st - 0.1))
                prev = req
        return off

    def _verse_op(self, T):
        V = self.t_verse
        if not V or V["mode"] != "fold" or V["t_fold"] is None:
            return 1.0
        return 1 - E_IO(P_(T, V["t_fold"] - 0.8, V["t_fold"] - 0.25))

    def _talk_state(self, T):
        """말하는 동안 노트의 모습을 정하는 값 — 같으면 지난 그림을 그대로 쓴다."""
        st = [tuple(round(v, 3) for v in self._ch_vals(T, i)) for i in range(len(self.chs))]
        st.append(round(self._ch_off(T), 3))
        st.append(round(self._key_off(T), 3))
        st.append(round(self._verse_op(T), 3))
        for K in self.t_keys:
            c = K["c"]
            if T < c["start"] - 0.2:
                st.append("p")
            elif T > K["last"] + 1.25:
                st.append("d")
            else:
                st.append(round(T, 3))
        return tuple(st)

    def _draw_talk(self, cv, T, part="all"):
        """노트 글을 cv(RGB 종이, 종이 좌표)에 — part: all(시작 화면) · static(고정된 것만) · dyn(움직이는 것만)."""
        P, TL, s, G = self.P, self.TL, self.s, self.G
        band = self.band
        st_ = part in ("all", "static")
        dy_ = part in ("all", "dyn")
        if st_:
            _put(cv, self.t_church, P_(T, 0.5, 0.95), 6)
            for i, it in enumerate(self.t_chars):
                if it is not None:
                    _put(cv, it, E_OUT(P_(T, 0.65 + i * 0.075, 0.85 + i * 0.075)), 10)
            if self.t_uline is not None:
                _grow(cv, self.t_uline, TX, 198, E_IO(P_(T, 1.35, 1.9)))
            _put(cv, self.t_bon, E_OUT(P_(T, 1.6, 2.15)), 10)
            _put(cv, self.t_lab_ch, P_(T, 1.95, 2.35), 8)
            _put(cv, self.t_lab_key, P_(T, 2.6, 3.0), 8)
        # ---- 차례 (늘 움직이는 쪽에서 그린다 — 형광 띠가 제목 글자 뒤에 깔리게) ----
        if self.chs and dy_:
            scroll = TL["ch_scroll"]
            off = self._ch_off(T)
            if scroll:  # 6장이 넘으면 차례 칸 안에서만 보이게 잘라 그린다
                top, bot = band(1), band(1 + TL["ch_vis"])
                tgt, oy = cv.crop((0, top, cv.width, bot)), top
            else:
                tgt, oy = cv, 0
            for i, R in enumerate(self.t_rows):
                rpos = 1 + i - off
                if rpos < 0 or rpos > TL["ch_vis"] + 1:
                    continue
                k_show = E_OUT(P_(T, 2.1 + min(i, CH_CAP) * 0.16, 2.55 + min(i, CH_CAP) * 0.16))
                if k_show <= 0.003:
                    continue
                y = band(0) + G * rpos - oy + (1 - k_show) * 8
                a, d, bw = self._ch_vals(T, i)
                _grow(tgt, R["band"], 102, y + 33 * s, bw, (1 - d) * k_show)
                _comp(tgt, R["ct"][0], R["ct"][1], y + R["ct"][2] - 20, k_show)
                _comp(tgt, R["on"][0], R["on"][1], y + R["on"][2] - 20, a * k_show)
                _comp(tgt, R["tm"][0], R["tm"][1], y + R["tm"][2] - 20, k_show)
                cx, cy = 50, y + 28 * s
                for img, op in ((R["no"], max(0.0, 1 - a - d)), (R["nf"], a), (self.t_nd, d)):
                    _comp(tgt, img, cx - img.width / 2, cy - img.height / 2, op * k_show)
            iy = band(1) + 8 * s + G * (sum(E_IO(P_(T, t0, t0 + 0.6)) for t0 in self.ch_starts[1:]) - off) - oy
            _comp(tgt, self.ind, 82, iy, P_(T, 2.3, 2.7))
            if tgt is not cv:
                cv.paste(tgt, (0, oy))
        # ---- 기억할 문장 ----
        if dy_ and self.t_keys:
            self._draw_keys(cv, T)
        # ---- 본문 말씀 ----
        V = self.t_verse
        if V is not None:
            vop = self._verse_op(T)
            dyn = V["mode"] == "fold"
            if (st_ and not dyn) or (dy_ and dyn):
                _put(cv, V["lab"], P_(T, 2.85, 3.25) * vop, 8 + (1 - vop) * 10)
                if vop < 0.997:
                    _put(cv, V["txt"], vop, 10)
                else:
                    _sweep(cv, V["txt"], E_IO(P_(T, 3.0, 3.9)), TX - 0.03 * TW, TW * 1.03)

    def _draw_keys(self, cv, T):
        P, TL, s, G = self.P, self.TL, self.s, self.G
        band = self.band
        top = band(TL["key_first"])
        bot = min(PH, band(TL["n_rows"]))
        sub = cv.crop((0, top, cv.width, bot))
        off = self._key_off(T)
        dglow = ImageDraw.Draw(sub, "RGBA")
        glow = C.col(P["glow"])
        pen = None
        for K in self.t_keys:
            k, c = K["k"], K["c"]
            start, last = c["start"], K["last"]
            if T < start - 0.2:
                continue
            r = k["row"] - off
            if r + k["n"] <= 0 or r >= TL["cap"]:
                continue
            y0 = G * r
            gop = P_(T, start - 0.1, start + 0.3) * (1 - P_(T, last + 0.4, last + 1.2))
            if gop > 0.003:
                dglow.rectangle([86, y0, sub.width, y0 + G * k["n"] - 1], fill=glow[:3] + (int(round(glow[3] * gop)),))
            _comp(sub, self.kb, 38, y0 + 31 * s, P_(T, start, start + 0.3))
            words = c["words"]
            for j, mx, my, sp in K["marks"]:
                w = words[j]
                _grow(sub, sp, TX + mx, y0 + my, E_OUT(P_(T, w[2] - 0.05, w[2] + 0.35)))
            BP, img = K["BP"], K["img"]
            wi = -1
            for li, js in K["lines"].items():
                right = None
                for j in js:
                    w = words[j]
                    kk = P_(T, w[1], w[1] + (w[2] - w[1]) * 0.85)
                    if T >= w[1]:
                        wi = j
                    if kk > 0:
                        right = k["xs"][j] + k["widths"][j] * kk + (3 if kk >= 1 else 0)
                if right is None:
                    continue
                x0 = k["xs"][js[0]] - 0.03 * k["widths"][js[0]]
                ly = 5 * s + G * li
                crop = img.crop((max(0, int(BP + x0)), max(0, int(BP + ly - 4)), int(math.ceil(BP + right)),
                                 min(img.height, int(BP + ly + G + 4))))
                if crop.width > 0:
                    lop = C.clamp(1 + (r + li), 0, 1)
                    _comp(sub, crop, TX - BP + max(0, int(BP + x0)), y0 - BP + max(0, int(BP + ly - 4)), lop)
            if start - 0.15 <= T < last + 0.4:
                j = max(0, wi)
                w = words[j]
                kk = 0 if wi < 0 else P_(T, w[1], w[1] + (w[2] - w[1]) * 0.85)
                px = TX + k["xs"][j] + k["widths"][j] * kk
                py = y0 + 5 * s + G * k["li"][j] + 46 * s
                pen = (px, py, P_(T, start - 0.15, start + 0.1) * (1 - P_(T, last + 0.05, last + 0.4)))
        if pen:
            _comp(sub, self.pen, pen[0] - 2 * s, pen[1] - 38 * s, pen[2])
        cv.paste(sub, (0, top))

    # ---------- 끝 화면: 「오늘의 노트」 ----------
    def _prep_end(self):
        P, m, EL = self.P, self.m, self.EL
        s, G = self.s, self.G
        band = self.band
        f = C.font("batang_b", 52)
        self.e_chars = []
        x = 106.0
        base = C.line_baseline(80, 70, f)
        for ch in "오늘의 노트":
            if ch != " ":
                L = _Lay()
                L.text(x, base, ch, f, P["ink"])
                self.e_chars.append(L.cut())
            else:
                self.e_chars.append(None)
            x += f.getlength(ch)
        self.e_uline = band_sprite(x - 106 - 4, 3, 2, P["acc"])
        # 설교 전체 보기 · 설교 제목
        L = _Lay()
        fp = C.font("sans_b", 17)
        pw = _tw("설교 전체 보기", fp, 0.04) + 28
        S = 4
        big = Image.new("RGBA", (int(math.ceil(pw)) * S, 33 * S), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, big.width - 1, big.height - 1], radius=16.5 * S, fill=C.col(P["acc"]))
        L.img.alpha_composite(big.resize((big.width // S, 33), Image.LANCZOS), (TX, 184))
        L.text(TX + 14, C.line_baseline(184 + 8, 17, fp), "설교 전체 보기", fp, P["accInk"], 0.04)
        st = m.get("sermon_title") or m.get("title") or ""
        if st:
            fs = _fit_font(st, "batang_b", 32, PW_END - 40 - (TX + pw + 14), 0, 18)
            L.text(TX + pw + 14, C.line_baseline(178, 44, fs), st, fs, P["ink"])
        self.e_sermon = L.cut()
        meta = " · ".join(p for p in (m.get("scripture"), m.get("preacher"), m.get("church")) if p)
        self.e_meta = None
        if meta:
            L = _Lay()
            fm = _fit_font(meta, "sans_m", 22, 820, 0.01, 14)
            L.text(TX, C.line_baseline(230, 32, fm), meta, fm, P["ink2"], 0.01)
            self.e_meta = L.cut()
        # 차례 (요약)
        nCh = EL["n_ch"]
        self.e_lab_ch = self._label("차례", TX, band(0) + 6 * s) if nCh else None
        self.e_rows = []
        f_tm = C.font("sans_m", 19 * s)
        for i, ch in enumerate(self.chs[:nCh]):
            L = _Lay()
            y = band(1 + i)
            tm = _fmt(ch["start"])
            tmw = _tw(tm, f_tm, 0.04)
            fct = _fit_font(ch["title"], "batang_r", 30 * s, 470 - tmw - 16 - TX, 0, 14)
            L.text(TX, C.line_baseline(y + 4 * s, G, fct), ch["title"], fct, P["ink"])
            L.text(470 - tmw, C.line_baseline(y + 4 * s, G, f_tm), tm, f_tm, P["ink2"], 0.04)
            num = _num_img(P, i + 1, "sum", 30 * s)
            L.img.alpha_composite(num, (int(round(50 - num.width / 2)), int(round(y + 28 * s - num.height / 2))))
            self.e_rows.append(L.cut())
        # 본문 말씀
        self.e_lab_v, self.e_verse = None, None
        vl = EL["vl"]
        if vl:
            self.e_lab_v = self._label("본문 말씀", EL["vx"], band(0) + 6 * s, small=m.get("verse_ref") or "",
                                       right=PW_END - 40)
            L = _Lay()
            for j, t in enumerate(self.verse.split()):
                L.text(EL["vx"] + vl["xs"][j], C.line_baseline(band(1) + 5 * s + G * vl["li"][j], G, vl["f"]), t, vl["f"],
                       P["ink"])
            self.e_verse = L.cut()
        # 기억할 문장
        self.e_lab_key = self._label("기억할 문장", TX, band(EL["ekey"]) + 6 * s) if EL["ks"] else None
        self.e_keys = []
        for b in EL["ks"]:
            if b["row"] + b["n"] > EL["n_rows"]:
                break
            c = self.ctx.cues[b["ci"]]
            L = _Lay()
            f = b["f"]
            asc, desc = f.getmetrics()
            for j, w in enumerate(c["words"]):
                top = band(b["row"]) + 5 * s + G * b["li"][j]
                base = C.line_baseline(top, G, f)
                x = TX + b["xs"][j]
                if w[3]:  # 글자 칸 아래 9~25px 에 형광 띠
                    bt = base + desc
                    L.img.alpha_composite(band_sprite(b["widths"][j], 16 * s, 0, P["kmark"]),
                                          (int(round(x)), int(round(bt - 25 * s))))
                L.text(x, base, w[0], f, P["acc"] if w[3] else P["ink"])
            kb = (self.kb, 38, band(b["row"]) + 31 * s)
            self.e_keys.append(dict(item=L.cut(), kb=kb, ew=b["ew"]))
        # 채널 이름 (구독 원 왼쪽)
        self.e_handle = None
        ch = m.get("channel") or ""
        if ch:
            L = _Lay()
            fh = C.font("sans_sb", 22)
            hw = _tw(ch, fh, 0.03)
            L.text(PW_END - 186 - hw, C.line_baseline(SUB[1] - PY + SUB[2] / 2 - 28, 56, fh), ch, fh, P["ink2"], 0.03)
            self.e_handle = L.cut()
        # 빈 틀 (무대 좌표)
        self.slots = [(_dashed(SLOT1[2], SLOT1[3], 16, P["frame"], P["frameFill"]), SLOT1, (0.8, 1.4)),
                      (_dashed(SLOT2[2], SLOT2[3], 16, P["frame"], P["frameFill"]), SLOT2, (1.0, 1.6)),
                      (_dashed(SUB[2], SUB[2], 0, P["subFrame"], P["subFill"], circle=True),
                       (SUB[0], SUB[1], SUB[2], SUB[2]), (1.25, 1.85))]
        nk = max(1, len(self.e_keys))
        self.e_key_gap = 0.45 if nk <= 2 else max(0.12, (3.8 - 3.35) / (nk - 1))

    def _draw_end(self, cv, e):
        """「오늘의 노트」 — 끝 화면 시작부터 e 초."""
        if e < 0.95:
            return
        for i, it in enumerate(self.e_chars):
            if it is not None:
                _put(cv, it, E_OUT(P_(e, 1.0 + i * 0.09, 1.22 + i * 0.09)), 10)
        _grow(cv, self.e_uline, TX, 156, E_IO(P_(e, 1.55, 2.0)))
        _put(cv, self.e_sermon, E_OUT(P_(e, 1.8, 2.3)), 10)
        _put(cv, self.e_meta, E_OUT(P_(e, 1.95, 2.45)), 10)
        _put(cv, self.e_lab_ch, P_(e, 2.1, 2.5), 8)
        _put(cv, self.e_lab_v, P_(e, 2.1, 2.5), 8)
        gap = 0.15 if len(self.e_rows) <= 4 else max(0.08, 0.6 / (len(self.e_rows) - 1))
        for i, it in enumerate(self.e_rows):
            _put(cv, it, E_OUT(P_(e, 2.2 + i * gap, 2.65 + i * gap)), 8)
        _sweep(cv, self.e_verse, E_IO(P_(e, 2.35, 3.05)), self.EL["vx"] - 0.03 * self.EL["vw"], self.EL["vw"] * 1.03)
        _put(cv, self.e_lab_key, P_(e, 2.5, 2.9), 8)
        g = self.e_key_gap
        for k, K in enumerate(self.e_keys):
            a = 2.7 + k * g
            _sweep(cv, K["item"], E_IO(P_(e, a, a + 0.65)), TX - 0.03 * K["ew"], K["ew"] * 1.03)
            img, x, y = K["kb"]
            _comp(cv, img, x, y, P_(e, a, a + 0.2))
        _put(cv, self.e_handle, P_(e, 3.0, 3.5), 8)

    # ---------- 영상 창 ----------
    def _prep_window(self):
        P = self.P
        self.vf_lut = None
        if P["vf"] != 1.0:
            self.vf_lut = [int(v * P["vf"] + 0.5) for v in range(256)] * 3
        # 늘 같은 바탕: 배경 + 종이 그림자·테 + 창 그림자·테
        bg = self.bg.copy()
        _paste_color(bg, P["pshadow"], PX - self.p_pad, PY + 26 - self.p_pad, self.p_sh)
        _paste_color(bg, P["pline"], PX - 1, PY - 1, self.p_ring)
        _paste_color(bg, P["wshadow"], WX - self.w_pad, WY + 26 - self.w_pad, self.w_sh)
        _paste_color(bg, P["wline"], WX - 1, WY - 1, self.w_ring)
        self.bg_talk = bg

    def _video(self, T, src, size=(WW, WH)):
        ctx = self.ctx
        s = self._zoom(T)
        box = C.crop_box(ctx.src_w, ctx.src_h, WW, WH, ctx.focus, WH / (1080 * s), 1.0, 0.5, FACE_Y, ctx.keep_in)
        if src.size != (ctx.src_w, ctx.src_h):  # 혹시 원본 크기가 다르게 들어오면 비율대로
            kx, ky = src.width / ctx.src_w, src.height / ctx.src_h
            box = (box[0] * kx, box[1] * ky, box[2] * kx, box[3] * ky)
        vid = C.crop_resize(src, box, size)
        if ctx.keep_in:
            vid = self._cover_outside(vid, src, box, size)
        if self.vf_lut:
            vid = vid.point(self.vf_lut)
        return vid

    def _cover_outside(self, vid, src, box, size):
        """원본이 작아(720p 등) 1.8배 한도 때문에 창이 keep_in 밖(옆 화면 글씨)까지 들어오면
        그 부분을 keep_in 안 영상을 흐리게 키운 것으로 덮는다 — 가로 그라데이션으로 스며들게(시안 L1 방식)."""
        kx = src.width / self.ctx.src_w
        k0, k1 = self.ctx.keep_in[0] * kx, self.ctx.keep_in[2] * kx
        x0, x1 = box[0], box[2]
        if x0 >= k0 - 1 and x1 <= k1 + 1:
            return vid
        w, h = size
        sx = w / (x1 - x0)
        inner = (max(x0, k0), box[1], min(x1, k1), box[3])
        if inner[2] - inner[0] < 8:
            return vid
        blur = src.resize((max(2, w // 16), max(2, h // 16)), Image.BILINEAR, box=inner)
        blur = blur.filter(ImageFilter.GaussianBlur(1.5)).resize((w, h), Image.BILINEAR)
        import numpy as np
        xs = np.arange(w, dtype=np.float32)
        a = np.zeros(w, np.float32)
        if x1 > k1 + 1:   # 오른쪽 밖
            e = (k1 - x0) * sx
            a = np.maximum(a, np.clip((xs - (e - 70)) / 90, 0, 1))
        if x0 < k0 - 1:   # 왼쪽 밖
            e = (k0 - x0) * sx
            a = np.maximum(a, np.clip(((e + 70) - xs) / 90, 0, 1))
        mask = Image.fromarray(np.repeat((a * 255).astype(np.uint8)[None, :], h, axis=0), "L")
        vid.paste(blur, (0, 0), mask)
        return vid

    def _window(self, base, T, src, dx=0.0, dy=0.0, sc=1.0, op=1.0, shadow=False):
        """영상 창 — dx·dy 옮기기 · sc 키우기(가운데 기준) · op 투명도. shadow=True 면 그림자·테도 함께."""
        if op <= 0.003:
            return
        P = self.P
        w, h = max(2, int(round(WW * sc))), max(2, int(round(WH * sc)))
        x = WX + WW / 2 + dx - w / 2
        y = WY + WH / 2 + dy - h / 2
        full = (w, h) == (WW, WH)
        if shadow:
            if full:
                sh, pad, ring = self.w_sh, self.w_pad, self.w_ring
            else:
                sh, pad = shadow_mask(w, h, WR * sc, -14 * sc, 60 * sc)
                ring = ring_mask(w, h, WR * sc)
            _paste_color(base, P["wshadow"], x - pad, y + 26 * sc - pad, sh, op)
            _paste_color(base, P["wline"], x - 1, y - 1, ring, op)
        vid = self._video(T, src, (w, h))
        mask = self.w_mask if full else rr_mask(w, h, WR * sc)
        base.paste(vid, (int(round(x)), int(round(y))), _amul(mask, op))

    # ---------- 자막 ----------
    def _cap(self, i):
        if i not in self._caps:
            self._caps = {k: v for k, v in self._caps.items() if abs(k - i) <= 3}
            self._caps[i] = _Cap(self.ctx.cues[i]["words"], self.P)
        return self._caps[i]

    def _disp_cue(self, T):
        """시안 그대로 — 다음 줄이 시작될 때까지 지금 줄을 들고 있다."""
        if T >= self.dur:
            return -1
        ci = -1
        for i, c in enumerate(self.ctx.cues):
            if T >= c["start"] - 0.04:
                ci = i
            else:
                break
        return ci

    def _chap_of(self, t):
        k = 0
        for i, st in enumerate(self.ch_starts):
            if t >= st:
                k = i
        return k

    def _captions(self, base, T, fade=1.0):
        ctx = self.ctx
        cues = ctx.cues
        ci = self._disp_cue(T)
        if ci < 0 or fade <= 0.003 or not cues[ci].get("words"):
            return
        c = cues[ci]
        k = E_OUT(P_(T, c["start"] - 0.04, c["start"] + 0.26))
        cur = self._cap(ci)
        pad = _Cap.PAD

        def near(a, b):
            return a >= 0 and cues[b]["start"] - cues[a]["end"] < 2.5 and cues[a].get("words")

        cur_top = CUR_Y - CAP_LH * (cur.n - 1)
        if ci > 0 and near(ci - 1, ci):
            pv = self._cap(ci - 1)
            same = self._chap_of(cues[ci - 1]["start"]) == self._chap_of(c["start"])
            op = (1 - 0.3 * k) if same else (1 - k)
            if cur.n > 1 or pv.n > 1:  # 두 줄 자막이면 앞 줄은 자리를 비켜 준다
                op = 1 - k
            if k < 1 and ci > 1 and near(ci - 2, ci - 1) and self._chap_of(cues[ci - 2]["start"]) == \
                    self._chap_of(cues[ci - 1]["start"]) and cur.n == 1 and pv.n == 1:
                pp = self._cap(ci - 2)
                img = pp.scaled(0.8)
                self._cap_paste(base, img, pp, 0.8, PREV_Y - 26 * k, 0.7 * (1 - k) * fade)
            sc = 1 - 0.2 * k
            y = CUR_Y + (PREV_Y - CUR_Y) * k
            self._cap_paste(base, pv.scaled(sc), pv, sc, y, op * fade)
        img = cur.image(T)
        _comp(base, img, WX - pad, cur_top + (1 - k) * 28 - pad, k * fade)

    def _cap_paste(self, base, img, cap, sc, y, op):
        """앞 줄 — 줄 상자 가운데를 기준으로 sc 배. y = 줄 상자 위쪽(줄이기 전)."""
        if op <= 0.003:
            return
        pad = _Cap.PAD
        cx = WX + WW / 2
        cy = y + CAP_LH * cap.n / 2
        _comp(base, img, cx - (WW / 2 + pad) * sc, cy - (CAP_LH * cap.n / 2 + pad) * sc, op)

    # ================= 한 장 =================
    def frame(self, T: float, src: Image.Image) -> Image.Image:
        dur = self.dur
        e = T - dur
        if e >= 0:
            img = self._outro(T, src)
        else:
            img = self._talk_frame(T, src)
        out = self.ctx.outro
        close = E_IO(P_(e, out - 1.0, out)) if out > 1.0 else 0.0
        if close > 0.001:
            f = 1 - close
            img = img.point([int(v * f) for v in range(256)] * 3)
        return img

    def _talk_frame(self, T, src):
        P = self.P
        if T < INTRO_END:
            base = self._intro_backdrop(T)
            wIn = E_OUT(P_(T, 0, 0.9))
            op = 0.3 + 0.7 * P_(T, 0, 0.35)
            if T < 0.9:
                self._window(base, T, src, dx=(1 - wIn) * 36, op=op, shadow=True)
            else:
                self._window(base, T, src)
        else:
            key = self._talk_state(T)
            if self._bk[0] != key:
                if self.t_static is None:
                    cv = self._plain(PW)
                    self._draw_talk(cv, 99.0, "static")
                    self.t_static = cv
                cv = self.t_static.copy()
                self._draw_talk(cv, T, "dyn")
                bk = self.bg_talk.copy()
                bk.paste(cv, (PX, PY), self.p_mask)
                self._bk = (key, bk)
            base = self._bk[1].copy()
            self._window(base, T, src)
        self._captions(base, T)
        return base

    def _intro_backdrop(self, T):
        P = self.P
        unroll = E_OUT(P_(T, 0.1, 0.9))
        h = PH * unroll
        if T >= 0.9:
            base = self.bg_talk.copy()
            hv = PH
        else:
            base = self.bg.copy()
            hv = int(round(h))
            if hv >= 2:
                sh, pad = shadow_mask(PW, hv, PR, -12, 60)
                _paste_color(base, P["pshadow"], PX - pad, PY + 26 - pad, sh)
                _paste_color(base, P["pline"], PX - 1, PY - 1, ring_mask(PW, hv, PR))
        if hv >= 2:
            cv = self._plain(PW, P_(T, 0.4, 0.85))
            self._draw_talk(cv, T, "all")
            if hv < PH:
                rop = 1 - P_(T, 0.7, 1.0)
                if rop > 0.003:
                    if self.roll is None:
                        self.roll = C.vgradient((PW, 34), (0, 0, 0, 0), (0, 0, 0, 255)).getchannel("A")
                    _paste_color(cv, P["pshadow"], 0, hv - 34, self.roll, rop)
                cv = cv.crop((0, 0, PW, hv))
                mask = rr_mask(PW, hv, PR)
            else:
                mask = self.p_mask
            base.paste(cv, (PX, PY), mask)
        return base

    def _outro(self, T, src):
        P, dur = self.P, self.dur
        e = T - dur
        if e >= OUT_DONE and self._outro_img is not None:
            return self._outro_img.copy()
        e_eff = min(e, OUT_DONE)
        widen = E_IO(P_(e_eff, 0.25, 1.15))
        pw = PW + (PW_END - PW) * widen
        base = self.bg.copy()
        pwi = int(round(pw))
        if widen <= 0.001:
            _paste_color(base, P["pshadow"], PX - self.p_pad, PY + 26 - self.p_pad, self.p_sh)
            _paste_color(base, P["pline"], PX - 1, PY - 1, self.p_ring)
            mask = self.p_mask
        else:
            sh, pad = shadow_mask(pwi, PH, PR, -12, 60)
            _paste_color(base, P["pshadow"], PX - pad, PY + 26 - pad, sh)
            _paste_color(base, P["pline"], PX - 1, PY - 1, ring_mask(pwi, PH, PR))
            mask = rr_mask(pwi, PH, PR)
        cv = self._plain(pwi)
        top = 1 - P_(e_eff, 0, 0.45)
        if top > 0.003:
            plain = cv.copy()
            self._draw_talk(cv, T, "all")
            if top < 0.997:
                cv = Image.blend(plain, cv, top)
        self._draw_end(cv, e_eff)
        base.paste(cv, (PX, PY), mask)
        # 영상 창 — 오른쪽 위 빈 틀 자리로 줄며 사라짐
        wOut = E_IO(P_(e_eff, 0.1, 1.0))
        wop = 1 - P_(e_eff, 0.55, 1.05)
        if wop > 0.003:
            tx = (SLOT1[0] + SLOT1[2] / 2 - (WX + WW / 2)) * wOut
            ty = (SLOT1[1] + SLOT1[3] / 2 - (WY + WH / 2)) * wOut
            self._window(base, T, src, dx=tx, dy=ty, sc=1 - 0.38 * wOut, op=wop, shadow=True)
        self._captions(base, T, 1 - P_(e_eff, 0, 0.4))
        # 빈 틀
        for img, (x, y, w, h), (a, b) in self.slots:
            k = E_OUT(P_(e_eff, a, b))
            if k <= 0.003:
                continue
            sc = 0.96 + 0.04 * k
            im = img if sc >= 0.999 else img.resize((max(1, int(round(img.width * sc))),
                                                       max(1, int(round(img.height * sc)))), Image.BILINEAR)
            _comp(base, im, x + w / 2 - im.width / 2, y + h / 2 - im.height / 2, k)
        if e >= OUT_DONE:
            self._outro_img = base.copy()
        return base
