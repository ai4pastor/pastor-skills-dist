"""쇼츠 형식 「말씀카드」 (시안 S3 말씀 카드) — 흐린 영상 배경 위 둥근 영상 카드와 접힌 구절 쪽지.

시작(0~1.4초): 흐린 영상 위에 제목이 크게 떠 있고, 영상 카드가 아래에서 떠오르는 동안 제목이 위 자리로 올라간다.
말하는 중: 낱말이 흐린 글자에서 진하게 차오른다 · 전환 문장에서 넓게→가깝게 한 번 컷 · 접힌 구절 쪽지(장절만).
핵심 문장: 영상 카드 아래쪽이 접혀 올라가 자리를 내주고, 이음 낱말(link_word)이 들리는 순간 구절 카드가 펼쳐진다.
  자막의 그 낱말이 호를 그리며 구절 속 빈자리로 건너가 앉고 밑줄·빛이 든다.
  이음 낱말을 못 찾으면(구절에 없거나 설교에서 안 들리면) 건너가기 없이 구절 카드가 빛나기만 한다.
끝(3초): 영상 카드가 사라지고 펼친 구절 카드가 가운데로 올라와 커진다 — 「이번 주 말씀」 · 설교 전체 보기.
"""
from __future__ import annotations

import math
import re

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from . import core as C

W, H = 1080, 1920
CARD_X, CARD_Y, CARD_W, CARD_H, CARD_R = 72, 392, 936, 826, 34   # 영상 카드 (아래 끝 1218)
ROOM = 110                       # 핵심 문장 때 영상 카드 아래쪽이 접혀 올라가는 높이
HEIGHT_RATIO = 0.6               # 원본 높이의 0.6 을 카드 높이로 — 1080p 원본이면 1.27배(가깝게 1.49배)
CAP_TOP, CAP_W, CAP_BOX = 1318, 770, 140
CAP_CY = CAP_TOP + CAP_BOX / 2
PILL_W, PILL_H, PILL_B, PILL_R = 400, 76, 1256, 18     # 접힌 구절 쪽지 (영상 카드 아래 끝에 걸침)
OPEN_W, OPEN_H, OPEN_B, OPEN_R = 720, 286, 1294, 30    # 펼친 구절 카드
OUTRO_CY, OUTRO_S = 730, 1.24
BG_BOX = (1300, 2140)            # 흐린 배경 영상 자리 (무대 -110,-110 에서)
BG_K = 4                         # 흐린 배경은 1/4 크기로 흐려 키운다
VERSE_TOP = 94                   # 구절 첫 줄 (카드 안 위에서)
INTRO_END = 1.4

PALETTES = [
    dict(name="자줏빛 밤", base="#1B1A2C",
         tint=[("rgba(17,15,30,.86)", 0), ("rgba(27,26,44,.56)", .28), ("rgba(27,26,44,.60)", .60),
               ("rgba(14,12,26,.92)", 1)],
         bsat=.85, bbri=.9, ink="#FFFFFF", ink2="rgba(255,255,255,.80)", dim="rgba(255,255,255,.50)", acc="#F2C46D",
         capsh=(0, 2, 7, "rgba(0,0,0,.35)"), titlesh=(0, 3, 9, "rgba(0,0,0,.35)"),
         card=("rgba(50,47,76,.97)", "rgba(37,35,59,.97)"), card_line="rgba(242,196,109,.38)",
         shadow="rgba(4,3,14,.55)", vline="rgba(255,255,255,.16)", veil="rgba(12,11,24,.55)",
         band="rgba(242,196,109,.16)", glow=(242, 196, 109), glow_a=.8),
    dict(name="새벽 하늘", base="#EDEAF2",
         tint=[("rgba(226,234,247,.88)", 0), ("rgba(237,236,246,.76)", .30), ("rgba(246,236,238,.76)", .62),
               ("rgba(251,233,220,.90)", 1)],
         bsat=.9, bbri=1.08, ink="#1A2140", ink2="rgba(26,33,64,.80)", dim="#5F6681", acc="#A8482B",
         capsh=None, titlesh=None,
         card=("rgba(255,255,255,.94)", "rgba(255,255,255,.94)"), card_line="rgba(168,72,43,.22)",
         shadow="rgba(70,60,100,.24)", vline="rgba(255,255,255,.7)", veil="rgba(246,242,246,.55)",
         band="rgba(247,178,128,.42)", glow=(240, 150, 100), glow_a=.5),
    dict(name="감람", base="#232B1C",
         tint=[("rgba(18,23,14,.88)", 0), ("rgba(33,41,26,.60)", .28), ("rgba(33,41,26,.64)", .60),
               ("rgba(15,19,12,.93)", 1)],
         bsat=.55, bbri=.9, ink="#F4F1E4", ink2="rgba(244,241,228,.80)", dim="rgba(244,241,228,.50)", acc="#CBDB86",
         capsh=(0, 2, 7, "rgba(0,0,0,.35)"), titlesh=(0, 3, 9, "rgba(0,0,0,.35)"),
         card=("rgba(54,65,42,.97)", "rgba(41,50,32,.97)"), card_line="rgba(203,219,134,.34)",
         shadow="rgba(5,8,3,.55)", vline="rgba(244,241,228,.16)", veil="rgba(14,18,11,.55)",
         band="rgba(203,219,134,.16)", glow=(203, 219, 134), glow_a=.7),
]


# ---------- 작은 도구 ----------
def _norm(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s or "")


def _tw(text: str, f, tr: float = 0.0) -> float:
    """CSS 처럼 글자마다 뒤에 자간을 더한 폭 (마지막 글자 뒤 자간까지)."""
    if not text:
        return 0.0
    if not tr:
        return f.getlength(text)
    return sum(f.getlength(c) for c in text) + tr * f.size * len(text)


def _draw_text(d, x, base, text, f, fill, tr=0.0):
    if not tr:
        d.text((x, base), text, font=f, fill=fill, anchor="ls")
        return
    for c in text:
        d.text((x, base), c, font=f, fill=fill, anchor="ls")
        x += f.getlength(c) + tr * f.size


def _alpha_mul(a: Image.Image, k: float) -> Image.Image:
    return a.point(lambda v: int(v * k + 0.5))


def _comp(cv: Image.Image, img: Image.Image, x: float, y: float, op: float = 1.0):
    """RGBA 그림 cv 위에 img 를 겹친다 (음수 자리도 된다)."""
    if op <= 0.003 or img is None:
        return
    if op < 0.997:
        img = C.with_opacity(img, op)
    x, y = int(round(x)), int(round(y))
    if x < 0 or y < 0:
        if -x >= img.width or -y >= img.height:
            return
        img = img.crop((max(0, -x), max(0, -y), img.width, img.height))
        x, y = max(0, x), max(0, y)
    if x >= cv.width or y >= cv.height:
        return
    cv.alpha_composite(img, (x, y))


