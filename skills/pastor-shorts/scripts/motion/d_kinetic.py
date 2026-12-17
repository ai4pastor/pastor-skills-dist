"""쇼츠 형식 「큰글자」 (시안 S4 큰 글자) — 위 영상 창 + 아래 큰 글자 판에 말하는 낱말이 솟아 쌓인다.

시작(0~1.4초): 어둡게 덮인 영상 창 위에 제목 낱말이 크게 쿵 찍혔다가(1.6→1배) 맨 위 제목 자리로 줄어 올라간다.
말하는 중: 줄(cue)을 1~4낱말 묶음으로 나눠, 낱말을 말하기 0.1초 전부터 아래에서 솟게 한다.
          다음 묶음 직전에 앞 묶음이 위로 빠진다.
강조 낱말: 기울어진 색 띠가 왼→오른으로 칠해지고, 띠가 지나간 글자만 색이 뒤집히며 톡 튄다.
핵심 문장: 한 판에 끝까지 쌓고 왼쪽에 세로선 · 영상은 핵심·전환 문장 동안 「가깝게」, 나머지 「넓게」 천천히 당긴다.
끝(3초): 판에 「설교 전체 보기」 띠 · 설교 제목 · 본문 · 설교자 · 교회.
"""
from __future__ import annotations

import math
import re

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from . import core as C

W, H = 1080, 1920
WIN = (60, 290, 960, 700)          # x, y, w, h
WIN_R = 26
SLAB = 14                          # 창 그림자 판 (오른쪽 아래로 밀린 단단한 그림자)
WIDE, CLOSE = (1.36, 1.44), (1.68, 1.76)   # 컷마다 배율 (시작 → 끝) — 1080p 원본 기준
CAP = dict(x=80, w=836, cy=1292, sizes=(128, 118, 108, 100, 92), lh=1.17, ls=-0.035, gap=0.26,
           padX=0.16, padT=0.07, padB=0.13, mar=0.05)
SIZE_PEN = (0, 8, 16, 24, 32)
HOOK = dict(s=150, x=104, slotS=78, slotX=60, slotY=176, ls=-0.04, maxW=872)
TM = dict(lead=0.10, rise=0.22, swapLead=0.22, exit=0.20, minHold=0.5, bandLead=0.13, bandMin=0.30)
F_WORD = "sans_black"   # Pretendard 850 → Black

PALETTES = [
    dict(name="보라 띠", bg="#0E1130", bg2="#1A1C4A", ink="#FFFFFF", dim="#A7ACD6", title="#FFFFFF",
         band="#6E56CF", band_ink="#FFFFFF", band_shadow="rgba(3,4,18,.9)", slab="#6E56CF", edge=None),
    dict(name="형광 노랑", bg="#0B0B0B", bg2="#171717", ink="#FFFFFF", dim="#A3A3A3", title="#FFFFFF",
         band="#FFE23A", band_ink="#0B0B0B", band_shadow="rgba(255,226,58,.26)", slab="rgba(255,226,58,.24)",
         edge=(3, "#FFE23A")),
    dict(name="종이", bg="#F2ECDF", bg2="#E8DFCC", ink="#1B1917", dim="#5E574D", title="#1B1917",
         band="#C8302A", band_ink="#FFFFFF", band_shadow="#1B1917", slab="#1B1917", edge=(4, "#1B1917")),
]

# ---------- 낱말 묶음 (형식 고유 규칙 — 시안 chunkCue 를 옮김) ----------
# 묶음 끝·묶음 머리 낱말이 어색한지는 core.break_cost 로 판단한다 (줄 나눔과 같은 규칙).
CHUNK = dict(maxWords=4, maxChars=12, keyMaxWords=5, keyMaxChars=18, idealLo=4, idealHi=10, gap=0.22,
             perChunk=8, keyPerChunk=40, minShown=0.45)
K_CHUNK_END = 30 / 5000     # break_cost(5000 = 줄 끝 금지어) → 묶음 비용 30
K_LINE_END = 40 / 5000      # break_cost(5000) → 줄 비용 40
BAND_SPLIT = 12             # 이어진 띠를 줄에서 쪼갤 때 (시안에 없던 형식 규칙)
PUNCT_END = re.compile(r"[,.?!…”’\"」』]$")
_BARE = re.compile(r"[“”\"‘’「」『』,.?!…]")
OPEN_Q = re.compile(r"^[“\"‘「『]+")
CLOSE_Q = re.compile(r"[”\"’」』]+$")


def _bare(s: str) -> str:
    return _BARE.sub("", s)


def _chunk_cost(ws, is_key):
    n = len(ws)
    chars = sum(len(_bare(w[0])) for w in ws)
    if n > (CHUNK["keyMaxWords"] if is_key else CHUNK["maxWords"]):
        return 1e6
    max_c = CHUNK["keyMaxChars"] if is_key else CHUNK["maxChars"]
    c = CHUNK["keyPerChunk"] if is_key else CHUNK["perChunk"]
    if chars > max_c:
        c += 100 + (chars - max_c) * 10
    elif chars > CHUNK["idealHi"]:
        c += (chars - CHUNK["idealHi"]) * 3
    if chars < CHUNK["idealLo"]:
        c += (CHUNK["idealLo"] - chars) * 3
    if n == 1 and chars <= 2:
        c += 12
    for i in range(n - 1):
        if PUNCT_END.search(ws[i][0]):
            c += 4 if ws[i][0].endswith(",") else 25
        if ws[i + 1][1] - ws[i][2] >= CHUNK["gap"]:
            c += 10
    return c


