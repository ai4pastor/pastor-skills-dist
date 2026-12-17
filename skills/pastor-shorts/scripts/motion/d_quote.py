"""쇼츠 형식 「한문장」 (시안 S6 한 문장 장면) — 큰 둥근 영상 창과 단정한 자막, 핵심 문장에서 인용 장면.

시작(0~1.45초): 영상 아래쪽에 종이 카드(라벨·제목·부제)가 뜨고, 0.72초부터 카드가 걷히며 제목만 맨 위 머리 자리로 작아져 간다.
말하는 중: 큰 둥근 창(아주 천천히 당겨 찍고, 전환 문장에서 가깝게 컷) + 아래 자막 — 말한 낱말까지 먹색이 차오르고,
    강조 낱말은 강조색으로 차오르며 아래쪽에 형광펜 띠가 칠해진다.
핵심 문장(ctx.key_lines): 앞 줄 말이 끝나면 창이 0.7초 동안 위쪽 원으로 줄고(상자·반지름·원본 자르기를 프레임마다 보간),
    가운데에 그 문장이 큰 명조로 낱말마다 써진다. 바로 이어지는 둘째 핵심 문장은 첫 문장을 위로 밀며 아래에 쌓인다.
    마지막 핵심 문장이 끝나면 문장이 걷히고 원이 다시 큰 창으로 커진다.
끝(3초): 창이 작은 원(얼굴)으로 줄어 카드 위에 얹히고, 「오늘의 한 문장」이 줄마다 써진 뒤 설교 정보가 나타난다.
핵심 문장이 없으면 인용 장면 없이 평소 화면만, 끝 카드는 설교 정보만.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from . import core as C

W, H = 1080, 1920
# 창 상자 (x, y, w, h, 반지름)
BOX_N = (60.0, 270.0, 960.0, 980.0, 30.0)     # 평소 큰 창
BOX_Q = (390.0, 150.0, 300.0, 300.0, 150.0)   # 인용 장면 원
BOX_E = (425.0, 218.0, 230.0, 230.0, 115.0)   # 끝 카드 얼굴
# 원본 자르기 (창 안 얼굴 가로 자리, 세로 자리, 원본 높이에 대한 자르기 높이) — 시안은 1080 원본에서 724px·400px
CROP_N = (0.5, 0.35, 724 / 1080)
CROP_C = (0.5, 0.40, 400 / 1080)
INTRO_END = 1.45
TITLE_SIZE, TITLE_LH, HDR_K, HDR_Y, INTRO_Y = 100, 1.1, 0.58, 190, 1010
SUB_W, SUB_CY = 778, 1416
SUB_MAX = 690                                 # 자막 글자 폭 한도 — 시안의 「한글 13.6자」
Q_LEFT, Q_W = 150, 780
Q_SIZES = (92, 86, 80, 74, 68, 62, 56, 50)    # 인용 문장 글자 — 넉 줄을 넘거나 화면을 넘으면 줄인다
Q_PAGE_MAX_H = 880                            # 인용 장면 한 판(문장 두 개까지)의 높이 한도 — 이름표 아래부터 유튜브 덮개 위까지
E_SIZES = (72, 66, 60, 54, 48, 44)
E_TOP, E_QUOTE_MAX_H = 566, 600
NOTO_ASC, NOTO_DESC = 1.16, 0.29              # 시안 글꼴(Noto Serif KR) 줄 상자 — 나눔명조를 시안과 같은 높이에 앉힌다

PALETTES = [
    dict(name="양피지", bg1="#F6EFDF", bg2="#E6D9BD", ink="#2A231C", mute="rgba(42,35,28,.30)",
         mute2="rgba(42,35,28,.62)", acc="#A12E26", band="rgba(161,46,38,.13)", qband="rgba(161,46,38,.13)",
         glow="rgba(255,252,244,.95)", ring="rgba(161,46,38,.75)", shadow=(18, 50, "rgba(70,45,20,.25)"), star=0,
         card="#FCF8EE", cink="#2A231C", cmute="rgba(42,35,28,.70)", cacc="#A12E26", cband="rgba(161,46,38,.12)",
         cline="rgba(161,46,38,.30)", cline2="rgba(42,35,28,.35)", accent2="#A12E26"),
    dict(name="밤하늘", bg1="#15243F", bg2="#060C19", ink="#F6F2E8", mute="rgba(246,242,232,.30)",
         mute2="rgba(246,242,232,.62)", acc="#E8C77F", band="rgba(232,199,127,.17)", qband="rgba(232,199,127,.18)",
         glow="rgba(60,92,150,.42)", ring="rgba(232,199,127,.85)", shadow=(20, 60, "rgba(0,0,0,.6)"), star=1,
         card="#132340", cink="#F6F2E8", cmute="rgba(246,242,232,.72)", cacc="#E8C77F", cband="rgba(232,199,127,.17)",
         cline="rgba(232,199,127,.38)", cline2="rgba(232,199,127,.45)", accent2="#E8C77F"),
    dict(name="들꽃", bg1="#DCEDC0", bg2="#B6D592", ink="#17301B", mute="rgba(23,48,27,.32)",
         mute2="rgba(23,48,27,.66)", acc="#2F6A26", band="#FFF7DF", qband="#FFF7DF",
         glow="rgba(255,251,232,.75)", ring="rgba(255,247,223,1)", shadow=(18, 50, "rgba(40,70,20,.28)"), star=0,
         card="#FFFBEA", cink="#17301B", cmute="rgba(23,48,27,.72)", cacc="#2F6A26", cband="rgba(150,200,95,.38)",
         cline="rgba(47,106,38,.35)", cline2="rgba(47,106,38,.45)", accent2="#5E9A3E"),
]


# ---------- 작은 도구 (core 로 옮기면 좋을 것) ----------
def _sbase(top, lh, size):
    """시안 명조(Noto Serif KR) 줄 상자 안의 기준선 — 나눔명조 글자를 시안과 같은 높이에 앉힌다."""
    return top + (lh - (NOTO_ASC + NOTO_DESC) * size) / 2 + NOTO_ASC * size


def _normal_h(f):
    """CSS line-height: normal 의 줄 높이(글꼴 ascent+descent)."""
    a, d = f.getmetrics()
    return a + d


def _rrect(d, xy, r, **kw):
    """둥근 사각형 — 반지름이 짧은 변의 반이면 원(타원)으로."""
    x0, y0, x1, y1 = xy
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    if r < 0.5:
        d.rectangle(xy, **kw)
    elif r >= min(x1 - x0, y1 - y0) / 2 - 0.5:
        d.ellipse(xy, **kw)
    else:
        d.rounded_rectangle(xy, radius=r, **kw)


def _rmask(w, h, r, s=2):
    """매끈한 둥근 가림판 — s 배로 크게 그려 줄인다."""
    big = Image.new("L", (w * s, h * s), 0)
    _rrect(ImageDraw.Draw(big), [0, 0, w * s - 1, h * s - 1], r * s, fill=255)
    return big.resize((w, h), Image.LANCZOS if s > 2 else Image.BOX)


def _alpha(mask, a):
    if a >= 0.997:
        return mask
    return mask.point(lambda v: int(v * a + 0.5))


def _shadow(base, box, r, dy, blur, color, k=4):
    """CSS box-shadow(0 dy blur color) — 4분의 1 크기로 흐려 키운다(빠름)."""
    x, y, w, h = box
    rgb, a = C.col(color)[:3], C.col(color)[3] / 255
    if a <= 0.003 or w < 2 or h < 2:
        return
    sig = blur / 2
    pad = sig * 3
    sw, sh = int(math.ceil((w + 2 * pad) / k)), int(math.ceil((h + 2 * pad) / k))
    m = Image.new("L", (sw, sh), 0)
    _rrect(ImageDraw.Draw(m), [pad / k, pad / k, (pad + w) / k, (pad + h) / k], r / k, fill=int(255 * a))
    m = m.filter(ImageFilter.GaussianBlur(sig / k)).resize((sw * k, sh * k), Image.BILINEAR)
    x0, y0 = int(round(x - pad)), int(round(y + dy - pad))
    base.paste(rgb, (x0, y0, x0 + m.width, y0 + m.height), m)


def _band_img(w, h, r, color, s=3):
    """형광펜 띠 한 조각 (매끈한 둥근 모서리)."""
    w, h = max(2, int(round(w))), max(2, int(round(h)))
    m = _rmask(w, h, r, s)
    c = C.col(color)
    img = Image.new("RGBA", (w, h), c[:3] + (0,))
    img.putalpha(_alpha(m, c[3] / 255))
    return img


def _greedy(widths, space, max_w):
    lines, a, cur = [], 0, 0.0
    for i, w in enumerate(widths):
        if i > a and cur + space + w > max_w:
            lines.append((a, i))
            a, cur = i, w
        else:
            cur = w if i == a else cur + space + w
    lines.append((a, len(widths)))
    return lines


def _split_n(words, widths, space, max_w, n):
    """정확히 n 줄로 고르게 — core.split_lines(세 줄까지) 다음에 쓰는 넉 줄 나눔. 줄 끝·머리는 core.break_cost."""
    N = len(words)
    if N < n:
        return None
    pre = [0.0]
    for w in widths:
        pre.append(pre[-1] + w)

    def lw(a, b):
        return pre[b] - pre[a] + space * (b - a - 1)

    best = None

    def rec(start, k, acc, cost):
        nonlocal best
        if k == n - 1:
            w = lw(start, N)
            if w > max_w:
                return
            ws = [lw(a, b) for a, b in acc] + [w]
            c = cost + max(ws) - min(ws)
            if best is None or c < best[0]:
                best = (c, acc + [(start, N)])
            return
        for b in range(start + 1, N - (n - 1 - k) + 1):
            if lw(start, b) > max_w:
                break
            rec(b, k + 1, acc + [(start, b)], cost + C.break_cost(words[b - 1], words[b]))

    rec(0, 0, [], 0.0)
    return best[1] if best else None


def _fit_lines(text, key, sizes1, sizes2, max_w, tracking=0.0):
    """한 줄로 들어가는 가장 큰 글자 → 안 되면 두 줄(core 줄 나눔) → 그래도 안 되면 가장 작은 글자로 채워 넣기."""
    for s in sizes1:
        if C.text_w(text, C.font(key, s), tracking) <= max_w:
            return s, [text]
    toks = text.split()
    if len(toks) > 1:
        for s in sizes2:
            f = C.font(key, s)
            ws = [C.text_w(t, f, tracking) for t in toks]
            ln = C.split_lines(toks, ws, f.getlength(" ") + 2 * tracking * s, max_w, 2)
            if ln:
                return s, [" ".join(toks[a:b]) for a, b in ln]
        s = sizes2[-1]
        f = C.font(key, s)
        ws = [C.text_w(t, f, tracking) for t in toks]
        ln = _greedy(ws, f.getlength(" ") + 2 * tracking * s, max_w)
        return s, [" ".join(toks[a:b]) for a, b in ln]
    s = sizes1[-1]
    while s > 16 and C.text_w(text, C.font(key, s), tracking) > max_w:
        s -= 1
    return s, [text]


def _draw_text(d, x, base, t, f, fill, tr):
    C.KaraokeCaption._text(d, x, base, t, f, C.col(fill), tr)


def _text_block(lines, key, size, lh, fill, tracking=0.0, serif=False, pad=None):
    """가운데 맞춘 여러 줄 글자 그림. 돌려줌 (그림, 가운데 x, 가운데 y) — 가운데 = 줄 상자 묶음의 한가운데."""
    f = C.font(key, size)
    pad = int(size * 0.4) if pad is None else pad
    widths = [C.text_w(t, f, tracking) for t in lines]
    iw = int(math.ceil(max(widths) if widths else 1)) + 2 * pad
    ih = int(math.ceil(lh * len(lines))) + 2 * pad
    img = Image.new("RGBA", (iw, ih), C.col(fill)[:3] + (0,))
    d = ImageDraw.Draw(img)
    for i, (t, w) in enumerate(zip(lines, widths)):
        top = pad + i * lh
        base = _sbase(top, lh, size) if serif else C.line_baseline(top, lh, f)
        _draw_text(d, pad + (iw - 2 * pad - w) / 2, base, t, f, fill, tracking)
    return img, iw / 2, pad + lh * len(lines) / 2


def _orn(half, line_col, dia_col):
    """가운데 마름모 + 양옆 선 (시안 ORN) — 1080×40, 선은 y=20."""
    img = Image.new("RGBA", (W, 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lc = C.col(line_col)
    d.rectangle([540 - half, 19, 521, 20], fill=lc)
    d.rectangle([558, 19, 540 + half - 1, 20], fill=lc)
    dm = C.diamond(14, fill=dia_col)
    img.alpha_composite(dm, (int(round(540 - dm.width / 2)), int(round(20 - dm.height / 2))))
    return img


def _first_t(c):
    return c["words"][0][1] if c.get("words") else c["start"]


def _last_t(c):
    return c["words"][-1][2] if c.get("words") else c["end"]


# ---------- 자막 한 줄 (형광펜 띠) ----------
class _Caption:
    """흐린 판 위에 말한 만큼 찬 판을 덮는다. 강조 낱말은 강조색 + 글자 뒤 형광펜 띠(왼쪽부터 칠함)."""

    def __init__(self, words, P):
        self.words = words
        toks = [w[0] for w in words]
        tr = -0.015
        lines = None
        for px in (60, 56, 52, 48):
            f = C.font("sans_sb", px)
            widths = [C.text_w(t, f, tr) for t in toks]
            space = f.getlength(" ") + 2 * tr * px
            lines = C.split_lines(toks, widths, space, SUB_MAX, 2)
            if lines:
                break
        if not lines:
            lines = C.split_lines(toks, widths, space, SUB_MAX, 3) or _greedy(widths, space, SUB_W)
        # 띄어쓰기 없는 아주 긴 낱말 — 가장 넓은 줄이 자막 상자에 들어갈 때까지 글자를 줄인다
        while px > 24 and max(sum(widths[a:b]) + space * (b - a - 1) for a, b in lines) > SUB_W:
            px -= 2
            f = C.font("sans_sb", px)
            widths = [C.text_w(t, f, tr) for t in toks]
            space = f.getlength(" ") + 2 * tr * px
            lines = _greedy(widths, space, SUB_W)
        lh = px * 1.4
        pad = 16
        self.pad, self.lh, self.n = pad, lh, len(lines)
        self.w = SUB_W + 2 * pad
        self.h = int(math.ceil(lh * len(lines))) + 2 * pad
        self.dim = Image.new("RGBA", (self.w, self.h), C.col(P["mute"])[:3] + (0,))
        self.full = Image.new("RGBA", (self.w, self.h), C.col(P["ink"])[:3] + (0,))
        dd, df = ImageDraw.Draw(self.dim), ImageDraw.Draw(self.full)
        self.boxes, self.bands = [], []
        for li, (a, b) in enumerate(lines):
            top = pad + li * lh
            base = C.line_baseline(top, lh, f)
            lw = sum(widths[a:b]) + space * (b - a - 1)
            x = pad + (SUB_W - lw) / 2
            for i in range(a, b):
                hl = bool(words[i][3])
                _draw_text(dd, x, base, toks[i], f, P["mute"], tr)
                _draw_text(df, x, base, toks[i], f, P["acc"] if hl else P["ink"], tr)
                self.boxes.append((x, x + widths[i], top, top + lh))
                if hl:
                    self.bands.append((i, x - 7, top + 0.5 * lh, _band_img(widths[i] + 14, 0.44 * lh, 8, P["band"])))
                x += widths[i] + space
        self._done = None
        self.t_done = max([w[2] + 0.15 for w in words] + [w[2] for w in words]) if words else 0

    def image(self, T):
        if T >= self.t_done and self._done is not None:
            return self._done
        out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        for i, bx, by, img in self.bands:
            w = self.words[i]
            u = C.ease_out(C.prog(T, w[1], w[2] + 0.15))
            bw = int(round(img.width * u))
            if bw >= 1:
                out.alpha_composite(img if bw >= img.width else img.crop((0, 0, bw, img.height)),
                                    (int(round(bx)), int(round(by))))
        out.alpha_composite(self.dim)
        for w, (x0, x1, top, bot) in zip(self.words, self.boxes):
            p = C.prog(T, w[1], w[2])
            if p <= 0:
                continue
            l = max(0, int(x0 - 6))
            r = int(math.ceil(x0 + (x1 - x0) * p)) if p < 1 else int(math.ceil(x1 + 6))
            if r > l:
                t0 = max(0, int(top) - 6)
                out.alpha_composite(self.full.crop((l, t0, r, int(bot) + 6)), (l, t0))
        if T >= self.t_done:
            self._done = out
        return out


# ---------- 인용 문장 한 개 (장면: 낱말마다 써짐 · 끝 카드: 줄마다 써짐) ----------
class _Quote:
    PAD = 28

    def __init__(self, words, lines, size, lh, ink, acc, band, tracking=-0.03):
        f = C.font("serif_xb", size)
        sp = f.getlength(" ") + 2 * tracking * size
        pad = self.PAD
        self.n, self.lh = len(lines), lh
        self.w = Q_W + 2 * pad
        self.h = int(math.ceil(lh * len(lines))) + 2 * pad + 16
        self.items, self.lines = [], []
        b0, b1 = 0.56 * lh, 0.90 * lh
        boff = _sbase(0, lh, size)
        for li, (a, b) in enumerate(lines):
            ws = [C.text_w(words[i][0], f, tracking) for i in range(a, b)]
            lw = sum(ws) + sp * (b - a - 1)
            x = pad + (Q_W - lw) / 2
            top = pad + li * lh
            self.lines.append((x, lw, li))
            for k, i in enumerate(range(a, b)):
                w = words[i]
                hl = bool(w[3])
                spr = C.text_sprite(w[0], f, acc if hl else ink, tracking)
                band_img = _band_img(ws[k] + 14, b1 - b0, 8, band) if hl else None
                self.items.append(dict(x=x, w=ws[k], top=top, base=top + boff, spr=spr, band=band_img,
                                       by=top + b0, t0=w[1], t1=w[2], line=li))
                x += ws[k] + sp
        self.t_done_scene = max([it["t0"] - 0.04 + C.clamp(it["t1"] - it["t0"], 0.3, 0.65) for it in self.items] +
                                [it["t1"] + 0.4 for it in self.items if it["band"] is not None] + [0])
        self._full = None

    def _put(self, out, it, dy, clip_x=None, band_u=1.0):
        if it["band"] is not None and band_u > 0:
            img = it["band"]
            bw = img.width * band_u
            bx = it["x"] - 7
            if clip_x is not None:
                bw = min(bw, clip_x - bx)
            bw = int(round(bw))
            if bw >= 1:
                out.alpha_composite(img if bw >= img.width else img.crop((0, 0, bw, img.height)),
                                    (int(round(bx)), int(round(it["by"] + dy))))
        spr = it["spr"]
        img = spr.img
        if clip_x is not None and clip_x < it["x"] + it["w"]:
            cw = int(math.ceil(spr.ox + clip_x - it["x"]))
            if cw < 1:
                return
            img = img.crop((0, 0, min(cw, img.width), img.height))
        out.alpha_composite(img, (int(round(it["x"] - spr.ox)), int(round(it["base"] - spr.oy + dy))))

    def full(self):
        if self._full is None:
            out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            for it in self.items:
                self._put(out, it, 0)
            self._full = out
        return self._full

    def scene(self, T):
        """인용 장면 — 낱말마다 왼쪽부터 써지며 14px 아래에서 올라오고, 강조 낱말은 말이 끝나면 띠가 칠해진다."""
        if T >= self.t_done_scene:
            return self.full()
        out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        for it in self.items:
            d = C.clamp(it["t1"] - it["t0"], 0.3, 0.65)
            p = C.ease_out(C.prog(T, it["t0"] - 0.04, it["t0"] - 0.04 + d))
            if p <= 0:
                continue
            u = C.ease_in_out(C.prog(T, it["t1"] - 0.05, it["t1"] + 0.4)) if it["band"] is not None else 0
            self._put(out, it, (1 - p) * 14, None if p >= 1 else it["x"] + it["w"] * p, u)
        return out

    def card(self, T, t_first, li0, band_u):
        """끝 카드 — 줄마다 0.12초 간격으로 왼쪽부터 드러나고, 띠는 한꺼번에 칠해진다."""
        if T >= t_first + (li0 + self.n - 1) * 0.12 + 0.42 and band_u >= 1:
            return self.full()
        out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        reveal = {}
        for x, lw, li in self.lines:
            t0 = t_first + (li0 + li) * 0.12
            reveal[li] = x + lw * C.ease_out(C.prog(T, t0, t0 + 0.42))
        for it in self.items:
            clip = reveal[it["line"]]
            if clip <= it["x"]:
                continue
            self._put(out, it, 0, clip, band_u)
        return out


# ---------- 형식 ----------
class Design:
    key, kind, size = "한문장", "shorts", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        P, m, cues = self.P, ctx.meta, ctx.cues
        self.dur = dur = ctx.dur
        self.key_set = set(ctx.key_lines)
        # 가깝게 컷: 전환 문장 → 둘째 장 → 없으면 컷 없이 천천히만
        cut = cues[ctx.turn_line]["start"] if ctx.turn_line is not None else (
            ctx.chapters[1]["start"] if len(ctx.chapters) > 1 else None)
        self.cut = cut if cut and 0 < cut < dur else None

        # ---- 배경 · 별 · 둥근 빛 ----
        bg = C.vgradient((W, H), P["bg1"], P["bg2"])
        glow = self._glow_layer()
        stars = self._stars() if P["star"] else None
        b0 = bg.copy()
        if stars is not None:
            b0.alpha_composite(stars)
        b1 = bg.copy()
        b1.alpha_composite(glow)
        if stars is not None:
            b1.alpha_composite(stars)
        self.bg, self.bg_glow = b0.convert("RGB"), b1.convert("RGB")

        # ---- 가림판 · 고리 (자주 쓰는 모양은 미리) ----
        self._masks, self._rings = {}, {}
        for bx in (BOX_N, BOX_Q, BOX_E):
            self._mask(int(bx[2]), int(bx[3]), bx[4], keep=True)
        self.ring_col = C.col(P["ring"])

        # ---- 머리 · 시작 카드 ----
        self._build_header()
        self.horn = self._horn()

        # ---- 인용 장면 계획 ----
        self.q_lines = {}
        self.runs = self._plan_quotes()
        self.key_from = {i: r["qin_a"] for r in self.runs for pg in r["pages"] for i in pg["cues"]}
        self.name = None
        if m.get("preacher"):
            s = 30
            while s > 20 and C.text_w(m["preacher"], C.font("sans_m", s), 0.14) > 900:
                s -= 1
            f = C.font("sans_m", s)
            self.name = (C.text_sprite(m["preacher"], f, P["mute2"], tracking=0.14), 0.14 * s, 476 + f.getmetrics()[0])
        self.qorn = _orn(70, P["cline2"], P["accent2"])

        # ---- 끝 화면 ----
        self._build_end()

        # ---- 시작이 끝난 뒤 평소 바탕 (배경 + 창 그림자 + 머리) ----
        st = self.bg.copy()
        self._win_shadow(st, BOX_N)
        self._header(st, 1.0)
        self.steady = st
        self._cap_cache = {}
        self._final = None
        # 끝 화면이 다 그려진 시각 — 카드 줄이 많으면(줄마다 0.12초씩) 더 늦다
        n_end = sum(qb.n for qb, _ in self.end_q)
        self.final_t = dur + max(1.5, 0.55 + max(0, n_end - 1) * 0.12 + 0.42 + 0.02)

    # ---------- 미리 그리기 ----------
    def _glow_layer(self):
        import numpy as np
        c = C.col(self.P["glow"])
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
        dd = np.sqrt(((xs - 540) / 700) ** 2 + ((ys - 1010) / 620) ** 2)
        a = np.clip(1 - dd / 0.72, 0, 1) * (c[3] * 0.95)
        arr = np.empty((H, W, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = c[0], c[1], c[2]
        arr[..., 3] = a.astype(np.uint8)
        return Image.fromarray(arr, "RGBA")

    @staticmethod
    def _stars():
        """시안과 같은 씨앗의 별 70개."""
        layer = Image.new("RGBA", (W, H), (255, 255, 255, 0))
        seed = 7

        def rnd():
            nonlocal seed
            seed = (seed * 9301 + 49297) % 233280
            return seed / 233280

        for _ in range(70):
            r = 1.5 + rnd() * 2.6
            x, y = rnd() * W, rnd() * H
            op = 0.25 + rnd() * 0.6
            s = 4
            n = int(math.ceil(r)) + 3
            big = Image.new("L", (n * s, n * s), 0)
            fx, fy = x - int(x), y - int(y)
            ImageDraw.Draw(big).ellipse([(1 + fx) * s, (1 + fy) * s, (1 + fx + r) * s, (1 + fy + r) * s],
                                        fill=int(255 * op))
            mk = big.resize((n, n), Image.LANCZOS)
            layer.paste((255, 255, 255, 255), (int(x) - 1, int(y) - 1, int(x) - 1 + n, int(y) - 1 + n), mk)
        return layer

    def _build_header(self):
        P, m = self.P, self.ctx.meta
        title = (m.get("title") or "").strip()
        self.title_big = self.title_hdr = None
        hh = 0.0
        if title:
            size, lines = _fit_lines(title, "serif_xb", range(TITLE_SIZE, 63, -4), range(80, 47, -4), 800, -0.025)
            lh = size * TITLE_LH
            hh = lh * len(lines) / 2
            # 크게(시작 카드)는 1.04배로 그려 두고 줄여 쓰고, 머리 자리는 제 크기로 따로 그린다
            self.title_big = _text_block(lines, "serif_xb", size * 1.04, lh * 1.04, P["ink"], -0.025, serif=True)
            self.title_hdr = _text_block(lines, "serif_xb", size * HDR_K, lh * HDR_K, P["ink"], -0.025, serif=True)
        self.title_hh = hh
        # 라벨(말씀 · 본문) · 부제
        lab = " · ".join(p for p in ((m.get("label_ko") or "주일 말씀"), m.get("scripture")) if p)
        s, _ = _fit_lines(lab, "sans_sb", range(30, 21, -1), (22,), 820, 0.16)
        f = C.font("sans_sb", s)
        self.ilab = (C.text_sprite(lab, f, P["cacc"], tracking=0.16), 0.16 * s, f.getmetrics()[0])
        self.ihook = None
        hook_extra = -46.0
        if m.get("hook"):
            s, lines = _fit_lines(m["hook"], "sans_m", range(38, 27, -2), range(34, 25, -2), 820, -0.01)
            f = C.font("sans_m", s)
            nh = _normal_h(f)
            self.ihook = _text_block(lines, "sans_m", s, nh, P["cmute"], -0.01, pad=10)
            hook_extra = max(0, nh * len(lines) - 46)
        # 시작 카드: 시안 (100, 820, 880, 380) → 머리 자리 (250, 138, 580, 104). 제목·부제가 길면 키우고, 없으면 줄인다
        ha = 380 + (2 * hh - 110) + hook_extra
        hb = 104 + max(0.0, 2 * hh - 110) * HDR_K
        self.card_a = (100, INTRO_Y - ha / 2, 880, ha)
        self.card_b = (250, HDR_Y - hb / 2, 580, hb)

    def _horn(self):
        if self.title_hdr is None:
            return None
        P = self.P
        s = 3
        img = Image.new("RGBA", (W * s, 48 * s), C.col(P["cline2"])[:3] + (0,))
        d = ImageDraw.Draw(img)
        lc, ac = C.col(P["cline2"]), C.col(P["accent2"])
        d.rectangle([150 * s, 23 * s, 262 * s - 1, 25 * s - 1], fill=lc)
        d.rectangle([818 * s, 23 * s, 930 * s - 1, 25 * s - 1], fill=lc)
        for cx in (276, 804):
            d.ellipse([(cx - 4) * s, 20 * s, (cx + 4) * s, 28 * s], fill=ac)
        return img.resize((W, 48), Image.LANCZOS)

    def _fit_page(self, idxs):
        """한 판(핵심 문장 한두 개) 글자 크기 — 문장마다 석 줄(안 되면 넉 줄) 안, 판 높이 한도 안의 가장 큰 크기."""
        cues = self.ctx.cues

        def split(i, s):
            toks = [w[0] for w in cues[i]["words"]]
            if not toks:
                return [(0, 0)], [], 0.0
            f = C.font("serif_xb", s)
            ws = [C.text_w(t, f, -0.03) for t in toks]
            sp = f.getlength(" ") - 0.06 * s
            return (C.split_lines(toks, ws, sp, Q_W, 3) or _split_n(toks, ws, sp, Q_W, 4), ws, sp)

        for s in Q_SIZES:
            lh, gap = s * 134 / 92, 58 * s / 92
            res = [split(i, s) for i in idxs]
            if all(r[0] for r in res):
                tot = sum(len(r[0]) for r in res) * lh + gap * (len(idxs) - 1)
                if tot <= Q_PAGE_MAX_H:
                    return s, [r[0] for r in res]
        # 아주 긴 문장: 글자를 더 줄여 가며 차례로 채운다 (가장 넓은 줄이 폭 안 · 판 높이 한도 안)
        for s in range(Q_SIZES[-1] - 2, 23, -2):
            lh, gap = s * 134 / 92, 58 * s / 92
            out = []
            for i in idxs:
                r = split(i, s)
                out.append((r[0] or _greedy(r[1], r[2], Q_W), r[1], r[2]))
            wide = max((sum(ws[a:b]) + sp * (b - a - 1) for ln, ws, sp in out for a, b in ln if b > a), default=0)
            tot = sum(len(o[0]) for o in out) * lh + gap * (len(idxs) - 1)
            if wide <= Q_W and tot <= Q_PAGE_MAX_H:
                break
        return s, [o[0] for o in out]

    def _plan_quotes(self):
        """핵심 문장 구간 — 붙어 있는 핵심 문장은 한 장면(두 문장씩 한 판). 시각은 모두 낱말 시간에서 계산."""
        cues, P = self.ctx.cues, self.P
        runs = []
        for i in sorted(self.key_set):
            if runs and i == runs[-1][-1] + 1:
                runs[-1].append(i)
            else:
                runs.append([i])
        plans = []
        prev_end = INTRO_END - 0.1
        for run in runs:
            a = _first_t(cues[run[0]]) - 0.45                      # 앞 줄 말이 끝나면 들어감
            if run[0] > 0:
                a = max(a, _last_t(cues[run[0] - 1]) + 0.02)
            a = max(a, prev_end + 0.1)                             # 시작 화면·앞 장면과 겹치지 않게
            qa = max(_last_t(cues[run[-1]]) + 0.15, a + 1.0)       # 마지막 문장 끝 + 잠깐 머묾
            pages = []
            for k in range(0, len(run), 2):
                idxs = run[k:k + 2]
                s, lines = self._fit_page(idxs)
                lh, gap = s * 134 / 92, 58 * s / 92
                blocks = []
                for i, ln in zip(idxs, lines):
                    self.q_lines[i] = ln
                    blocks.append(_Quote(cues[i]["words"], ln, s, lh, P["ink"], P["acc"], P["qband"]))
                t_in = a if k == 0 else max(_first_t(cues[idxs[0]]) - 0.5, pages[-1]["t_in"] + 0.6)
                pg = dict(blocks=blocks, lh=lh, gap=gap, t_in=t_in, k=k, cues=idxs)
                if len(idxs) > 1:
                    w0 = _first_t(cues[idxs[1]])
                    pg["stk"] = (w0 - 0.5, w0 - 0.04)                # 첫 문장이 위로 올라가며 자리를 냄
                pages.append(pg)
            for j, pg in enumerate(pages):
                pg["t_end"] = pages[j + 1]["t_in"] if j + 1 < len(pages) else qa
            plans.append(dict(qin_a=a, qin_b=a + 0.7, qout_a=qa, qout_b=qa + 0.75, pages=pages))
            prev_end = qa + 0.75
        return plans

    def _build_end(self):
        P, cues = self.P, self.ctx.cues
        keys = sorted(self.key_set)[:2]                           # 「오늘의 한 문장」은 처음 두 문장까지
        self.end_q = []
        if keys:
            for es in E_SIZES + tuple(range(E_SIZES[-1] - 2, 19, -2)):
                lh = es * 102 / 72
                f = C.font("serif_xb", es)
                ok = True
                for i in keys:
                    toks = [w[0] for w in cues[i]["words"]]
                    for a, b in self.q_lines[i]:
                        w = sum(C.text_w(t, f, -0.03) for t in toks[a:b]) + (f.getlength(" ") - 0.06 * es) * (b - a - 1)
                        ok = ok and w <= Q_W
                tot = sum(len(self.q_lines[i]) for i in keys) * lh + 28 * len(keys)
                if ok and tot <= E_QUOTE_MAX_H:
                    break
            y = E_TOP
            for i in keys:
                qb = _Quote(cues[i]["words"], self.q_lines[i], es, lh, P["cink"], P["cacc"], P["cband"])
                self.end_q.append((qb, y))
                y += qb.n * lh + 28
            s = 30
            f = C.font("sans_sb", s)
            self.elab = (C.text_sprite("오늘의 한 문장", f, P["cacc"], tracking=0.3), 0.3 * s, 494 + f.getmetrics()[0])
        else:
            y = 500
            self.elab = None
        self.eorn = _orn(110, P["cline2"], P["accent2"])
        self.eorn_y = y + 14
        self.info_y = y + 72
        self.info = self._info_block()
        card_h = self.info_y + self.info_h + 58 - 400
        self.card_img, self.card_m = self._card_img(912, card_h)
        disc = Image.new("RGBA", (274, 274), C.col(P["card"])[:3] + (0,))
        disc.putalpha(_rmask(274, 274, 137, 4))
        self.disc = disc

    def _info_block(self):
        """설교 전체 보기 · 「제목」 · 본문 · 설교자 · 교회 (빠진 것은 건너뜀)."""
        P, m = self.P, self.ctx.meta
        parts = []  # (그림, 위 여백, 글자 간격) — 그림마다 둘레 8px 여백
        f = C.font("sans_sb", 28)
        parts.append((_text_block(["설교 전체 보기"], "sans_sb", 28, _normal_h(f), P["cacc"], 0.2, pad=8)[0], 0, 0.2 * 28))
        title = (m.get("sermon_title") or m.get("title") or "").strip()
        if title:
            t = f"「{title}」"
            s, lines = _fit_lines(t, "serif_xb", range(52, 35, -2), range(44, 29, -2), 780, -0.02)
            parts.append((_text_block(lines, "serif_xb", s, (NOTO_ASC + NOTO_DESC) * s, P["cink"], -0.02, serif=True,
                                      pad=8)[0], 14, 0))
        gap = 20
        for line in (m.get("scripture"), " · ".join(p for p in (m.get("preacher"), m.get("church")) if p)):
            if not line:
                continue
            s, lines = _fit_lines(line, "sans_m", range(30, 21, -1), range(26, 19, -1), 780, 0.01)
            f = C.font("sans_m", s)
            parts.append((_text_block(lines, "sans_m", s, _normal_h(f), P["cmute"], 0.01, pad=8)[0], gap, 0.01 * s))
            gap = 8
        hgt = sum(img.height - 16 + mt for img, mt, _ in parts)
        out = Image.new("RGBA", (W, int(math.ceil(hgt)) + 16), (0, 0, 0, 0))
        y = 8
        for img, mt, ls in parts:
            y += mt
            out.alpha_composite(img, (int(round(540 - (img.width + ls) / 2)), int(round(y - 8))))
            y += img.height - 16
        self.info_h = hgt
        return out

    def _card_img(self, cw, ch):
        """끝 카드 판 — 그림자(0 26px 70px) · 둥근 판 · 안쪽 가는 테."""
        P = self.P
        mg = 120
        img = Image.new("RGBA", (cw + 2 * mg, int(math.ceil(ch)) + 2 * mg), (0, 0, 0, 0))
        sh = Image.new("RGB", img.size, (0, 0, 0))
        mk = Image.new("L", img.size, 0)
        _shadow_l(mk, (mg, mg, cw, ch), 34, 26, 70, 0.22)
        img.paste((0, 0, 0, 255), (0, 0) + img.size, mk)
        img.putalpha(mk)
        s = 2
        w2, h2 = cw * s, int(math.ceil(ch * s))
        big = Image.new("RGBA", (w2, h2), C.col(P["card"])[:3] + (0,))
        mb = Image.new("L", (w2, h2), 0)
        _rrect(ImageDraw.Draw(mb), [0, 0, w2 - 1, h2 - 1], 34 * s, fill=255)
        big.putalpha(mb)
        line = Image.new("L", (w2, h2), 0)
        _rrect(ImageDraw.Draw(line), [18 * s, 18 * s, w2 - 1 - 18 * s, h2 - 1 - 18 * s], 22 * s, outline=255,
               width=int(round(1.5 * s)))
        lc = C.col(P["cline"])
        lay = Image.new("RGBA", (w2, h2), lc[:3] + (0,))
        lay.putalpha(_alpha(line, lc[3] / 255))
        big.alpha_composite(lay)
        card = big.resize((cw, int(math.ceil(ch))), Image.LANCZOS)
        img.alpha_composite(card, (mg, mg))
        return img, mg

    # ---------- 도구 ----------
    def _mask(self, w, h, r, keep=False):
        key = (w, h, round(r * 2) / 2)
        mk = self._masks.get(key)
        if mk is None:
            mk = _rmask(w, h, r, 4 if keep else 2)
            if keep or len(self._masks) < 24:
                self._masks[key] = mk
        return mk

    def _win_shadow(self, base, box):
        dy, blur, color = self.P["shadow"]
        _shadow(base, box[:4], box[4], dy, blur, color)

    def _ring(self, base, box, op):
        if op <= 0.003:
            return
        x, y, w, h, r = box
        bx, by = int(round(x - 12)), int(round(y - 12))
        bw, bh = int(round(x + w + 12)) - bx, int(round(y + h + 12)) - by
        key = (bw, bh, round((r + 12) * 2) / 2)
        mk = self._rings.get(key)
        if mk is None:
            s = 3
            big = Image.new("L", (bw * s, bh * s), 0)
            _rrect(ImageDraw.Draw(big), [0, 0, bw * s - 1, bh * s - 1], (r + 12) * s, outline=255, width=3 * s)
            mk = big.resize((bw, bh), Image.LANCZOS)
            if len(self._rings) < 24:
                self._rings[key] = mk
        base.paste(self.ring_col[:3], (bx, by, bx + bw, by + bh), _alpha(mk, self.ring_col[3] / 255 * op))

    def _zoom(self, t):
        dur, cut = self.dur, self.cut
        if cut is None:
            return 1 + 0.04 * C.prog(t, 0, dur)
        return 1 + 0.04 * C.prog(t, 0, cut) if t < cut else 1.2 + 0.03 * C.prog(t, cut, dur)

    def _box_crop(self, T, q, e):
        z = self._zoom(min(T, self.dur))
        cn = (CROP_N[0], CROP_N[1], CROP_N[2] / z)
        box = tuple(C.lerp(a, b, q) for a, b in zip(BOX_N, BOX_Q))
        crop = tuple(C.lerp(a, b, q) for a, b in zip(cn, CROP_C))
        if e > 0:
            box = tuple(C.lerp(a, b, e) for a, b in zip(box, BOX_E))
            crop = tuple(C.lerp(a, b, e) for a, b in zip(crop, CROP_C))
        return box, crop

    def _window(self, base, src, box, crop, sat, dim):
        ctx = self.ctx
        x, y, w, h, r = box
        bx, by = int(round(x)), int(round(y))
        bw, bh = max(2, int(round(x + w)) - bx), max(2, int(round(y + h)) - by)
        ax, ay, hr = crop
        cb = C.crop_box(ctx.src_w, ctx.src_h, bw, bh, ctx.focus, hr, 1.0, ax, ay, ctx.keep_in)
        vid = C.crop_resize(src, cb, (bw, bh))
        if sat < 0.999:
            vid = ImageEnhance.Color(vid).enhance(sat)
        if dim > 0.003:
            vid = ImageEnhance.Brightness(vid).enhance(1 - dim)
        base.paste(vid, (bx, by), self._mask(bw, bh, r))

    def _scene(self, T):
        """창이 원으로 줄어든 정도 q · 머리 제목이 비켜 준 정도 · 고리 투명도."""
        q = hide = ring = 0.0
        for r in self.runs:
            qi = C.ease_in_out(C.prog(T, r["qin_a"], r["qin_b"]))
            if qi <= 0:
                continue
            qo = C.ease_in_out(C.prog(T, r["qout_a"], r["qout_b"]))
            q = max(q, qi * (1 - qo))
            hide = max(hide, C.clamp(qi * 2.4, 0, 1) * (1 - C.prog(T, r["qout_b"] - 0.25, r["qout_b"] + 0.1)))
            ring = max(ring, C.prog(T, r["qin_b"] - 0.12, r["qin_b"] + 0.12) * (1 - C.prog(T, r["qout_a"], r["qout_a"] + 0.12)))
        return q, hide, ring

    # ---------- 그리기 ----------
    def _header(self, base, op, T=99.0):
        if self.title_hdr is None or op <= 0.003:
            return
        img, cx, cy = self.title_hdr
        C.paste_img(base, img, 540 - cx, HDR_Y - cy, op)
        hop = C.prog(T, 1.1, 1.45) * op
        if self.horn is not None:
            C.paste_img(base, self.horn, 0, 166, hop)

    def _intro(self, base, T, hdr):
        P = self.P
        pop = C.ease_out(C.prog(T, 0, 0.35))
        fly = C.ease_in_out(C.prog(T, 0.72, 1.3))
        sc = 1.035 - 0.035 * pop
        cy = C.lerp(INTRO_Y, HDR_Y, fly)
        s = C.lerp(1, HDR_K, fly) * sc
        # 종이 카드 (상자 보간 + 처음 0.35초 살짝 커졌다 제자리)
        op = 1 - C.prog(T, 1.12, 1.38)
        if op > 0.003:
            x, y, w, h = (C.lerp(a, b, fly) for a, b in zip(self.card_a, self.card_b))
            cxx, cyy = x + w / 2, y + h / 2
            w, h = w * sc, h * sc
            x, y = cxx - w / 2, cyy - h / 2
            sa = 0.28 * (1 - fly) * op
            if sa > 0.004:
                _shadow(base, (x, y, w, h), 26 * sc, 22 * sc, 60 * sc, (0, 0, 0, int(255 * sa)))
            k = 2
            iw, ih = max(4, int(round(w))), max(4, int(round(h)))
            big = Image.new("L", (iw * k, ih * k), 0)
            _rrect(ImageDraw.Draw(big), [0, 0, iw * k - 1, ih * k - 1], 26 * sc * k, fill=255)
            ln = Image.new("L", (iw * k, ih * k), 0)
            ins = 14 * sc * k
            _rrect(ImageDraw.Draw(ln), [ins, ins, iw * k - 1 - ins, ih * k - 1 - ins], 16 * sc * k, outline=255,
                   width=max(1, int(round(1.5 * sc * k))))
            body, line = big.resize((iw, ih), Image.BOX), ln.resize((iw, ih), Image.BOX)
            px, py = int(round(x)), int(round(y))
            base.paste(C.col(P["card"])[:3], (px, py, px + iw, py + ih), _alpha(body, op))
            lc = C.col(P["cline"])
            base.paste(lc[:3], (px, py, px + iw, py + ih), _alpha(line, lc[3] / 255 * op))
        # 라벨 · 부제 (0.66~0.9초에 사라짐)
        side = 1 - C.prog(T, 0.66, 0.9)
        if side > 0:
            hh = self.title_hh
            sp, ls, asc = self.ilab
            top = cy - (hh + 63) * s - 20
            C.paste(base, sp, 540 - (sp.w + ls) / 2, top + asc, side)
            if self.ihook is not None:
                img, hx, hy = self.ihook
                top = cy + (hh + 37) * s - 22
                C.paste_img(base, img, 540 - hx, top - 10, side)
        # 제목: 크게 → 머리 자리로 작아짐
        if self.title_big is not None and hdr > 0:
            if fly >= 1 and pop >= 1:
                self._header(base, hdr, T)
                return
            img, tcx, tcy = self.title_big
            k = s / 1.04
            im = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
            C.paste_img(base, im, 540 - tcx * k, cy - tcy * k, hdr)
            if self.horn is not None:
                C.paste_img(base, self.horn, 0, 166, C.prog(T, 1.1, 1.45) * hdr)

    def _caption(self, base, T, q, end_fade):
        ctx = self.ctx
        i, cue = ctx.cue_at(T)
        if cue is None or not cue.get("words"):
            return
        # 핵심 문장 줄은 인용 장면이 대신 보여 준다 — 장면이 시작되기 전에 말한 부분만 평소 자막으로(장면이 열리면 걷힘)
        kf = 1 - C.prog(T, self.key_from[i], self.key_from[i] + 0.25) if i in self.key_from else 1.0
        a = 1.0 if cue["start"] <= 0.01 else C.ease_out(C.prog(T, cue["start"], cue["start"] + 0.16))
        op = a * (1 - C.clamp(q * 1.7, 0, 1)) * (1 - end_fade) * kf
        if op <= 0.003:
            return
        if i not in self._cap_cache:
            self._cap_cache = {k: v for k, v in self._cap_cache.items() if abs(k - i) <= 1}
            self._cap_cache[i] = _Caption(cue["words"], self.P)
        cap = self._cap_cache[i]
        top = SUB_CY - cap.n * cap.lh / 2 + (1 - a) * 12
        C.paste_img(base, cap.image(T), 540 - cap.w / 2, top - cap.pad, op)

    def _quotes(self, base, T, end_fade):
        for r in self.runs:
            if not (r["qin_a"] - 0.01 < T < r["qout_b"] + 0.01):
                continue
            nv0 = C.prog(T, r["qin_b"] - 0.2, r["qin_b"] + 0.2) * (1 - end_fade)
            last_qx = C.ease_out(C.prog(T, r["qout_a"], r["qout_a"] + 0.32))
            if self.name is not None and nv0 * (1 - last_qx) > 0.003:
                sp, ls, bl = self.name
                C.paste(base, sp, 540 - (sp.w + ls) / 2, bl, nv0 * (1 - last_qx))
            for pg in r["pages"]:
                if not (pg["t_in"] - 0.01 < T < pg["t_end"] + 0.33):
                    continue
                qx = C.ease_out(C.prog(T, pg["t_end"], pg["t_end"] + 0.32))
                fade_in = (C.ease_out(C.prog(T, r["qin_a"] + 0.15, r["qin_a"] + 0.45)) if pg["k"] == 0
                           else C.prog(T, pg["t_in"], pg["t_in"] + 0.3))
                qv = (1 - qx) * (1 - end_fade) * fade_in
                if qv <= 0.003:
                    continue
                bl, lh, gap = pg["blocks"], pg["lh"], pg["gap"]
                n0 = bl[0].n
                solo = 1000 - n0 * lh / 2
                tops = [solo]
                if len(bl) > 1:
                    stack = 1040 - ((n0 + bl[1].n) * lh + gap) / 2
                    stk = C.ease_in_out(C.prog(T, *pg["stk"]))
                    tops = [C.lerp(solo, stack, stk), stack + n0 * lh + gap]
                C.paste_img(base, self.qorn, 0, tops[0] - 78 - 24 * qx, nv0 * (1 - qx) * 0.9 * fade_in)
                for qb, top in zip(bl, tops):
                    C.paste_img(base, qb.scene(T), Q_LEFT - qb.PAD, top - qb.PAD - 24 * qx, qv)

    def _end_under(self, base, T):
        """끝 카드 판 · 얼굴 받침 원 (창 아래)."""
        dur = self.dur
        cA = C.ease_out(C.prog(T, dur + 0.2, dur + 0.65))
        if cA > 0.003:
            C.paste_img(base, self.card_img, 84 - self.card_m, 400 - self.card_m + (1 - cA) * 40, cA)
        dk = C.prog(T, dur + 0.4, dur + 0.7)
        if dk > 0.003:
            C.paste_img(base, self.disc, 403, 196, dk)

    def _end_text(self, base, T):
        dur = self.dur
        ty = (1 - C.ease_out(C.prog(T, dur + 0.2, dur + 0.65))) * 40
        lab = C.prog(T, dur + 0.45, dur + 0.75)
        if self.elab is not None and lab > 0.003:
            sp, ls, bl = self.elab
            C.paste(base, sp, 540 - (sp.w + ls) / 2, bl + ty, lab)
        u = C.ease_in_out(C.prog(T, dur + 1.05, dur + 1.4))
        li = 0
        for qb, top in self.end_q:
            if T >= dur + 0.55 + li * 0.12:
                C.paste_img(base, qb.card(T, dur + 0.55, li, u), Q_LEFT - qb.PAD, top - qb.PAD + ty)
            li += qb.n
        inf = C.ease_out(C.prog(T, dur + 1.05, dur + 1.45))
        if inf > 0.003:
            C.paste_img(base, self.eorn, 0, self.eorn_y + ty, inf)
            C.paste_img(base, self.info, 0, self.info_y - 8 + ty + (1 - inf) * 16, inf)

    def _compose(self, T, src, with_window=True):
        dur = self.dur
        q, hide, ring = self._scene(T)
        e = C.ease_in_out(C.prog(T, dur, dur + 0.6))
        end_fade = C.prog(T, dur - 0.05, dur + 0.3)
        g = max(q, e)
        hdr = (1 - hide) * (1 - end_fade)
        intro = T < INTRO_END
        steady = not intro and g <= 0 and hdr >= 0.999
        if steady:
            base = self.steady.copy()
        else:
            base = self.bg.copy() if g <= 0 else self.bg_glow.copy() if g >= 0.999 else Image.blend(self.bg, self.bg_glow, g)
            if T > dur + 0.2:
                self._end_under(base, T)
        box, crop = self._box_crop(T, q, e)
        if not steady:
            self._win_shadow(base, box)
        if with_window:
            self._window(base, src, box, crop, 1 - 0.22 * g, 0.3 * (1 - C.prog(T, 0.7, 1.3)))
        self._ring(base, box, max(ring, C.prog(T, dur + 0.45, dur + 0.75)))
        if intro:
            self._intro(base, T, hdr)
        elif not steady:
            self._header(base, hdr)
        self._caption(base, T, q, end_fade)
        if self.runs:
            self._quotes(base, T, end_fade)
        if T > dur + 0.4:
            self._end_text(base, T)
        return base

    def frame(self, T: float, src: Image.Image) -> Image.Image:
        if T >= self.final_t:
            # 끝 화면이 다 그려진 뒤로는 창 말고는 바뀌지 않는다 — 한 번 그려 두고 창만 얹는다
            if self._final is None:
                self._final = self._compose(self.final_t, src, with_window=False)
            base = self._final.copy()
            box, crop = self._box_crop(T, 0.0, 1.0)
            self._window(base, src, box, crop, 0.78, 0)
            return base
        return self._compose(T, src)


def _shadow_l(mask, box, r, dy, blur, a, k=4):
    """그림자 투명도만(L) 그리기 — 미리 그리는 카드용."""
    x, y, w, h = box
    sig = blur / 2
    pad = sig * 3
    sw, sh = int(math.ceil((w + 2 * pad) / k)), int(math.ceil((h + 2 * pad) / k))
    m = Image.new("L", (sw, sh), 0)
    _rrect(ImageDraw.Draw(m), [pad / k, pad / k, (pad + w) / k, (pad + h) / k], r / k, fill=int(255 * a))
    m = m.filter(ImageFilter.GaussianBlur(sig / k)).resize((sw * k, sh * k), Image.BILINEAR)
    mask.paste(m, (int(round(x - pad)), int(round(y + dy - pad))))