def _shadow_under(img: Image.Image, shadow, k: float = 1.0) -> Image.Image:
    """글 그림 아래에 흐린 그림자(CSS text-shadow)를 깐다. shadow = (dx, dy, 흐림 σ, 색)."""
    if not shadow:
        return img
    dx, dy, sig, color = shadow
    c = C.col(color)
    a = img.getchannel("A")
    lay = Image.new("RGBA", img.size, c[:3] + (0,))
    sh = Image.new("RGBA", img.size, c[:3] + (0,))
    lay.putalpha(_alpha_mul(a, c[3] / 255))
    sh.paste(lay, (int(round(dx * k)), int(round(dy * k))))
    sh = sh.filter(ImageFilter.GaussianBlur(sig * k))
    sh.alpha_composite(img)
    return sh


def _block(lines, lh, shadow=None, k=1.0):
    """가운데 맞춘 여러 줄 글. lines = [[(글, 글꼴, 색, 자간), …], …].
    돌려줌 (RGBA, cx, cy) — 그림 안에서 글 덩어리(줄 상자들) 가운데."""
    widths = [sum(_tw(t, f, tr) for t, f, _, tr in ln) for ln in lines]
    mw = max(widths) if widths else 0
    pad = int(math.ceil((shadow[2] * 3 + abs(shadow[1])) * k)) + 8 if shadow else 8
    img = Image.new("RGBA", (int(math.ceil(mw)) + 2 * pad, int(math.ceil(lh * len(lines))) + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        x = pad + (mw - widths[i]) / 2
        top = pad + i * lh
        for t, f, fill, tr in ln:
            _draw_text(d, x, C.line_baseline(top, lh, f), t, f, C.col(fill), tr)
            x += _tw(t, f, tr)
    if shadow:
        img = _shadow_under(img, shadow, k)
    return img, pad + mw / 2, pad + lh * len(lines) / 2


def _split_many(toks, widths, space, max_w, max_lines):
    """core.split_lines 로 max_lines(≤3)줄까지, 그래도 안 들어가면 줄 수를 늘려 고르게(줄 끝 판단은 core.break_cost)."""
    if max_lines <= 3:
        return C.split_lines(toks, widths, space, max_w, max_lines)
    got = C.split_lines(toks, widths, space, max_w, 3)
    if got:
        return got
    n = len(toks)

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
            cost = best[i] + (max_w - w) ** 2 / 100 + (C.break_cost(toks[j - 1], toks[j]) if j < n else 0)
            if best[j] is None or cost < best[j]:
                best[j], back[j] = cost, i
    out, j = [], n
    while j > 0:
        out.append((back[j], j))
        j = back[j]
    return out[::-1]


# ---------- 둥근 사각형 (모서리 본을 늘여 빨리 만든다) ----------
_TPL: dict = {}


def _rr_template(r: float, bw: float):
    key = (round(r * 4) / 4, round(bw * 4) / 4)
    if key not in _TPL:
        c = int(math.ceil(r)) + 2
        n = 2 * c + 1
        S = 8
        big = Image.new("L", (n * S, n * S), 0)
        d = ImageDraw.Draw(big)
        d.rounded_rectangle([0, 0, n * S - 1, n * S - 1], radius=max(0.0, r * S), fill=255)
        fill = big.resize((n, n), Image.BOX)
        ring = None
        if bw > 0:
            d.rounded_rectangle([bw * S, bw * S, n * S - 1 - bw * S, n * S - 1 - bw * S],
                                radius=max(0.0, (r - bw) * S), fill=0)
            ring = big.resize((n, n), Image.BOX)
        _TPL[key] = (fill, ring, c)
    return _TPL[key]


def _stretch(t: Image.Image, c: int, w: int, h: int) -> Image.Image:
    n = 2 * c + 1
    if w < n or h < n:
        return t.resize((max(1, w), max(1, h)), Image.BILINEAR)
    out = Image.new("L", (w, h), t.getpixel((c, c)))
    out.paste(t.crop((0, 0, c, c)), (0, 0))
    out.paste(t.crop((c + 1, 0, n, c)), (w - c, 0))
    out.paste(t.crop((0, c + 1, c, n)), (0, h - c))
    out.paste(t.crop((c + 1, c + 1, n, n)), (w - c, h - c))
    out.paste(t.crop((c, 0, c + 1, c)).resize((w - 2 * c, c), Image.NEAREST), (c, 0))
    out.paste(t.crop((c, c + 1, c + 1, n)).resize((w - 2 * c, c), Image.NEAREST), (c, h - c))
    out.paste(t.crop((0, c, c, c + 1)).resize((c, h - 2 * c), Image.NEAREST), (0, c))
    out.paste(t.crop((c + 1, c, n, c + 1)).resize((c, h - 2 * c), Image.NEAREST), (w - c, c))
    return out


def rr_masks(w: int, h: int, r: float, bw: float = 0.0):
    """매끈한 둥근 사각형 채움 가림판(+ 테두리 bw 두께 가림판)."""
    fill, ring, c = _rr_template(min(r, min(w, h) / 2 - 1), bw)
    return _stretch(fill, c, w, h), (_stretch(ring, c, w, h) if ring is not None else None)


class Design:
    key, kind, size = "말씀카드", "shorts", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        self.dur = ctx.dur
        self._soft_cache: dict = {}
        self._body_cache: dict = {}
        self._mask_cache: dict = {}
        self._kc_cache: dict = {}
        self._k_cache: dict = {}      # 배율 k 마다 구절 카드 조각
        self._g_last = (None, None)
        self._final = None
        self._plan()
        self._prep_bg()
        self._prep_head()
        self._prep_verse()
        self._prep_outro()
        self._prep_fly()

    # ================= 준비 =================
    def _plan(self):
        """이음 낱말 찾기 · 장면 시각(구절 카드 펼침 t1 · 자리 내주기 · 내려앉기 · 컷)."""
        ctx, m = self.ctx, self.ctx.meta
        cues = ctx.cues
        verse = (m.get("verse") or "").strip()
        self.verse_toks = verse.split() if verse else []
        vn = [_norm(t) for t in self.verse_toks]
        cands = []
        lw = _norm(ctx.clip.get("link_word") or "")
        if lw:
            cands.append(lw)
        for ci in sorted(ctx.key_lines):
            cands += [_norm(w[0]) for w in cues[ci]["words"] if w[3]]
        cands += [_norm(h) for h in (ctx.clip.get("highlight") or [])]
        self.kw, self.kw_vi, self.events = None, -1, []
        for cnd in cands:
            if not cnd or not vn:
                continue
            vi = next((i for i, v in enumerate(vn) if v == cnd), -1)
            if vi < 0 and len(cnd) >= 2:
                vi = next((i for i, v in enumerate(vn) if cnd in v), -1)
            if vi < 0:
                continue
            evs = self._events(cnd)
            if evs:
                self.kw, self.kw_vi, self.events = cnd, vi, evs
                break
        ks = cues[min(ctx.key_lines)]["start"] if ctx.key_lines else None
        turn = cues[ctx.turn_line]["start"] if ctx.turn_line is not None else None
        if self.events:
            t1 = self.events[0][2]
        elif ks is not None:
            t1 = ks + 1.2
        elif turn is not None:
            t1 = turn + 1.2
        else:
            t1 = self.dur * 0.6
        self.t1 = C.clamp(t1, 1.6, max(1.6, self.dur - 0.9))
        ra = min(ks if ks is not None else self.t1 - .8, self.t1 - .8)
        self.room_a = max(INTRO_END, ra)
        self.room_b = self.room_a + .6
        self.land = self.t1 + .9
        self.cut = turn if turn is not None else ks    # 넓게 → 가깝게 한 번 컷

    def _events(self, cnd):
        """설교에서 이음 낱말이 들리는 때 [(줄, 낱말, 시각)] — 핵심 문장 먼저, 없으면 모든 줄."""
        cues, dur = self.ctx.cues, self.dur

        def hits(idxs):
            out = []
            for ci in idxs:
                for wi, w in enumerate(cues[ci]["words"]):
                    n = _norm(w[0])
                    if n and (n == cnd or (len(cnd) >= 2 and cnd in n)) and 1.5 <= w[1] <= dur - 1.0:
                        out.append((ci, wi, w[1]))
            return out

        return (hits(sorted(self.ctx.key_lines)) or hits(range(len(cues))))[:3]

    def _prep_bg(self):
        import numpy as np
        ctx, P = self.ctx, self.P
        self.bg_box = C.crop_box(ctx.src_w, ctx.src_h, BG_BOX[0], BG_BOX[1], ctx.focus, 1.0, 1.0, .5, .5, ctx.keep_in)
        sw, sh = round(BG_BOX[0] / BG_K), round(BG_BOX[1] / BG_K)
        self.bg_small = (sw, sh)
        self.bg_view = (110 / BG_K, 110 / BG_K, (110 + W) / BG_K, (110 + H) / BG_K)
        # 색 막 (CSS linear-gradient — 미리 곱한 알파로 섞기)
        ys = ((np.arange(sh, dtype=np.float32) + .5) * BG_K - 110) / H
        ys = np.clip(ys, 0, 1)
        stops = [(np.array(C.col(c), np.float32), p) for c, p in P["tint"]]
        pre = np.zeros((sh, 4), np.float32)
        for (c0, p0), (c1, p1) in zip(stops, stops[1:]):
            sel = (ys >= p0) & (ys <= p1)
            t = ((ys[sel] - p0) / max(1e-6, p1 - p0))[:, None]
            a0, a1 = c0[3] / 255, c1[3] / 255
            rgb = (c0[:3] * a0) * (1 - t) + (c1[:3] * a1) * t
            a = a0 * (1 - t) + a1 * t
            pre[sel, :3] = rgb / np.maximum(a, 1e-6)
            pre[sel, 3:] = a * 255
        rows = np.clip(pre, 0, 255).astype(np.uint8)
        self.tint_small = Image.fromarray(np.repeat(rows[:, None, :], sw, axis=1), "RGBA")
        self.veil_col = C.col(P["veil"])

    def _prep_head(self):
        P, m = self.P, self.ctx.meta
        # 라벨: 교회 ● 주일 말씀
        f = C.font("sans_sb", 27)
        tr = .16
        parts = [p for p in (m.get("church"), m.get("label_ko", "주일 말씀")) if p]
        self.label = None
        if parts:
            ws = [_tw(p, f, tr) for p in parts]
            tot = sum(ws) + (18 + 6 + 18) * (len(parts) - 1)
            pad = 6
            img = Image.new("RGBA", (int(math.ceil(tot)) + 2 * pad, 27 + 2 * pad + 8), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            base = C.line_baseline(pad, 27, f)
            xh = f.getbbox("x", anchor="ls")
            mid = base + (xh[1] + xh[3]) / 2 - 3   # vertical-align: middle; top: -3px
            x = pad
            dot = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
            ImageDraw.Draw(dot).ellipse([0, 0, 23, 23], fill=C.col(P["acc"]))
            dot = dot.resize((6, 6), Image.LANCZOS)
            for i, p in enumerate(parts):
                if i:
                    x += 18
                    img.alpha_composite(dot, (int(round(x)), int(round(mid - 3))))
                    x += 6 + 18
                _draw_text(d, x, base, p, f, C.col(P["ink2"]), tr)
                x += ws[i]
            self.label = (img, 540 - tot / 2 - pad, 132 - pad)
        # 훅 줄
        hook = m.get("hook") or ""
        self.hook = None
        if hook:
            hs = 34
            while hs > 26 and _tw(hook, C.font("batang_r", hs)) > 980:
                hs -= 2
            fh = C.font("batang_r", hs)
            toks = hook.split()
            lines = [(0, len(toks))]
            if _tw(hook, fh) > 980:
                lines = C.split_lines(toks, [_tw(t, fh) for t in toks], _tw(" ", fh), 980, 2) or lines
            img, cx, cy = _block([[(" ".join(toks[a:b]), fh, P["ink2"], 0)] for a, b in lines], hs * 1.3)
            self.hook = (img, 540 - cx, 290 + hs * 1.3 * len(lines) / 2 - cy)
        # 제목 (보통 크기 · 시작 화면용 1.36배)
        title = m.get("title") or ""
        self.title = self.title_big = None
        if title:
            ts = 80
            while ts > 56 and _tw(title, C.font("batang_b", ts), -.01) > 960:
                ts -= 2
            toks = title.split()
            lines, lh = [(0, len(toks))], 92
            if _tw(title, C.font("batang_b", ts), -.01) > 960:
                for ts in (54, 50, 46, 42):
                    ft = C.font("batang_b", ts)
                    got = C.split_lines(toks, [_tw(t, ft, -.01) for t in toks], _tw(" ", ft, -.01), 960, 2)
                    if got:
                        lines, lh = got, round(ts * 1.15)
                        break
                else:   # 띄어쓰기 없이 아주 긴 제목 — 한 줄로 화면 폭에 맞춘다
                    ts = max(24, int(42 * 960 / max(1.0, _tw(title, C.font("batang_b", 42), -.01))))
                    lines, lh = [(0, len(toks))], round(ts * 1.15)
            self.title_lines = [" ".join(toks[a:b]) for a, b in lines]
            self.title_ts, self.title_lh = ts, lh
            ft = C.font("batang_b", ts)
            tw = max(_tw(t, ft, -.01) for t in self.title_lines)
            # 시작 화면의 큰 제목은 1.36배 — 다만 화면 폭(1000) 안에서
            self.big = max(1.0, min(1.36, 1000 / max(1.0, tw)))
            self.title = self._title_img(1.0)
            self.title_big = self._title_img(self.big)

    def _title_img(self, k):
        P = self.P
        ft = C.font("batang_b", self.title_ts * k)
        return _block([[(t, ft, P["ink"], -.01)] for t in self.title_lines], self.title_lh * k, P["titlesh"], k)

    def _prep_verse(self):
        P, m = self.P, self.ctx.meta
        self.ref = m.get("verse_ref") or m.get("scripture") or ""
        toks = self.verse_toks
        self.has_verse = bool(toks)
        self.has_card = self.has_verse or bool(self.ref)
        self.opens = self.has_verse
        self.slot = None
        # 장절 줄 — 긴 장절은 글자를 줄이고 쪽지를 넓힌다
        self.ref_px = 27
        while self.ref and self.ref_px > 20 and _tw(self.ref, C.font("sans_b", self.ref_px), .06) > 820:
            self.ref_px -= 1
        ref_w = _tw(self.ref, C.font("sans_b", self.ref_px), .06) if self.ref else 0
        self.pill_w = max(PILL_W, int(round(ref_w + 58 + 64)))
        self.open_w, self.h_open = max(OPEN_W, self.pill_w + 40), OPEN_H
        self.out_s = OUTRO_S
        if not toks:
            self.out_s = min(OUTRO_S, 1000 / self.pill_w)
            return
        tr = -.005
        plan = None
        for size, nl, mw in ((52, 2, 600), (48, 2, 600), (44, 2, 600), (44, 3, 600), (40, 3, 600), (40, 3, 720),
                             (36, 4, 760), (32, 12, 760)):
            f = C.font("batang_b", size)
            widths = [_tw(t, f, tr) for t in toks]
            lines = _split_many(toks, widths, _tw(" ", f, tr), mw, nl)
            if lines:
                plan = (size, lines, mw)
                break
        if plan is None:
            plan = (32, [(0, len(toks))], 760)
        self.vs, self.v_lines, mw = plan
        self.v_lh = self.vs * 1.42
        self.open_w = max(self.open_w, mw + 120)
        self.h_open = max(OPEN_H, int(round(1.5 + VERSE_TOP + len(self.v_lines) * self.v_lh + 40)))
        # 끝 화면: 「이번 주 말씀」(~512) 과 「설교 전체 보기」(~940) 사이, 화면 폭 안에 들어가게
        self.out_s = min(OUTRO_S, 420 / self.h_open, 1000 / self.open_w)
        # 낱말 자리 (카드 가운데 기준 x, 줄 번호) — 배율 1 에서 재고, 다른 배율은 곱한다
        f = C.font("batang_b", self.vs)
        sp, q1, q2 = _tw(" ", f, tr), _tw("“", f, tr), _tw("”", f, tr)
        self.v_items = []      # (글, x0, 줄, 종류) 종류: q·w·slot
        nl = len(self.v_lines)
        for li, (a, b) in enumerate(self.v_lines):
            ws = [_tw(toks[i], f, tr) for i in range(a, b)]
            lw = sum(ws) + sp * (b - a - 1) + (q1 if li == 0 else 0) + (q2 if li == nl - 1 else 0)
            x = -lw / 2
            if li == 0:
                self.v_items.append(("“", x, li, "q"))
                x += q1
            for j, i in enumerate(range(a, b)):
                kind = "slot" if i == self.kw_vi else "w"
                self.v_items.append((toks[i], x, li, kind))
                if kind == "slot":
                    self.slot = dict(text=toks[i], x0=x, x1=x + ws[j], li=li)
                x += ws[j] + (sp if j < b - a - 1 else 0)
            if li == nl - 1:
                self.v_items.append(("”", x, li, "q"))

    def _prep_outro(self):
        P, m = self.P, self.ctx.meta
        # 「이번 주 말씀」
        f = C.font("sans_b", 30)
        tr = .3
        tw = _tw("이번 주 말씀", f, tr)
        tot = 54 + 22 + tw + 22 + 54
        img = Image.new("RGBA", (int(math.ceil(tot)) + 8, 30 + 8), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        _draw_text(d, 4 + 54 + 22, C.line_baseline(4, 30, f), "이번 주 말씀", f, C.col(P["acc"]), tr)
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dl = ImageDraw.Draw(lay)
        acc = C.col(P["acc"])
        for x in (4, 4 + tot - 54):
            dl.rectangle([x, 4 + 15 - 1, x + 53, 4 + 15], fill=acc[:3] + (153,))
        img.alpha_composite(lay)
        self.olabel = (img, 540 - tot / 2 - 4, 466 - 4)
        # 설교 전체 보기 · 설교 제목 · 본문·설교자 · 교회
        items = []
        y = 962
        f1 = C.font("sans_sb", 27)
        t1w = _tw("설교 전체 보기", f1, .24)
        img = Image.new("RGBA", (int(math.ceil(max(60, t1w))) + 8, int(1.5 + 26 + 27) + 8), (0, 0, 0, 0))
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).rectangle([img.width / 2 - 30, 4, img.width / 2 + 29, 5], fill=acc[:3] + (179,))
        img.alpha_composite(lay)
        _draw_text(ImageDraw.Draw(img), img.width / 2 - t1w / 2, C.line_baseline(4 + 27.5, 27, f1), "설교 전체 보기", f1,
                   C.col(P["ink2"]), .24)
        items.append((img, 540 - img.width / 2, y - 4))
        y += 1.5 + 26 + 27
        title = m.get("sermon_title") or m.get("title") or ""
        if title:
            y += 26
            hls = [_norm(h) for h in (self.ctx.clip.get("highlight") or []) if _norm(h)]
            toks = title.split()
            ts = 68
            while ts > 52 and _tw(title, C.font("batang_b", ts)) > 960:
                ts -= 2
            ft = C.font("batang_b", ts)
            lines = [(0, len(toks))]
            if _tw(title, ft) > 960:
                lines = C.split_lines(toks, [_tw(t, ft) for t in toks], _tw(" ", ft), 960, 3) or lines
            rows = []
            for a, b in lines:
                row = []
                for i in range(a, b):
                    n = _norm(toks[i])
                    em = any(n == h or (len(h) >= 2 and n.startswith(h)) for h in hls)
                    row.append((toks[i] + (" " if i < b - 1 else ""), ft, P["acc"] if em else P["ink"], 0))
                rows.append(row)
            lh = ts * 1.2
            img, cx, cy = _block(rows, lh, P["titlesh"])
            items.append((img, 540 - cx, y + lh * len(rows) / 2 - cy))
            y += lh * len(rows)
        who = " · ".join(p for p in (m.get("scripture"), m.get("preacher")) if p)
        if who:
            y += 24
            fs = 31
            while fs > 24 and _tw(who, C.font("sans_m", fs)) > 960:
                fs -= 1
            img, cx, cy = _block([[(who, C.font("sans_m", fs), P["ink2"], 0)]], fs * 1.4)
            items.append((img, 540 - cx, y + fs * 1.4 / 2 - cy))
            y += fs * 1.4
        church = m.get("church") or ""
        if church:
            y += 6
            img, cx, cy = _block([[(church, C.font("sans_sb", 29), P["ink2"], .04)]], 29 * 1.4)
            items.append((img, 540 - cx, y + 29 * 1.4 / 2 - cy))
        self.oitems = items

    def _prep_fly(self):
        """건너가는 낱말 — 출발점(자막 속 낱말 가운데)과 두 판(자막체·명조체)."""
        self.fly = None
        if not (self.events and self.slot):
            return
        ci, wi, _ = self.events[0]
        kc = self._make_kc(ci)
        x0, x1, top, bot, _ = kc.boxes[wi]
        self.fly_a = (540 - kc.w / 2 + (x0 + x1) / 2, CAP_CY - kc.text_h / 2 - kc.pad + (top + bot) / 2)
        P = self.P
        tok_a = self.ctx.cues[ci]["words"][wi][0]
        fa = C.font("sans_sb", kc.px)
        fb = C.font("batang_b", self.vs)
        sprites = []
        for t, f, lh, tr in ((tok_a, fa, kc.line_h, -.01), (self.slot["text"], fb, self.v_lh, -.005)):
            img, cx, cy = _block([[(t, f, P["acc"], tr)]], lh)
            pad = 40
            big = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
            big.alpha_composite(img, (pad, pad))
            a = big.getchannel("A")
            glows = [a.filter(ImageFilter.GaussianBlur(s)) for s in (5, 11)]
            sprites.append((big, glows, cx + pad, cy + pad))
        self.fly = sprites

    # ================= 조각 =================
    def _make_kc(self, i):
        kc = C.KaraokeCaption(self.ctx.cues[i]["words"], self.cap_style)
        sh = self.P["capsh"]
        if sh:   # CSS text-shadow 는 흐린 판(.b)에 — 글 전체 아래 흐린 그림자
            dx, dy, sig, color = sh
            c = C.col(color)
            lay = Image.new("RGBA", kc.full.size, c[:3] + (0,))
            lay.putalpha(_alpha_mul(kc.full.getchannel("A"), c[3] / 255))
            shd = Image.new("RGBA", kc.full.size, c[:3] + (0,))
            shd.paste(lay, (dx, dy))
            shd = shd.filter(ImageFilter.GaussianBlur(sig))
            shd.alpha_composite(kc.dim)
            kc.dim = shd
        return kc

    @property
    def cap_style(self):
        P = self.P
        return dict(key="sans_sb", sizes=[52, 48, 44, 40], line_ratio=1.32, max_w=CAP_W, tracking=-0.01,
                    dim=P["dim"], ink=P["ink"], accent=P["acc"], underline=4, ul_bottom=-2)

    def _kc(self, i):
        if i not in self._kc_cache:
            self._kc_cache = {k: v for k, v in self._kc_cache.items() if abs(k - i) <= 1}
            self._kc_cache[i] = self._make_kc(i)
        return self._kc_cache[i]

    def _soft(self, w, h, r, sigma, color):
        """흐린 둥근 사각형(CSS box-shadow) — 1/4 크기에서 흐려 키운다. 돌려줌 (RGBA, 여백)."""
        w, h, r, sigma = float(w), float(h), float(r), float(sigma)
        key = (int(round(w)), int(round(h)), int(round(r)), round(sigma, 1), color)
        if key not in self._soft_cache:
            if len(self._soft_cache) > 48:
                self._soft_cache.clear()
            w, h, r = key[:3]
            q = 4 if sigma >= 10 else 2 if sigma >= 4 else 1
            m = int(sigma * 3) + 4
            W2, H2 = w + 2 * m, h + 2 * m
            sm = Image.new("L", (int(math.ceil(W2 / q)), int(math.ceil(H2 / q))), 0)
            ImageDraw.Draw(sm).rounded_rectangle([m / q, m / q, (m + w) / q - 1, (m + h) / q - 1],
                                                 radius=max(0, r / q), fill=255)
            sm = sm.filter(ImageFilter.GaussianBlur(sigma / q))
            a = sm.resize((W2, H2), Image.BILINEAR) if q > 1 else sm
            c = C.col(color)
            img = Image.new("RGBA", (W2, H2), c[:3] + (0,))
            img.putalpha(_alpha_mul(a, c[3] / 255))
            self._soft_cache[key] = (img, m)
        return self._soft_cache[key]

    def _body(self, w, h, r, k):
        """구절 카드 몸 — 채움(위→아래 그라데이션) + 1.5px 테두리."""
        w, h = int(round(w)), int(round(h))
        key = (w, h, round(r, 1), k)
        if key not in self._body_cache:
            if len(self._body_cache) > 24:
                self._body_cache.clear()
            P = self.P
            fm, rm = rr_masks(w, h, r, 1.5 * k)
            top, bot = C.col(P["card"][0]), C.col(P["card"][1])
            if top == bot:
                body = Image.new("RGBA", (w, h), top)
            else:   # CSS linear-gradient(180deg, 위, 아래)
                import numpy as np
                t = np.linspace(0, 1, h, dtype=np.float32)[:, None]
                rows = (np.array(top, np.float32) * (1 - t) + np.array(bot, np.float32) * t).astype(np.uint8)
                body = Image.fromarray(np.repeat(rows[:, None, :], w, axis=1), "RGBA")
            body.putalpha(ImageChops.multiply(body.getchannel("A"), fm))
            lc = C.col(P["card_line"])
            line = Image.new("RGBA", (w, h), lc[:3] + (0,))
            line.putalpha(_alpha_mul(rm, lc[3] / 255))
            body.alpha_composite(line)
            self._body_cache[key] = body
        return self._body_cache[key]

    def _card_mask(self, h):
        """영상 카드 가림판(채움)과 테두리 색칠용 가림판 — 높이마다."""
        if h not in self._mask_cache:
            if len(self._mask_cache) > 8:
                self._mask_cache = {}
            fm, rm = rr_masks(CARD_W, h, CARD_R, 1.5)
            vl = C.col(self.P["vline"])
            self._mask_cache[h] = (fm, _alpha_mul(rm, vl[3] / 255), vl[:3])
        return self._mask_cache[h]

    def _kparts(self, k):
        """배율 k 의 구절 카드 조각 — 장절 줄 글, 구절 글(빈자리 뺀), 빈자리 낱말 판들."""
        if k in self._k_cache:
            return self._k_cache[k]
        P = self.P
        parts = {}
        # 장절 글
        fr = C.font("sans_b", self.ref_px * k)
        parts["ref"] = (_block([[(self.ref, fr, P["acc"], .06)]], 27 * k) if self.ref else None)
        parts["ref_w"] = _tw(self.ref, C.font("sans_b", self.ref_px), .06) if self.ref else 0
        # 십자 (16×22)
        S = 4
        cr = Image.new("RGBA", (int(math.ceil(16 * k * S)), int(math.ceil(22 * k * S))), (0, 0, 0, 0))
        dc = ImageDraw.Draw(cr)
        acc = C.col(P["acc"])
        dc.rounded_rectangle([6.75 * k * S, 0, 9.25 * k * S - 1, 22 * k * S - 1], radius=k * S, fill=acc)
        dc.rounded_rectangle([1 * k * S, 6 * k * S, 15 * k * S - 1, 8.5 * k * S - 1], radius=k * S, fill=acc)
        parts["cross"] = cr.resize((max(1, round(cr.width / S)), max(1, round(cr.height / S))), Image.LANCZOS)
        if self.has_verse:
            f = C.font("batang_b", self.vs * k)
            lh = self.v_lh * k
            nl = len(self.v_lines)
            wmax = self.open_w * k
            img = Image.new("RGBA", (int(wmax), int(math.ceil(lh * nl)) + 4), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            ink = C.col(P["ink"])
            qc = C.col(P["acc"])
            qc = qc[:3] + (int(qc[3] * .75),)
            for t, x, li, kind in self.v_items:
                if kind == "slot":
                    continue
                _draw_text(d, wmax / 2 + x * k, C.line_baseline(li * lh, lh, f), t, f, qc if kind == "q" else ink, -.005)
            parts["verse"] = img
            if self.slot:
                sl = self.slot
                wsl = (sl["x1"] - sl["x0"]) * k
                pad = int(30 * k)
                hh = int(math.ceil(lh)) + 2 * pad
                ww = int(math.ceil(wsl)) + 2 * pad
                base = C.line_baseline(pad, lh, f)
                kt = Image.new("RGBA", (ww, hh), (0, 0, 0, 0))
                _draw_text(ImageDraw.Draw(kt), pad, base, sl["text"], f, ink, -.005)
                kf = Image.new("RGBA", (ww, hh), (0, 0, 0, 0))
                _draw_text(ImageDraw.Draw(kf), pad, base, sl["text"], f, acc, -.005)
                a = kf.getchannel("A")
                glows = [(s, a.filter(ImageFilter.GaussianBlur(s * k))) for s in (3, 8, 13)]
                # 띠(.kb)와 밑줄(.ku) — 다 그은 판 (scaleX 로 늘인다)
                bw_, bh_ = int(round(wsl + 12 * k)), int(round(26 * k))
                bm, _ = rr_masks(max(4, bw_), max(4, bh_), 6 * k)
                bc = C.col(P["band"])
                band = Image.new("RGBA", bm.size, bc[:3] + (0,))
                band.putalpha(_alpha_mul(bm, bc[3] / 255))
                um, _ = rr_masks(max(4, int(round(wsl))), max(4, int(round(4 * k))), 2 * k)
                ul = Image.new("RGBA", um.size, acc[:3] + (0,))
                ul.putalpha(um)
                parts["slot"] = dict(kt=kt, kf=kf, glows=glows, pad=pad, band=band, ul=ul, lh=lh)
        self._k_cache[k] = parts
        return parts

    def _vref(self, cv, cx, cy, u, k):
        """장절 줄 — ─ ✝ 출애굽기 23:30 ─ (선은 펼칠 때 자란다)."""
        parts = self._kparts(k)
        P = self.P
        rlw = 34 * C.prog(u, .35, 1)
        tw = parts["ref_w"]
        tot = 2 * rlw + 14 * 3 + 16 + tw if self.ref else 2 * rlw + 14 * 2 + 16 - 14
        x = cx - tot * k / 2
        acc = C.col(P["acc"])
        if rlw * k >= 1:
            lay = Image.new("RGBA", (int(math.ceil(rlw * k)), max(1, int(round(1.5 * k)))), acc[:3] + (153,))
            _comp(cv, lay, x, cy - 0.75 * k)
            _comp(cv, lay, x + (tot - rlw) * k, cy - 0.75 * k)
        x += (rlw + 14) * k
        cr = parts["cross"]
        _comp(cv, cr, x, cy - cr.height / 2)
        x += (16 + 14) * k
        if parts["ref"]:
            img, icx, icy = parts["ref"]
            _comp(cv, img, x + tw * k / 2 - icx, cy - icy)

    def _u(self, T):
        return C.ease_in_out(C.prog(T, self.t1 + .02, self.t1 + .55)) if self.opens else 0.0

    def _vt(self, T):
        return C.ease_out(C.prog(T, self.t1 + .25, self.t1 + .6)) if self.opens else 0.0

    def _glow(self, T):
        g = 0.0
        if self.events:
            L = self.land
            g = C.ease_out(C.prog(T, L, L + .3)) * (1 - .7 * C.ease_in_out(C.prog(T, L + .35, L + 1.7)))
            for _, _, t in self.events[1:]:
                if T >= t + .25:
                    g = max(g, .3 + .7 * C.ease_out(C.prog(T, t + .25, t + .5)) *
                            (1 - C.ease_in_out(C.prog(T, t + .55, t + 1.6))))
        return max(g, .6 * C.ease_in_out(C.prog(T, self.dur + .5, self.dur + 1.3)))

    def _ring(self, T):
        t1 = self.t1
        return C.ease_out(C.prog(T, t1, t1 + .3)) * (1 - C.ease_in_out(C.prog(T, t1 + .5, t1 + 1.2)))

    # ================= 구절 카드 묶음 =================
    def _group_img(self, T, k):
        """뒤 종이 2장 + 구절 카드 + 그림자·빛 (배율 k). 돌려줌 (RGBA, ax, ay) — (ax, ay) = 카드 바닥 가운데."""
        u, vt = self._u(T), self._vt(T)
        g = self._glow(T)
        cg = max(self._ring(T), g * .55)
        if self.slot and self.events:
            landed = T >= self.land
            kt_op, kf_op = (1.0, 1.0) if landed else (.16, 0.0)
            ul = C.ease_in_out(C.prog(T, self.land + .02, self.land + .34))
        else:
            kt_op = kf_op = ul = 0.0
            if self.slot:
                kt_op = 1.0
        key = (k, round(u, 4), round(vt, 4), kt_op, kf_op, round(ul, 4), round(g, 3) if kf_op else 0, round(cg, 3))
        if self._g_last[0] == key:
            return self._g_last[1]
        w = C.lerp(self.pill_w, self.open_w, u) * k
        h = C.lerp(PILL_H, self.h_open, u) * k
        r = C.lerp(PILL_R, OPEN_R, u) * k
        M = int(round(100 * k))
        wi, hi = int(round(w)), int(round(h))
        cv = Image.new("RGBA", (wi + 2 * M, hi + 2 * M), (0, 0, 0, 0))
        # 뒤에 겹친 종이 2장 (접힌 동안만)
        if u < 1:
            for dw, dy, a in ((72, 22, .32), (36, 11, .6)):
                _comp(cv, self._body(w - dw * k, h, r, k), M + dw * k / 2, M + dy * k, a * (1 - u))
        # 빛(0 0 46cg) · 그림자(0 10~22 26~48)
        if cg > 0.004:
            gc = tuple(self.P["glow"]) + (255,)
            img, m = self._soft(w, h, r, 23 * k, gc)
            _comp(cv, img, M - m, M - m, .5 * cg)
        img, m = self._soft(w, h, r, (13 + 11 * u) * k, self.P["shadow"])
        _comp(cv, img, M - m, M - m + (10 + 12 * u) * k)
        # 몸 + 안쪽 (장절 줄 · 구절)
        body = self._body(w, h, r, k)
        inner = Image.new("RGBA", body.size, (0, 0, 0, 0))
        self._vref(inner, w / 2, (1.5 + C.lerp(38, 46, u)) * k, u, k)
        vy = (1.5 + VERSE_TOP + C.lerp(12, 0, vt)) * k
        if self.has_verse and vt > 0.003:
            parts = self._kparts(k)
            vimg = parts["verse"]
            _comp(inner, vimg, w / 2 - vimg.width / 2, vy, vt)
            if self.slot:
                self._draw_slot(inner, w / 2, vy, k, kt_op * vt, kf_op * vt, ul, g)
        if 0 < u < 1:   # 펼치는 동안은 카드 틀로 잘라 보인다
            fm, _ = rr_masks(wi, hi, r)
            inner.putalpha(ImageChops.multiply(inner.getchannel("A"), fm))
        body = body.copy()
        body.alpha_composite(inner)
        _comp(cv, body, M, M)
        out = (cv, M + w / 2, M + h)
        self._g_last = (key, out)
        return out

    def _draw_slot(self, cv, cx, vy, k, kt_op, kf_op, ul, g):
        """구절 속 이음 낱말 자리 — 띠 · 옅은 글(빈자리) · 빛 · 강조색 글 · 밑줄."""
        S = self._kparts(k)["slot"]
        sl = self.slot
        lh = S["lh"]
        x0 = cx + sl["x0"] * k
        top = vy + sl["li"] * lh
        pad = S["pad"]
        if ul > 0.003:
            b = S["band"]
            bw = max(1, int(round(b.width * ul)))
            _comp(cv, b.resize((bw, b.height), Image.BILINEAR), x0 - 6 * k, top + lh - 6 * k - b.height)
        _comp(cv, S["kt"], x0 - pad, top - pad, kt_op)
        if kf_op > 0.003 and g > 0.001:
            sig = (6 + 20 * g) / 2
            gl = S["glows"]
            if sig <= gl[0][0]:
                a = gl[0][1]
            elif sig >= gl[-1][0]:
                a = gl[-1][1]
            else:
                j = 0 if sig < gl[1][0] else 1
                t = (sig - gl[j][0]) / (gl[j + 1][0] - gl[j][0])
                a = Image.blend(gl[j][1], gl[j + 1][1], t)
            gc = tuple(self.P["glow"])
            lay = Image.new("RGBA", a.size, gc + (0,))
            lay.putalpha(_alpha_mul(a, self.P["glow_a"] * g * kf_op))
            _comp(cv, lay, x0 - pad, top - pad)
        _comp(cv, S["kf"], x0 - pad, top - pad, kf_op)
        if ul > 0.003:
            u_ = S["ul"]
            uw = max(1, int(round(u_.width * ul)))
            _comp(cv, u_.resize((uw, u_.height), Image.BILINEAR), x0, top + lh - 2 * k - u_.height)

    def _slot_center(self, T):
        """무대에서 구절 속 빈자리 가운데 (T 시각의 카드 크기·글 위치로)."""
        u, vt = self._u(T), self._vt(T)
        bottom = C.lerp(PILL_B, OPEN_B, u)
        top = bottom - C.lerp(PILL_H, self.h_open, u)
        sl = self.slot
        y = top + 1.5 + VERSE_TOP + C.lerp(12, 0, vt) + sl["li"] * self.v_lh + self.v_lh / 2
        return 540 + (sl["x0"] + sl["x1"]) / 2, y

    # ================= 그리기 =================
    def _bg(self, src, veil, card):
        """흐린 영상 배경 + 색 막 + 끝 화면 막 + 영상 카드 그림자 — 1/4 크기에서 한 뒤 키운다."""
        P = self.P
        sm = src.resize(self.bg_small, Image.BILINEAR, box=self.bg_box, reducing_gap=2.0)
        sm = sm.filter(ImageFilter.GaussianBlur(44 / BG_K))
        sm = ImageEnhance.Color(sm).enhance(P["bsat"])
        sm = ImageEnhance.Brightness(sm).enhance(P["bbri"]).convert("RGBA")
        sm.alpha_composite(self.tint_small)
        if veil > 0.003:
            vc = self.veil_col
            sm.alpha_composite(Image.new("RGBA", sm.size, vc[:3] + (int(vc[3] * veil),)))
        top, ch, op, s = card
        if op > 0.003:   # 영상 카드 그림자 (0 30px 64px)
            w, h = CARD_W * s / BG_K, ch * s / BG_K
            img, m = self._soft(w, h, CARD_R * s / BG_K, 32 * s / BG_K, P["shadow"])
            x = (CARD_X + CARD_W * (1 - s) / 2 + 110) / BG_K
            y = (top + ch * .3 * (1 - s) + 30 + 110) / BG_K
            _comp(sm, img, x - m, y - m, op)
        return sm.convert("RGB").resize((W, H), Image.BILINEAR, box=self.bg_view)

    def _video_card(self, base, src, T, vy, chh, vout):
        ctx, dur = self.ctx, self.dur
        if self.cut is None:
            zoom = 1 + .04 * C.prog(T, 1.3, dur)
        elif T < self.cut:
            zoom = 1 + .04 * C.prog(T, 1.3, self.cut)
        else:
            zoom = 1.13 + .04 * C.prog(T, self.cut, dur)
        x0, y0, x1, y1 = C.crop_box(ctx.src_w, ctx.src_h, CARD_W, CARD_H, ctx.focus, HEIGHT_RATIO, zoom, .5, .4,
                                    ctx.keep_in)
        vid = src.resize((CARD_W, chh), Image.BICUBIC, box=(x0, y0, x1, y0 + (y1 - y0) * chh / CARD_H))
        fm, rm, vl = self._card_mask(chh)
        vid.paste(vl, None, rm)
        if vout <= 0.001:
            base.paste(vid, (CARD_X, int(round(vy))), fm)
            return
        s = 1 - .04 * vout
        sw, sh = max(1, round(CARD_W * s)), max(1, round(chh * s))
        m2 = _alpha_mul(fm.resize((sw, sh), Image.BILINEAR), 1 - vout)
        base.paste(vid.resize((sw, sh), Image.BILINEAR), (int(round(CARD_X + CARD_W * (1 - s) / 2)),
                                                          int(round(vy + chh * .3 * (1 - s)))), m2)

    def _caption(self, base, T, off):
        ctx, dur = self.ctx, self.dur
        if T >= dur + .25:
            return
        i = ctx.last_started(T)
        if i < 0:
            return
        c = ctx.cues[i]
        enter = C.ease_out(C.prog(T, c["start"], c["start"] + .2))
        ex = C.prog(T, c["end"] + .35, c["end"] + .55)
        op = enter * (1 - ex) * C.ease_out(C.prog(T, .85, 1.25)) * (1 - C.prog(T, dur, dur + .25))
        if op <= 0.003:
            return
        kc = self._kc(i)
        y = CAP_CY + off - kc.text_h / 2 - kc.pad + C.lerp(14, 0, enter)
        C.paste_img(base, kc.image(T), 540 - kc.w / 2, y, op)

    def _draw_group(self, base, T, off):
        dur = self.dur
        o = C.ease_in_out(C.prog(T, dur + .1, dur + .95))
        u = self._u(T)
        bottom = C.lerp(PILL_B, OPEN_B, u) + off
        h = C.lerp(PILL_H, self.h_open, u)
        pill_in = C.ease_out(C.prog(T, .95, 1.4))
        if o <= 0:
            img, ax, ay = self._group_img(T, 1.0)
            C.paste_img(base, img, 540 - ax, bottom - ay, pill_in)
            return
        img, ax, ay = self._group_img(T, self.out_s)
        s = C.lerp(1, self.out_s, o)
        f = s / self.out_s
        if abs(f - 1) > 1e-3:
            img = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), Image.BICUBIC)
            ax, ay = ax * f, ay * f
        cy = bottom - h / 2
        tb = cy + s * h / 2 + (OUTRO_CY - cy) * o
        C.paste_img(base, img, 540 - ax, tb - ay, pill_in)

    def _draw_fly(self, base, T):
        if not self.fly:
            return
        a, b = self.t1 + .35, self.land
        if not (a < T < b):
            return
        fk = C.prog(T, a, b)
        A = self.fly_a
        B = self._slot_center(T)
        cy = (OPEN_B + CAP_TOP) / 2
        k = C.ease_in_out(fk)
        p0, p1, p2, p3 = (1 - k) ** 3, 3 * (1 - k) ** 2 * k, 3 * (1 - k) * k * k, k ** 3
        x = (p0 + p1) * A[0] + (p2 + p3) * B[0]
        y = p0 * A[1] + (p1 + p2) * cy + p3 * B[1]
        mix = C.ease_in_out(C.prog(fk, .25, .75))
        sn = math.sin(math.pi * k)
        sc = 1 + .06 * sn
        op = C.ease_out(C.prog(T, self.t1 + .35, self.t1 + .45))
        gc = tuple(self.P["glow"])
        for (img, glows, cx, cy2), sop in zip(self.fly, (1 - mix, mix)):
            if op * sop <= 0.003:
                continue
            ga = Image.blend(glows[0], glows[1], sn)
            lay = Image.new("RGBA", img.size, gc + (0,))
            lay.putalpha(_alpha_mul(ga, self.P["glow_a"] * .6))
            lay.alpha_composite(img)
            if abs(sc - 1) > 1e-3:
                lay = lay.resize((round(lay.width * sc), round(lay.height * sc)), Image.BICUBIC)
            C.paste_img(base, lay, x - cx * sc, y - cy2 * sc, op * sop)

    def _draw_outro(self, base, T):
        dur = self.dur
        ol = C.ease_out(C.prog(T, dur + .55, dur + 1.0))
        if self.has_card and ol > 0:
            img, x, y = self.olabel
            C.paste_img(base, img, x, y + C.lerp(16, 0, ol), ol)
        for i, (img, x, y) in enumerate(self.oitems):
            k = C.ease_out(C.prog(T, dur + .8 + .15 * i, dur + 1.25 + .15 * i))
            if k > 0:
                C.paste_img(base, img, x, y + C.lerp(18, 0, k), k)

    def frame(self, T: float, src: Image.Image) -> Image.Image:
        dur = self.dur
        settled = T >= dur + 1.75
        if settled and self._final is not None and self._final[0] is src:
            return self._final[1].copy()
        in1 = C.ease_out(C.prog(T, 0, .55))
        in2 = C.ease_in_out(C.prog(T, .55, 1.3))
        off = C.lerp(C.lerp(720, 430, in1), 0, in2)          # 시작 화면: 카드·자막이 아래에서 떠오름
        room = C.ease_in_out(C.prog(T, self.room_a, self.room_b)) if self.opens else 0.0
        vout = C.ease_in_out(C.prog(T, dur, dur + .6))
        chh = int(round(CARD_H - ROOM * room))
        vy = CARD_Y + off - 24 * vout
        veil = C.ease_in_out(C.prog(T, dur, dur + .9))
        base = self._bg(src, veil, (vy, chh, 1 - vout, 1 - .04 * vout))

        # 머리: 라벨 · 훅 줄 (제목은 맨 위에 따로)
        hd_out = 1 - C.ease_out(C.prog(T, dur, dur + .5))
        sub = C.ease_out(C.prog(T, .95, 1.4))
        for part in (self.label, self.hook):
            if part and sub * hd_out > 0:
                img, x, y = part
                C.paste_img(base, img, x, y + C.lerp(14, 0, sub), sub * hd_out)

        if vout < 1:
            self._video_card(base, src, T, vy, chh, vout)
        self._caption(base, T, off)
        if self.has_card:
            self._draw_group(base, T, off)

        # 제목 (시작: 크게 → 위 자리로)
        if self.title and hd_out > 0:
            if in2 >= 1:
                img, cx, cy = self.title
                C.paste_img(base, img, 540 - cx, 222 - cy, hd_out)
            else:
                s0 = C.lerp(self.big, self.big * 1.3 / 1.36, C.ease_out(C.prog(T, 0, .5)))
                sc = C.lerp(s0, 1, in2)
                img, cx, cy = self.title_big
                f = sc / self.big
                if abs(f - 1) > 1e-3:
                    img = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), Image.LANCZOS)
                C.paste_img(base, img, 540 - cx * f, 222 + C.lerp(378, 0, in2) - cy * f, hd_out)

        self._draw_fly(base, T)
        if T > dur:
            self._draw_outro(base, T)
        if settled:
            self._final = (src, base.copy())
        return base