def chunk_cue(ws: list, is_key: bool) -> list:
    """줄(cue) 하나의 낱말들 → 1~4낱말(핵심 문장은 5낱말까지) 묶음들. 모든 나눔을 따져 비용이 가장 작은 것."""
    n = len(ws)
    if n == 0:
        return []
    best = [math.inf] * (n + 1)
    frm = [-1] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(max(0, j - 5), j):
            shown = (ws[j][1] if j < n else ws[j - 1][2] + 0.3) - ws[i][1]
            end = C.break_cost(ws[j - 1][0], ws[j][0]) * K_CHUNK_END if j < n else 0.0
            c = best[i] + _chunk_cost(ws[i:j], is_key) + end + \
                ((CHUNK["minShown"] - shown) * 40 if shown < CHUNK["minShown"] else 0)
            if c < best[j]:
                best[j], frm[j] = c, i
    out, j = [], n
    while j > 0:
        i = frm[j]
        out.insert(0, ws[i:j])
        j = i
    return out


# ---------- 글자 폭 · 조각 ----------
_tw_cache: dict = {}


def tw(text: str, s: float, key: str = F_WORD, ls: float = CAP["ls"]) -> float:
    """CSS 와 같은 글자 폭 — 글꼴 폭 + 자간 × 글자 수 (마지막 글자 뒤 자간 포함)."""
    k = (text, s, key, ls)
    v = _tw_cache.get(k)
    if v is None:
        v = C.font(key, s).getlength(text) + ls * s * len(text) if text else 0.0
        _tw_cache[k] = v
    return v


def place_line(ws: list, s: float):
    """한 줄 안의 조각 배치 — 강조 낱말은 띠 상자로 묶고(연달은 강조는 띠 하나), 여는·닫는 따옴표는 띠 밖에."""
    items, x, band, first = [], 0.0, None, True
    gap, mar, pad = CAP["gap"] * s, CAP["mar"] * s, CAP["padX"] * s

    def close_band():
        nonlocal band, x
        if band:
            band["w"] += pad
            x = band["x"] + band["w"] + mar
            band = None

    for w in ws:
        t = w[0]
        if not w[3]:
            close_band()
            if not first:
                x += gap
            items.append(dict(type="w", w=w, text=t, x=x))
            x += tw(t, s)
        else:
            mo, mc = OPEN_Q.search(t), CLOSE_Q.search(t)
            op = mo.group(0) if mo else ""
            cl = mc.group(0) if mc and mc.start() >= len(op) else ""
            core_t = t[len(op):len(t) - len(cl)]
            if op:
                close_band()
            if band:
                band["words"].append(dict(w=w, text=core_t, x=band["w"] + gap))
                band["w"] += gap + tw(core_t, s)
            else:
                if not first:
                    x += gap
                if op:
                    items.append(dict(type="w", w=w, text=op, x=x))
                    x += tw(op, s)
                x += mar
                band = dict(type="band", x=x, w=pad, words=[])
                items.append(band)
                band["words"].append(dict(w=w, text=core_t, x=pad))
                band["w"] += tw(core_t, s)
            if cl:
                close_band()
                x -= mar
                items.append(dict(type="w", w=w, text=cl, x=x))
                x += tw(cl, s)
        first = False
    close_band()
    return items, x


def _best_break(ws, s, max_l):
    """한 크기에서 낱말 사이 끊기 모든 경우 → 비용이 가장 작은 줄 나눔. 줄 끝·줄 머리는 core.break_cost."""
    n = len(ws)
    best = None
    for mask in range(1 << (n - 1)):
        lines = [[ws[0]]]
        for i in range(1, n):
            if mask & (1 << (i - 1)):
                lines.append([ws[i]])
            else:
                lines[-1].append(ws[i])
        if len(lines) > max_l:
            continue
        widths = [place_line(l, s)[1] for l in lines]
        if any(w > CAP["w"] for w in widths):
            continue
        c = (len(lines) - 1) * 3
        for i in range(len(lines) - 1):
            c += C.break_cost(lines[i][-1][0], lines[i + 1][0][0]) * K_LINE_END
            if lines[i][-1][3] and lines[i + 1][0][3]:   # 연달은 강조 낱말은 띠 하나로 — 띠를 두 줄로 쪼개지 않게
                c += BAND_SPLIT
        if len(lines) > 1:
            c += 0.006 * (max(widths) - min(widths))
        if best is None or c < best[0]:
            best = (c, lines)
    return best


def layout_chunk(ws: list, is_key: bool) -> dict:
    """묶음 하나를 판(왼쪽 x=80, 너비 836)에 놓는다 — 크기 128~92 × 줄 나눔 중 비용이 가장 작은 것."""
    max_l = 3 if is_key else 2
    pick = None
    for i, sz in enumerate(CAP["sizes"]):
        r = _best_break(ws, sz, max_l)
        if r and (pick is None or r[0] + SIZE_PEN[i] < pick[0]):
            pick = (r[0] + SIZE_PEN[i], sz, r[1])
    if pick is None:  # 아주 긴 낱말 — 더 작게, 줄 더 많이 (시안에는 없던 안전장치)
        sz = CAP["sizes"][-1]
        while pick is None and sz >= 40:
            r = _best_break(ws, sz, 4) if len(ws) <= 12 else None
            if r:
                pick = (0, sz, r[1])
            sz -= 8
        if pick is None:
            sz = 40
            pick = (0, sz, [[w] for w in ws])
    s, lines = pick[1], pick[2]
    lh = s * CAP["lh"]
    h = len(lines) * lh - (lh - s)
    top = round(CAP["cy"] - h / 2)
    out = []
    for i, l in enumerate(lines):
        items, width = place_line(l, s)
        out.append(dict(y=top + i * lh, first_start=l[0][1], items=items, width=width))
    return dict(s=s, top=top, h=h, lines=out)


class Chunk:
    __slots__ = ("ws", "cue", "is_key", "start", "idx", "tilt", "s", "top", "h", "lines", "exit_at", "floor",
                 "in_at", "bands")

    def __init__(self, ws, cue, is_key, idx):
        self.ws, self.cue, self.is_key, self.idx = ws, cue, is_key, idx
        self.start = ws[0][1]
        self.tilt = 1.4 if idx % 2 else -1.6
        lay = layout_chunk(ws, is_key)
        self.s, self.top, self.h, self.lines = lay["s"], lay["top"], lay["h"], lay["lines"]
        self.exit_at, self.floor, self.in_at = 0.0, -9.0, 0.0
        self.bands = []
        for L in self.lines:
            for it in L["items"]:
                if it["type"] == "band":
                    bw = [x["w"] for x in it["words"]]
                    a = bw[0][1] - TM["bandLead"]
                    it["a"], it["b"] = a, max(a + TM["bandMin"], bw[-1][2])
                    it["line_y"] = L["y"]
                    self.bands.append(it)


def _text_sprite(text, key, s, color, ls, shadow=None):
    """글자 조각 — 자간을 주고 글자 사이 글꼴 폭(커닝 포함)대로 놓는다. shadow=[(dx, dy, 흐림, 색), …]."""
    f = C.font(key, s)
    asc, desc = f.getmetrics()
    pad = 12 if not shadow else int(max(b for _, _, b, _ in shadow) * 3 + 12)
    wdt = tw(text, s, key, ls)
    img = Image.new("RGBA", (int(math.ceil(wdt)) + pad * 2 + 4, asc + desc + pad * 2), (0, 0, 0, 0))
    pos = [f.getlength(text[:i]) + ls * s * i for i in range(len(text))]

    def draw(d, dx, dy, fill):
        for c, x in zip(text, pos):
            d.text((pad + x + dx, pad + asc + dy), c, font=f, fill=fill, anchor="ls")

    for dx, dy, blur, scol in shadow or []:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw(ImageDraw.Draw(sh), dx, dy, C.col(scol))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)) if blur else sh)
    draw(ImageDraw.Draw(img), 0, 0, C.col(color))
    return C.Sprite(img, pad, pad + asc, wdt, asc, desc)


def _comp(dst: Image.Image, img: Image.Image, x: float, y: float, op: float = 1.0):
    """RGBA 위에 RGBA 를 제대로 겹친다(알파 합성) — 밖으로 나간 부분은 잘라 낸다."""
    if op <= 0.003:
        return
    x, y = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(img.width, dst.width - x), min(img.height, dst.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    if op < 0.997:
        img = C.with_opacity(img, op)
    dst.alpha_composite(img, (x + sx0, y + sy0), (sx0, sy0, sx1, sy1))


def _round_mask(w, h, r, scale=3):
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    r = max(0.0, min(r, w / 2, h / 2))
    return C.rounded_mask(w, h, r, scale)


class Design:
    key, kind, size = "큰글자", "shorts", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        P = self.P
        self.dur = ctx.dur
        x, y, w, h = WIN

        # ---- 바탕 (그라데이션 · 창 그림자 판) ----
        bg = C.vgradient((W, H), P["bg"], P["bg2"], (0.46, 1.0))
        slab = Image.new("RGBA", (w, h), C.col(P["slab"]))
        mask = _round_mask(w, h, WIN_R)
        slab.putalpha(Image.eval(mask, lambda v, a=C.col(P["slab"])[3]: v * a // 255))
        bg.alpha_composite(slab, (x + SLAB, y + SLAB))
        self.bg = bg.convert("RGB")
        self.win_mask = mask
        self.edge = None
        if P["edge"]:
            bw, ec = P["edge"]
            outer = _round_mask(w, h, WIN_R)
            inner = Image.new("L", (w, h), 0)
            inner.paste(_round_mask(w - 2 * bw, h - 2 * bw, WIN_R - bw), (bw, bw))
            ring = Image.new("RGBA", (w, h), C.col(ec))
            ring.putalpha(ImageChops.subtract(outer, inner))
            self.edge = ring

        # ---- 머리 줄: ■ 주일 말씀 · 본문 ----
        self.lab = self._label_sprite()
        # ---- 제목(훅) 낱말 ----
        self._layout_title()
        # ---- 이름표 (창 안 왼쪽 아래) ----
        self.pill = self._pill_sprite()
        # ---- 컷 표 ----
        self.shots = self._build_shots()
        # ---- 낱말 묶음 표 ----
        self.chunks = self._build_chunks()
        self._sp_cache: dict = {}
        self._band_final: dict = {}
        self._band_tmp: dict = {}
        # ---- 끝 화면 ----
        self._build_end()

        # ---- 시작이 끝난 뒤 늘 같은 바탕 (머리 줄 · 제목 자리) ----
        st = self.bg.copy()
        C.paste_img(st, self.lab, 60, 128 - self.lab_off)
        for o in self.title:
            C.paste(st, o["slot_sp"], o["sx"], o["sy"] + o["slot_bl"])
        self.steady = st
        self.steady_from = max([1.45] + [o["done"] for o in self.title])

    # ---------- 미리 그리기 ----------
    def _label_sprite(self):
        """■ 주일 말씀 · 본문 — 본문이 길면 글자를 줄여 화면 안(너비 960)에 넣는다."""
        P, m = self.P, self.ctx.meta
        parts = []
        lk = m.get("label_ko", "주일 말씀")
        if lk:
            parts.append(("b", lk))
        if m.get("scripture"):
            if lk:
                parts.append(("t", "·"))
            parts.append(("t", m["scripture"]))

        def key(k):
            return "sans_xb" if k == "b" else "sans_b"

        px = 31
        while px > 20 and 16 + sum(16 + tw(t, px, key(k), -0.01) for k, t in parts) > W - 120:
            px -= 1
        total = 16 + sum(16 + tw(t, px, key(k), -0.01) for k, t in parts)
        img = Image.new("RGBA", (int(total) + 40, 60), (0, 0, 0, 0))
        off = 10   # 그림 안 위 여백 — 줄 상자(높이 40)의 위가 y=10
        base = C.line_baseline(off, 40, C.font("sans_b", px))
        sq = Image.new("RGBA", (16 * 4, 16 * 4), (0, 0, 0, 0))   # 16px 네모 · 둥근 3px · -8° (4배로 그려 줄임)
        ImageDraw.Draw(sq).rounded_rectangle([0, 0, 63, 63], radius=12, fill=C.col(P["band"]))
        sq = sq.rotate(8, resample=Image.BICUBIC, expand=True)
        sq = sq.resize((max(1, round(sq.width / 4)), max(1, round(sq.height / 4))), Image.LANCZOS)
        img.alpha_composite(sq, (int(round(8 - sq.width / 2)), int(round(off + 20 - sq.height / 2))))
        xx = 16
        for k, t in parts:
            xx += 16
            sp = _text_sprite(t, key(k), px, P["title"] if k == "b" else P["dim"], -0.01)
            C.paste(img, sp, xx, base)
            xx += tw(t, px, key(k), -0.01)
        self.lab_off = off
        return img

    def _layout_title(self):
        """제목 낱말 — 훅 자리(150px, 영상 창 위 여러 줄)와 제목 자리(78px, 맨 위 한 줄).

        시안에 없던 안전장치: 훅이 창(높이 700)에 넉 줄 넘게 들어가면 글자를 줄이고,
        제목 자리 한 줄이 화면 너비(960)를 넘으면 46px까지 줄이고, 그래도 넘으면 두 줄(52px 이하)로.
        """
        P = self.P
        words = (self.ctx.meta.get("title") or "").split()
        self.title = []
        if not words:
            return
        s = HOOK["s"]
        while True:
            gap, lines, cur, cw = 0.24 * s, [], [], 0.0
            for t in words:
                wd = tw(t, s, "sans_black", HOOK["ls"])
                if cur and cw + gap + wd > HOOK["maxW"]:
                    lines.append(cur)
                    cur, cw = [], 0.0
                cur.append((t, wd))
                cw += (gap if cw else 0) + wd
            lines.append(cur)
            lh = s * 1.08
            hh = len(lines) * lh - (lh - s)
            widest = max(wd for L in lines for _, wd in L)
            if (hh <= 640 and widest <= HOOK["maxW"]) or s <= 40:
                break
            s -= 10
        top = WIN[1] + (WIN[3] - hh) / 2
        items = []
        for li, L in enumerate(lines):
            hx = HOOK["x"]
            for t, wd in L:
                items.append(dict(t=t, w=wd, hx=hx, hy=top + li * lh))
                hx += wd + gap
        # 제목 자리
        avail = W - HOOK["slotX"] * 2
        ws_ = [o["w"] for o in items]
        full = sum(ws_) + gap * (len(items) - 1)
        rows = [(0, len(items))]
        slot_px = min(float(HOOK["slotS"]), avail * s / full)
        if slot_px < 46:
            rows = C.split_lines([o["t"] for o in items], ws_, gap, full, 2) or rows
            row_w = max(sum(ws_[a:b]) + gap * (b - a - 1) for a, b in rows)
            slot_px = min(52.0, avail * s / row_w)
        k = slot_px / s
        for r, (a, b) in enumerate(rows):
            sx = HOOK["slotX"]
            for o in items[a:b]:
                o["sx"], o["sy"] = sx, HOOK["slotY"] + r * slot_px * 1.08
                sx += (o["w"] + gap) * k
        bl = C.line_baseline(0, s, C.font("sans_black", s))
        slot_bl = C.line_baseline(0, s * k, C.font("sans_black", s * k))
        n = len(items)
        shadow = [(0, 6, 13, "rgba(0,0,0,.55)"), (0, 2, 2, "rgba(0,0,0,.5)")]
        for i, o in enumerate(items):
            o["k"], o["s"], o["bl"] = k, s, bl
            o["t0"] = 0.04 + i * min(0.26, 0.55 / n)
            o["done"] = max(1.27 + i * 0.05, o["t0"] + 0.24)
            o["a_sp"] = _text_sprite(o["t"], "sans_black", s, "#FFFFFF", HOOK["ls"], shadow)
            o["b_sp"] = _text_sprite(o["t"], "sans_black", s, P["title"], HOOK["ls"])
            o["slot_sp"] = _text_sprite(o["t"], "sans_black", s * k, P["title"], HOOK["ls"])
            o["slot_bl"] = slot_bl
        self.title = items

    def _pill_sprite(self):
        """설교자 · 교회 이름표 — 길면 글자를 줄여 창 안(너비 900)에 넣는다."""
        m = self.ctx.meta
        pre, ch = m.get("preacher"), m.get("church")
        if not pre and not ch:
            return None
        segs = []
        if pre:
            segs.append((pre + (" " if ch else ""), "sans_b", 255))
        if ch:
            segs.append(((("· " if pre else "") + ch), "sans_sb", int(255 * 0.82)))
        px = 31
        while px > 20 and 44 + sum(tw(t, px, k, -0.01) for t, k, _ in segs) > WIN[2] - 60:
            px -= 1
        asc, desc = C.font("sans_b", px).getmetrics()
        tw_ = sum(tw(t, px, k, -0.01) for t, k, _ in segs)
        pw, ph = int(round(22 + tw_ + 22)), int(12 + asc + desc + 13)
        img = Image.new("RGBA", (pw, ph), (10, 10, 14, 158))
        img.putalpha(Image.eval(_round_mask(pw, ph, 14), lambda v: v * 158 // 255))
        x = 22
        base = 12 + asc
        for t, k, a in segs:
            sp = _text_sprite(t, k, px, (255, 255, 255, 255), -0.01)
            _comp(img, sp.img, x - sp.ox, base - sp.oy, a / 255)
            x += tw(t, px, k, -0.01)
        return img

    def _build_shots(self):
        cues, dur = self.ctx.cues, self.dur
        close = set(self.ctx.key_lines)
        if self.ctx.turn_line is not None:
            close.add(self.ctx.turn_line)
        cuts, cur = [], None
        for i, c in enumerate(cues):
            cl = i in close
            if cl != cur:
                cuts.append((0.0 if i == 0 else c["start"], cl))
                cur = cl
        if not cuts:
            cuts = [(0.0, False)]
        out = []
        for i, (t, cl) in enumerate(cuts):
            b = cuts[i + 1][0] if i < len(cuts) - 1 else dur
            z0, z1 = CLOSE if cl else WIDE
            out.append((t, b, z0, z1))
        return out

    def _build_chunks(self):
        ctx = self.ctx
        lst = []
        for ci, cue in enumerate(ctx.cues):
            ws = [w for w in cue.get("words", []) if w and w[0]]
            is_key = ci in ctx.key_lines
            for part in chunk_cue(ws, is_key):
                lst.append(Chunk(part, ci, is_key, len(lst)))
        for i, c in enumerate(lst):
            nx = lst[i + 1] if i + 1 < len(lst) else None
            c.exit_at = min(max(nx.start - TM["swapLead"], c.start + TM["minHold"]), nx.start - 0.05) \
                if nx else self.dur
        for i, c in enumerate(lst):
            pv = lst[i - 1] if i else None
            c.floor = pv.exit_at + TM["exit"] * 0.7 if pv else -9.0
            c.in_at = max(c.start - TM["lead"], c.floor)
        return lst

    def _build_end(self):
        """끝 화면 — 「설교 전체 보기」 띠 + 설교 제목 + 본문 + 설교자 · 교회 (판 가운데에 세로로 맞춤).

        시안에 없던 안전장치: 설교 제목이 66px 한 줄로 안 들어가면 48px까지 줄이고, 그래도 길면 두 줄로.
        없는 정보는 빼고 아래 줄을 당긴다.
        """
        P, m, t0 = self.P, self.ctx.meta, self.dur
        s = 116
        ws = [[t, t0 + 0.32 + i * 0.12, t0 + 0.95, 1] for i, t in enumerate(("설교", "전체", "보기"))]
        avail = W - 160
        # 설교 제목 줄
        title = m.get("sermon_title") or m.get("title") or ""
        t_lines, t_px = [], 66
        if title:
            st = f"「{title}」"
            while t_px > 48 and tw(st, t_px) > avail:
                t_px -= 2
            t_lines = [st]
            if tw(st, t_px) > avail:
                toks = st.split(" ")
                for px in range(56, 33, -2):
                    widths = [tw(t, px) for t in toks]
                    sp_ = C.font(F_WORD, px).getlength(" ") + CAP["ls"] * px
                    rows = C.split_lines(toks, widths, sp_, avail, 2) if len(toks) > 1 else None
                    if rows:
                        t_px, t_lines = px, [" ".join(toks[a:b]) for a, b in rows]
                        break
                else:
                    t_px = 34
        st_h = (80 if t_px == 66 else t_px * 1.2) * len(t_lines)
        # 본문 · 설교자 · 교회 줄
        mi = []
        if m.get("scripture"):
            mi.append([(m["scripture"], "sans_b", P["dim"])])
        who = []
        if m.get("preacher"):
            who.append((m["preacher"], "sans_xb", P["ink"]))
        if m.get("church"):
            who.append(((" · " if who else "") + m["church"], "sans_b", P["dim"]))
        if who:
            mi.append(who)
        total = s + 46 + (st_h + 26 if t_lines else 0) + len(mi) * 40 * 1.38
        top = round(CAP["cy"] - total / 2)
        items, width = place_line(ws, s)
        c = Chunk.__new__(Chunk)
        c.ws, c.cue, c.is_key, c.idx, c.start, c.tilt = ws, -1, False, -1, t0 + 0.15, -1.6
        c.s, c.top, c.h, c.floor, c.in_at, c.exit_at = s, top, s, -9.0, t0, 1e9
        c.lines = [dict(y=top, first_start=ws[0][1], items=items, width=width)]
        c.bands = []
        for it in items:
            if it["type"] == "band":
                bw = [x["w"] for x in it["words"]]
                a = bw[0][1] - TM["bandLead"]
                it["a"], it["b"], it["line_y"] = a, max(a + TM["bandMin"], bw[-1][2]), top
                c.bands.append(it)
        self.end_chunk = c
        y = top + s + CAP["padT"] * s + 46
        self.end_lines = []   # (조각, 기준선, 나타나기 시작(끝 화면 기준 초), 솟는 거리)
        if t_lines:
            f = C.font(F_WORD, t_px)
            lh = 66 * 1.2 if t_px == 66 else t_px * 1.2
            for st_line in t_lines:
                self.end_lines.append((_text_sprite(st_line, F_WORD, t_px, P["ink"], CAP["ls"]),
                                       C.line_baseline(y, lh, f), 0.78, 26))
                y += lh
            y += (80 - lh if t_px == 66 else 0) + 26
        f40 = C.font("sans_b", 40)
        for j, segs in enumerate(mi):
            px = 40
            while px > 24 and sum(tw(t, px, k, -0.01) for t, k, _ in segs) > avail:
                px -= 1
            img = Image.new("RGBA", (W, 90), (0, 0, 0, 0))
            x = 0
            for t, k, colr in segs:
                sp = _text_sprite(t, k, px, colr, -0.01)
                _comp(img, sp.img, x - sp.ox, 60 - sp.oy)
                x += tw(t, px, k, -0.01)
            self.end_lines.append((C.Sprite(img, 0, 60, x), C.line_baseline(y + 55 * j, 40 * 1.38, f40),
                                   (0.94, 1.04)[min(j, 1)], 22))

    # ---------- 조각 ----------
    def _sprite(self, c, text, color):
        """낱말 조각 — 묶음 번호별로 모아 두고, 지나간 묶음 것은 _prune 이 버린다(긴 영상에서도 메모리가 늘지 않게)."""
        s = c.s
        k = (c.idx, text, s, color)
        sp = self._sp_cache.get(k)
        if sp is None:
            sp = _text_sprite(text, F_WORD, s, color, CAP["ls"])
            self._sp_cache[k] = sp
        return sp

    def _band_img(self, c: Chunk, b: dict, T: float):
        """띠 상자 — 띠 칠하기 + 보통 글자 + 띠 글자(띠가 지나간 왼쪽만)를 그린 뒤 기울여 돌린다."""
        P, s = self.P, c.s
        a0 = max(b["a"], c.floor)
        sw = round(C.ease_in_out(C.prog(T, a0, max(b["b"], a0 + TM["bandMin"]))), 4)
        ks = tuple(round(C.prog(T, max(bw["w"][1] - TM["lead"], c.floor),
                                max(bw["w"][1] - TM["lead"], c.floor) + TM["rise"]), 4) for bw in b["words"])
        key = (c.idx, id(b), sw, ks)
        final = sw in (0.0, 1.0) and all(k in (0.0, 1.0) for k in ks)
        hit = (self._band_final if final else self._band_tmp).get(key)
        if hit is not None:
            return hit
        pt, pb = CAP["padT"] * s, CAP["padB"] * s
        bw_, bh = b["w"], s + pt + pb
        mx, my = int(0.2 * bw_ + 0.3 * s), int(0.5 * s)
        cw, ch = int(math.ceil(bw_)) + 2 * mx, int(math.ceil(bh)) + 2 * my
        cv = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        if sw > 0:
            fw = bw_ * sw
            r = 0.13 * s
            if "mask" not in b or b["mask_s"] != s:
                b["mask"], b["mask_s"] = _round_mask(bw_, bh, r), s
            fm = b["mask"] if sw >= 0.9999 else b["mask"].resize((max(1, round(fw)), b["mask"].height), Image.BILINEAR)
            shc = C.col(P["band_shadow"])
            sh = Image.new("RGBA", fm.size, shc)
            sh.putalpha(Image.eval(fm, lambda v, a=shc[3]: v * a // 255) if shc[3] < 255 else fm)
            _comp(cv, sh, mx + 0.06 * s * sw, my + 0.08 * s)
            fl = Image.new("RGBA", fm.size, C.col(P["band"]))
            fl.putalpha(fm)
            _comp(cv, fl, mx, my)
        layer_b = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)) if sw > 0 else None
        bl = C.line_baseline(0, s, C.font(F_WORD, s))
        for bw, k in zip(b["words"], ks):
            if k <= 0:
                continue
            e = C.ease_out(k)
            pop = 1.35 + (1 - 1.35) * C.ease_back(k)
            left, topy = mx + bw["x"], my + pt
            wdt = tw(bw["text"], s)
            ox, oy = left + wdt / 2, topy + 0.8 * s
            dy = (1 - e) * 0.3 * s
            for color, dst in ((P["ink"], cv), (P["band_ink"], layer_b)):
                if dst is None:
                    continue
                sp = self._sprite(c, bw["text"], color)
                if abs(pop - 1) > 1e-3:
                    sp = sp.scaled(pop)
                xx = ox + (left - ox) * pop
                yy = oy + dy + (topy + bl - oy) * pop
                _comp(dst, sp.img, xx - sp.ox, yy - sp.oy, k)
        if layer_b is not None:
            x0 = max(0, int(round(mx - 0.05 * bw_)))
            x1 = int(round(mx + bw_ * sw))
            y0 = max(0, int(round(my - 0.2 * bh)))
            y1 = min(ch, int(round(my + 1.2 * bh)))
            if x1 > x0:
                cv.alpha_composite(layer_b.crop((x0, y0, x1, y1)), (x0, y0))
        rot = cv.rotate(-c.tilt, resample=Image.BICUBIC, expand=True)
        # 띠 가운데가 돌린 그림의 어디로 갔는지
        bcx, bcy = mx + bw_ / 2 - cw / 2, my + bh / 2 - ch / 2
        th = math.radians(c.tilt)
        rx = bcx * math.cos(th) - bcy * math.sin(th)
        ry = bcx * math.sin(th) + bcy * math.cos(th)
        out = (rot, rot.width / 2 + rx, rot.height / 2 + ry)
        if final:
            self._band_final[key] = out
        else:
            if len(self._band_tmp) > 6:
                self._band_tmp.clear()
            self._band_tmp[key] = out
        return out

    def _draw_chunk(self, base, c: Chunk, T: float, out: float):
        s = c.s
        op_c = 1 - out
        dy_c = -out * 70
        bl = C.line_baseline(0, s, C.font(F_WORD, s))
        for L in c.lines:
            for it in L["items"]:
                if it["type"] == "w":
                    t0 = max(it["w"][1] - TM["lead"], c.floor)
                    k = C.prog(T, t0, t0 + TM["rise"])
                    if k <= 0:
                        continue
                    e = C.ease_out(k)
                    sp = self._sprite(c, it["text"], self.P["ink"])
                    C.paste(base, sp, CAP["x"] + it["x"], L["y"] + bl + (1 - e) * 0.3 * s + dy_c, k * op_c)
                else:
                    t_first = max(it["words"][0]["w"][1] - TM["lead"], c.floor)
                    if T < min(t_first, max(it["a"], c.floor)):
                        continue
                    rot, cx, cy = self._band_img(c, it, T)
                    bx = CAP["x"] + it["x"] + it["w"] / 2
                    by = it["line_y"] - CAP["padT"] * s + s * (1 + CAP["padT"] + CAP["padB"]) / 2
                    C.paste_img(base, rot, bx - cx, by - cy + dy_c, op_c)

    def _prune(self, lo, hi):
        """보이는 묶음(lo~hi) 둘레 것과 끝 화면(-1) 것만 남긴다."""
        keep = (lambda i: i == -1 or lo - 1 <= i <= hi + 1)
        for d in (self._sp_cache, self._band_final):
            if len(d) > 48:
                for k in [k for k in d if not keep(k[0])]:
                    del d[k]

    def _kbar_h(self, c: Chunk, T):
        lh = c.s * CAP["lh"]
        h = c.s - 4
        for i, L in enumerate(c.lines):
            if i:
                t = L["first_start"]
                h += lh * C.ease_out(C.prog(T, t - TM["lead"], t - TM["lead"] + 0.3))
        return h

    def chunk_debug(self):
        out = []
        for c in self.chunks:
            out.append(f"{c.start:6.2f} {c.s} " + " / ".join(
                " ".join(it["text"] if it["type"] == "w" else "[" + " ".join(x["text"] for x in it["words"]) + "]"
                         for it in L["items"]) for L in c.lines))
        return out

    # ---------- 그리기 ----------
    def _video(self, T, src):
        ctx = self.ctx
        x, y, w, h = WIN
        vt = C.clamp(T, 0, self.dur)
        sh = self.shots[0]
        for s_ in self.shots:
            if vt >= s_[0]:
                sh = s_
        z = sh[2] + (sh[3] - sh[2]) * C.prog(vt, sh[0], sh[1])
        box = C.crop_box(ctx.src_w, ctx.src_h, w, h, ctx.focus, h / (1080 * z), 1.0, 0.5, 0.4, ctx.keep_in)
        return C.crop_resize(src, box, (w, h))

    def frame(self, T: float, src: Image.Image) -> Image.Image:
        P, dur = self.P, self.dur
        x, y, w, h = WIN
        intro = T < self.steady_from
        base = (self.bg if intro else self.steady).copy()
        if intro:
            lp = C.prog(T, 1.1, 1.45)
            C.paste_img(base, self.lab, 60, 128 - self.lab_off + (1 - C.ease_out(lp)) * 12, lp)

        # ---- 영상 창: 영상 · 덮개 · 이름표 · 진행선 ----
        vid = self._video(T, src)
        scrim = 0.58 * (1 - C.prog(T, 0.85, 1.3)) + 0.32 * C.prog(T, dur, dur + 0.5)
        if scrim > 0.002:
            vid = ImageEnhance.Brightness(vid).enhance(1 - scrim)
        if self.pill is not None:
            pin = C.prog(T, 1.5, 1.8)
            pp = pin * (1 - C.prog(T, 6.0, 6.3))
            if pp > 0:
                C.paste_img(vid, self.pill, 28, h - 30 - self.pill.height + (1 - C.ease_out(pin)) * 18, pp)
        pr = C.clamp(T / dur, 0, 1) if dur > 0 else 1
        if pr > 0:
            ImageDraw.Draw(vid).rectangle([0, h - 7, w * pr, h - 1], fill=C.col(P["band"])[:3])
        base.paste(vid, (x, y), self.win_mask)
        if self.edge is not None:
            base.paste(self.edge, (x, y), self.edge)

        # ---- 자막 묶음 (많아야 둘) ----
        kc, k_out, seen = None, 0.0, []
        for c in self.chunks:
            if T < c.in_at - 0.02 or T > c.exit_at + TM["exit"]:
                continue
            out = C.ease_out(C.prog(T, c.exit_at, c.exit_at + TM["exit"]))
            if out >= 1:
                continue
            self._draw_chunk(base, c, T, out)
            seen.append(c.idx)
            if c.is_key:
                kc, k_out = c, out
        if seen:
            self._prune(min(seen), max(seen))
        # ---- 핵심 문장 세로선 ----
        if kc is not None:
            sy = C.ease_out(C.prog(T, kc.start - 0.25, kc.start + 0.35))
            bh = self._kbar_h(kc, T) * sy
            if bh > 0.5 and k_out < 1:
                top = kc.top + 6 - k_out * 70
                bar = Image.new("RGBA", (9, max(1, int(math.ceil(bh)))), C.col(P["band"]))
                bar.putalpha(_round_mask(9, bar.height, 4.5))
                C.paste_img(base, bar, 52, top, 1 - k_out)

        # ---- 제목 낱말: 찍힘(1.6→1배) → 위 제목 자리로 ----
        if intro:
            for i, o in enumerate(self.title):
                op = C.prog(T, o["t0"], o["t0"] + 0.12)
                if op <= 0:
                    continue
                st = 1.6 + (1 - 1.6) * C.ease_back(C.prog(T, o["t0"], o["t0"] + 0.24))
                mm = C.ease_in_out(C.prog(T, 0.82 + i * 0.05, 1.27 + i * 0.05))
                sc = 1 + (o["k"] - 1) * mm
                left = o["hx"] + (o["sx"] - o["hx"]) * mm + o["w"] * sc * (1 - st) / 2
                top = o["hy"] + (o["sy"] - o["hy"]) * mm + o["s"] * sc * (1 - st) / 2
                K = sc * st
                if mm >= 0.999 and abs(st - 1) < 1e-3:
                    C.paste(base, o["slot_sp"], o["sx"], o["sy"] + o["slot_bl"], op)
                    continue
                if mm > 0.001:   # 제목색 판 아래 · 흰 글자판 위 (시안의 span 순서)
                    C.paste(base, o["b_sp"].scaled(K), left, top + o["bl"] * K, op * mm)
                if mm < 0.999:
                    C.paste(base, o["a_sp"].scaled(K), left, top + o["bl"] * K, op * (1 - mm))

        # ---- 끝 화면 ----
        if T >= dur:
            self._draw_chunk(base, self.end_chunk, T, 0.0)
            for sp, bl, t_in, rise in self.end_lines:
                a = C.prog(T, dur + t_in, dur + t_in + 0.34)
                if a > 0:
                    C.paste(base, sp, 80, bl + (1 - C.ease_out(a)) * rise, a)
        return base
