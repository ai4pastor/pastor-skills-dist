"""롱폼 형식 「방송」 (시안 L1 방송형) — 화면 가득 설교자, 아래 두 줄 방송 자막.

시작(0~5초): 큰 제목이 처음부터 떠 있다가 1초에 위로 사라지고, 1.25초부터 왼쪽 아래 제목 띠
  (설교 제목·본문 / 설교자·교회)가 왼→오른으로 쓸려 들어와 4.2~4.8초에 거꾸로 쓸려 나간다.
말하는 중: 아래 두 줄 판(이어지는 두 줄을 한 판에) — 말한 낱말까지 밝게 차오르고, 강조 낱말은 강조색 + 밑줄.
  장이 시작하면 넓게(1.35배), 3~6줄마다 넓게↔가깝게(1.72배), 핵심·전환 문장 앞에서 가깝게. 한 컷 안 1.00→1.04.
  옆 화면(ctx.keep_in 밖)은 흐린 영상으로 덮고 색을 살짝 입힌다(keep_in 이 없으면 덮지 않는다).
핵심 문장: 한 줄짜리 판으로 글자가 커지고(60px) 판 위쪽에 강조색 줄이 왼→오른으로 그어진다.
장 바뀜: 흐린 자리에 장 카드(번호·줄·장 제목·장 위치 막대)가 0.45초에 들어와 2.5초에 사라진다.
끝(20초): 0~0.9초 마지막 장면이 멈추며 흐려지고 어두워짐 → 0.6~1.8초 왼쪽 글이 차례로 →
  동영상 2칸·구독 원은 빈 틀(유튜브 최종 화면 요소 자리) → 2~19초 배경만 1.00→1.03 → 19~20초 어둡게 닫힘.

빠르게(10분 = 14,400장): 영상은 「선명한 칸 · 흐린 칸 · 둘이 섞이는 칸」으로 나눠 필요한 칸만 키운다.
흐린 영상은 원본을 1/4 로 줄여 흐리고·색 입힌 뒤 그 칸만 키운다. 글·판·카드는 모두 미리 그려 둔다.
"""
from __future__ import annotations

import bisect
import re

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from . import core as C

W, H = 1920, 1080
# ---- 컷 (1080p 원본 기준 확대 — 낮은 화질이면 1.8배 한도 안에서 줄인다) ----
WIDE_Z, CLOSE_Z = 1.35, 1.72
FACE_Y = {"w": .35, "c": .27}
PUSH = .04                        # 한 컷 안에서 천천히 당기기 1.00→1.04
CUT_MIN_LINES, CUT_MAX_LINES, CUT_MIN_SEC = 3, 6, 9.0
# ---- 옆 화면 덮개 (원본 px, 1080p 기준) — keep_in 가장자리 안쪽 160px 에서 흐려지기 시작, 바깥 10px 에서 다 흐림 ----
BLUR_IN, BLUR_OUT = 160, 10
TINT_A_AT, TINT_B_AT = 70, 780    # 색 막: keep_in 가장자리 바깥 70px 에서 tintA, 780px 에서 tintB
BLUR_SIGMA = 24                   # 흐림 (원본 px)
BLUR_SAT = .8
SMALL_H = 270                     # 흐린 영상은 이 높이 근처로 줄여서
# ---- 자막 ----
CAP_FONT = "sans_b"
SERIF = "serif_xb"                # 시안 Noto Serif KR 700 → 나눔명조 ExtraBold (Bold 는 시안보다 가늘다)
CAP_BOTTOM = 912                  # 아래 판 아래 끝 (유튜브 재생 막대 y>940 위)
CAP_MAX_W = 1560
CAP_SIZES, KEY_SIZES, TINY_SIZES = [52, 48, 44], [60, 56, 52], [40, 36]
CAP_LR, CAP_TR = 1.38, -.01
CAP_GAP, CAP_R = 8, 10
PLATE = {False: (30, 5, 9), True: (40, 9, 12)}    # (좌우, 위, 아래) 여백
# ---- 시작 ----
HOOK_CX, HOOK_CY = 1250, 378
BAND_X, BAND_Y = 96, 566
# ---- 장 카드 ----
CARD_X, CARD_Y, CARD_W, CARD_R = 1136, 286, 640, 6
CARD_PAD = (42, 54, 40)           # 위, 좌우, 아래
CARD_BOTTOM_MAX = 700             # 카드 아래 끝이 자막(733~) 위에 머물게
CHAP_HOLD = 2.5
CARD_M = 110                      # 카드 그림 여백 (그림자)
# ---- 끝 화면 ----
SLOT_X, SLOT_W, SLOT_H, SLOT_YS, SLOT_R = 1184, 640, 360, (150, 540), 12
SUB_X, SUB_Y, SUB_D = 96, 660, 180
END_TTL_MAX = 1040

PALETTES = [
    dict(name="남색 금박", mode="밤",
         plate="rgba(10,19,40,.82)", ink="#F8F4EA", dim="rgba(248,244,234,.56)", hl="#E2BD72", acc="#D4AF6A",
         tintA="rgba(11,21,44,.40)", tintB="rgba(11,21,44,.66)", bb=.78,
         hookVeil="rgba(6,12,26,.50)", hookInk="#F8F4EA",
         bandBg="rgba(12,22,46,.93)", bandInk="#F8F4EA", bandSub="#D4AF6A", band2Bg="#D4AF6A", band2Ink="#0F1B33",
         card="rgba(12,22,46,.92)", cardInk="#F8F4EA", cardShadow="rgba(0,0,0,.35)", segOff="rgba(248,244,234,.22)",
         veil="rgba(9,17,36,.82)", endInk="#F8F4EA", endSub="rgba(248,244,234,.80)",
         frame="rgba(248,244,234,.30)", frameFill="rgba(248,244,234,.04)"),
    dict(name="한지 먹", mode="낮",
         plate="rgba(246,241,231,.94)", ink="#1C1A17", dim="rgba(28,26,23,.64)", hl="#8A4F12", acc="#8A4F12",
         tintA="rgba(244,239,229,.36)", tintB="rgba(244,239,229,.56)", bb=.86,
         hookVeil="rgba(28,26,23,.44)", hookInk="#F6F1E7",
         bandBg="rgba(246,241,231,.97)", bandInk="#1C1A17", bandSub="#8A4F12", band2Bg="#1C1A17", band2Ink="#F6F1E7",
         card="rgba(246,241,231,.96)", cardInk="#1C1A17", cardShadow="rgba(40,30,20,.22)", segOff="rgba(28,26,23,.16)",
         veil="rgba(243,238,228,.88)", endInk="#1C1A17", endSub="rgba(28,26,23,.76)",
         frame="rgba(28,26,23,.28)", frameFill="rgba(28,26,23,.035)"),
    dict(name="숯 주홍", mode="밤",
         plate="rgba(21,20,19,.84)", ink="#F4F1EB", dim="rgba(244,241,235,.56)", hl="#F06A3B", acc="#EC6233",
         tintA="rgba(20,19,18,.42)", tintB="rgba(20,19,18,.68)", bb=.72,
         hookVeil="rgba(12,11,10,.50)", hookInk="#F4F1EB",
         bandBg="rgba(24,23,22,.94)", bandInk="#F4F1EB", bandSub="#F06A3B", band2Bg="#C4431C", band2Ink="#FFF8F2",
         card="rgba(24,23,22,.93)", cardInk="#F4F1EB", cardShadow="rgba(0,0,0,.4)", segOff="rgba(244,241,235,.20)",
         veil="rgba(18,17,16,.84)", endInk="#F4F1EB", endSub="rgba(244,241,235,.78)",
         frame="rgba(244,241,235,.28)", frameFill="rgba(244,241,235,.04)"),
]


# ---------- 작은 도구 ----------
def _s(v) -> str:
    return (v or "").strip() if isinstance(v, str) else ""


def _draw_text(d, x, base, text, f, fill, tr=0.0):
    C.KaraokeCaption._text(d, x, base, text, f, C.col(fill), tr)


def _bar(img, x0, y0, x1, y1, fill):
    """[x0, x1) × [y0, y1] 칠하기 — 1픽셀보다 좁으면 건너뛴다(줄이 막 그어지기 시작할 때)."""
    if x1 - x0 >= 1:
        ImageDraw.Draw(img).rectangle([x0, y0, x1 - 1, y1], fill=fill)


def _rr(w, h, r, fill, outline=None, width=0.0, scale=3) -> Image.Image:
    """매끈한 둥근 사각형 RGBA (테두리 선택) — 크게 그려 줄인다."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    big = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius=r * scale, fill=C.col(fill),
                        outline=C.col(outline) if outline else None,
                        width=max(1, int(round(width * scale))) if outline else 0)
    return big.resize((w, h), Image.LANCZOS)


def _ellipse(dmt, fill, outline, width, scale=3) -> Image.Image:
    n = int(round(dmt))
    big = Image.new("RGBA", (n * scale, n * scale), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse([0, 0, n * scale - 1, n * scale - 1], fill=C.col(fill), outline=C.col(outline),
                                width=max(1, int(round(width * scale))))
    return big.resize((n, n), Image.LANCZOS)


def _solid_rr(w, h, r, color) -> Image.Image:
    """한 색 둥근 판 (반투명 색이면 알파까지)."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    c = C.col(color)
    img = Image.new("RGBA", (w, h), c[:3] + (0,))
    m = C.rounded_mask(w, h, r)
    img.putalpha(m if c[3] == 255 else m.point(lambda v: v * c[3] // 255))
    return img


def _fit_lines(text, key, sizes, max_w, tr=0.0, max_lines=2, start_lines=1):
    """글을 max_w 안에 — 한 줄 큰 글자부터, 안 되면 두 줄(… max_lines). 돌려줌 (글꼴, [줄 글, …]).
    줄 끝·줄 머리는 core.split_lines(break_cost) 규칙."""
    toks = text.split()
    if not toks:
        return C.font(key, sizes[0]), []
    for nl in range(start_lines, max_lines + 1):
        for px in sizes:
            f = C.font(key, px)
            widths = [C.text_w(t, f, tr) for t in toks]
            sp = f.getlength(" ") + tr * px
            got = C.split_lines(toks, widths, sp, max_w, nl) if nl <= 3 else None
            if got and len(got) <= nl:
                return f, [" ".join(toks[a:b]) for a, b in got]
    f = C.font(key, sizes[-1])
    widths = [C.text_w(t, f, tr) for t in toks]
    got = C.split_lines(toks, widths, f.getlength(" "), max_w, 3) or [(0, len(toks))]
    return f, [" ".join(toks[a:b]) for a, b in got]


def _words(c) -> list:
    """줄의 낱말 시간 — 없으면 줄 시간을 글자 수로 나눠 만든다."""
    ws = [w for w in (c.get("words") or []) if w and w[0]]
    if ws:
        return ws
    toks = [t for t in str(c.get("text", "")).split() if t]
    if not toks:
        return []
    s, e = float(c.get("start", 0)), float(c.get("end", 0))
    tot = sum(len(t) for t in toks) or 1
    out, acc = [], 0
    for t in toks:
        a = s + (e - s) * acc / tot
        acc += len(t)
        out.append([t, a, s + (e - s) * acc / tot, 0])
    return out


class Design:
    key, kind, size = "방송", "long", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        self.dur = ctx.dur
        m = ctx.meta or {}
        self.title = _s(m.get("title")) or _s(m.get("sermon_title"))
        self.sermon_title = _s(m.get("sermon_title")) or _s(m.get("title"))
        self.scripture = _s(m.get("scripture"))
        self.who = " · ".join(p for p in (_s(m.get("preacher")), _s(m.get("church"))) if p)
        self.cue_words = [_words(c) for c in ctx.cues]

        self._plan_cover()
        self._build_shots()
        self._build_pages()
        self._prep_hook()
        self._prep_band()
        self._prep_chapters()
        self._prep_end()
        self._kc_cache, self._pg_cache = {}, {}
        self._small_cache = None
        self._end_cache = None
        self.xs = np.arange(W, dtype=np.float32) + 0.5

    # ================= 계획 =================
    def _plan_cover(self):
        """옆 화면 덮개 — keep_in 밖이 오른쪽(또는 왼쪽)에 있으면 그쪽을 흐린 영상으로 덮는다."""
        ctx = self.ctx
        sw, sh = ctx.src_w, ctx.src_h
        r = sh / 1080
        self.r = r
        self.covers = []        # ("R", 흐려지기 시작 x, 다 흐린 x) · ("L", 다 흐린 x, 흐림 끝 x) — 원본 좌표
        ki = ctx.keep_in
        if ki and len(ki) == 4:
            kx0, ky0, kx1, ky1 = (float(v) for v in ki)
            kx0, kx1 = max(0.0, kx0), min(float(sw), kx1)
            if kx1 - kx0 > 8:
                self.keep = (kx0, max(0.0, ky0), kx1, min(float(sh), ky1))
                if kx1 < sw - 4:
                    self.covers.append(("R", kx1 - BLUR_IN * r, kx1 + BLUR_OUT * r))
                if kx0 > 4:
                    self.covers.append(("L", kx0 - BLUR_OUT * r, kx0 + BLUR_IN * r))
            else:
                self.keep = None
        else:
            self.keep = None
        # 빈자리(큰 제목·장 카드)가 놓일 쪽: 덮인 쪽, 덮개가 없으면 설교자 반대쪽
        if self.covers:
            right_room = sw - self.keep[2]
            left_room = self.keep[0]
            self.side = "R" if right_room >= left_room else "L"
        else:
            self.side = "R" if ctx.focus[0] <= sw / 2 else "L"
        # 흐린 영상 크기
        self.k = max(1, int(round(sh / SMALL_H)))
        self.sigma = max(1.0, BLUR_SIGMA * r / self.k)
        # 색 막 (작은 크기, 원본 좌표를 1/k)
        sw_s, sh_s = -(-sw // self.k), -(-sh // self.k)
        self.small_size = (sw_s, sh_s)
        self.tint = None
        if self.covers:
            P = self.P
            ta, tb = C.col(P["tintA"]), C.col(P["tintB"])
            xs = (np.arange(sw_s, dtype=np.float32) + .5) * self.k
            alpha = np.zeros(sw_s, np.float32)
            for kind, a, b in self.covers:
                if kind == "R":
                    edge = self.keep[2]
                    p0, p1, p2 = edge - BLUR_IN * r, edge + TINT_A_AT * r, edge + TINT_B_AT * r
                    v = np.interp(xs, [p0, p1, p2], [0, ta[3], tb[3]], left=0, right=tb[3])
                else:
                    edge = self.keep[0]
                    p0, p1, p2 = edge + BLUR_IN * r, edge - TINT_A_AT * r, edge - TINT_B_AT * r
                    v = np.interp(-xs, [-p0, -p1, -p2], [0, ta[3], tb[3]], left=0, right=tb[3])
                alpha = np.maximum(alpha, v)
            rgba = np.zeros((sh_s, sw_s, 4), np.uint8)
            rgba[..., :3] = ta[:3]
            rgba[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)[None, :]
            self.tint = Image.fromarray(rgba, "RGBA")
        # 컷 크기 — 1.8배 한도 안에서 (가깝게 × 1.04 도 한도 안)
        max_rz = C.MAX_UPSCALE * sh / H          # 원본 높이 / 자르는 높이 의 한도
        close = min(CLOSE_Z, max_rz / (1 + PUSH))
        wide = max(1.0, min(WIDE_Z, close * WIDE_Z / CLOSE_Z))
        self.zoom = {"w": wide, "c": close}
        self.base_box = {k: self._base_box(k) for k in ("w", "c")}

    def _base_box(self, kind):
        ctx = self.ctx
        sw, sh = ctx.src_w, ctx.src_h
        ch = sh / self.zoom[kind]
        cw = ch * W / H
        if cw > sw:
            cw, ch = sw, sw * H / W
        fx, fy = ctx.focus
        lo_x, hi_x, lo_y, hi_y = 0.0, sw - cw, 0.0, sh - ch
        if self.keep:
            kx0, ky0, kx1, ky1 = self.keep
            x0 = C.clamp(fx - cw * .5, kx0, max(kx0, kx1 - cw))
            y0 = C.clamp(fy - ch * FACE_Y[kind], ky0, max(ky0, ky1 - ch))
        else:
            x0, y0 = fx - cw * .5, fy - ch * FACE_Y[kind]
        x0, y0 = C.clamp(x0, lo_x, max(lo_x, hi_x)), C.clamp(y0, lo_y, max(lo_y, hi_y))
        return (x0, y0, x0 + cw, y0 + ch)

    def _box(self, kind, z):
        """컷 기본 창을 얼굴 쪽으로 z 만큼 당긴 창 (얼굴은 화면에서 제자리)."""
        bx0, by0, bx1, by1 = self.base_box[kind]
        z = min(z, (by1 - by0) * C.MAX_UPSCALE / H)   # 어떤 경우에도 1.8배 이하
        if z <= 1.0:
            return self.base_box[kind]
        fx = C.clamp(self.ctx.focus[0], bx0, bx1)
        fy = C.clamp(self.ctx.focus[1], by0, by1)
        k = 1 / z
        return (fx + (bx0 - fx) * k, fy + (by0 - fy) * k, fx + (bx1 - fx) * k, fy + (by1 - fy) * k)

    def _chap_cues(self):
        out = {}
        for ci, ch in enumerate(self.ctx.chapters):
            if ch["start"] <= .5:
                continue
            for i, c in enumerate(self.ctx.cues):
                if abs(c["start"] - ch["start"]) < .05:
                    out[i] = ci
                    break
        return out

    def _build_shots(self):
        """컷 — 장이 시작하면 넓게, 3~6줄마다 넓게↔가깝게, 핵심·전환 문장(앞)에서 가깝게."""
        ctx = self.ctx
        cues = ctx.cues
        chap = set(self._chap_cues())
        close = set(ctx.key_lines) | ({ctx.turn_line} if ctx.turn_line is not None else set())
        cuts, cur, n, t_cut = [(0.0, "w")], "w", 0, 0.0
        for i, c in enumerate(cues):
            st = c["start"]
            if i == 0:
                n = 1
                continue
            if i in chap:
                if cur != "w":
                    cuts.append((st, "w"))
                    cur = "w"
                n, t_cut = 1, st
                continue
            if i in close:
                if cur != "c":
                    cuts.append((st, "c"))
                    cur, n, t_cut = "c", 1, st
                else:
                    n += 1
                continue
            soon_close = any(i + j in close for j in (1, 2))
            soon_chap = any(i + j in chap for j in (1, 2))
            if cur == "w" and soon_close and not soon_chap and n >= CUT_MIN_LINES:
                cuts.append((st, "c"))
                cur, n, t_cut = "c", 1, st
                continue
            if ((n >= CUT_MIN_LINES and st - t_cut >= CUT_MIN_SEC) or n >= CUT_MAX_LINES) and not soon_chap \
                    and not (cur == "c" and soon_close):
                cur = "c" if cur == "w" else "w"
                cuts.append((st, cur))
                n, t_cut = 1, st
                continue
            n += 1
        self.shots = []
        for j, (t, k) in enumerate(cuts):
            e = cuts[j + 1][0] if j + 1 < len(cuts) else self.dur
            if e > t or j == len(cuts) - 1:
                self.shots.append((t, max(e, t + 1e-3), k))
        self.shot_starts = [s[0] for s in self.shots]
        t0, t1, k = self.shots[-1]
        self.end_shot = (k, 1 + PUSH * C.prog(self.dur, t0, t1))

    def _shot(self, T):
        j = max(0, bisect.bisect_right(self.shot_starts, T) - 1)
        t0, t1, k = self.shots[j]
        return k, 1 + PUSH * C.prog(T, t0, t1)

    # ---- 자막 판 ----
    def _fit_cue(self, i, is_key):
        """한 줄(cue)이 몇 줄로 몇 px 에 들어가나 — 한 줄(큰 글자부터) → 두 줄 → 세 줄."""
        toks = [w[0] for w in self.cue_words[i]]
        sizes = KEY_SIZES if is_key else CAP_SIZES
        if not toks:
            return sizes[0], 0
        for nl in (1, 2):
            for px in sizes:
                f = C.font(CAP_FONT, px)
                widths = [C.text_w(t, f, CAP_TR) for t in toks]
                if C.split_lines(toks, widths, f.getlength(" "), CAP_MAX_W, nl):
                    return px, nl
        for px in TINY_SIZES:
            f = C.font(CAP_FONT, px)
            widths = [C.text_w(t, f, CAP_TR) for t in toks]
            got = C.split_lines(toks, widths, f.getlength(" "), CAP_MAX_W, 3)
            if got:
                return px, len(got)
        return TINY_SIZES[-1], -1   # 아주 긴 한 낱말 — 한 줄(넘침)

    def _build_pages(self):
        """두 줄 판 — 앞 줄이 ?·!·.·” 로 끝나거나 0.6초 넘게 쉬거나, 핵심·전환 문장·장 시작이면 새 판."""
        ctx = self.ctx
        cues = ctx.cues
        keys = set(ctx.key_lines)
        chap = set(self._chap_cues())
        self.fit = {}
        pages, cur = [], None
        for i, c in enumerate(cues):
            is_key = i in keys
            px, nl = self._fit_cue(i, is_key)
            if nl == 0:
                continue
            rows = 1 if nl < 0 else nl
            self.fit[i] = (px, nl)
            is_turn = i == ctx.turn_line
            brk = cur is None or cur["rows"] + rows > 2 or is_key or is_turn or i in chap or cur["key"] or cur["turn"]
            if not brk:
                prev = cues[cur["cues"][-1]]
                if re.search(r"[?!.”\"]$", prev["text"].strip()):
                    brk = True
                if c["start"] - prev["end"] > .6:
                    brk = True
                if len(prev["text"] + c["text"]) > 48:
                    brk = True
            if brk:
                cur = dict(cues=[i], rows=rows, key=is_key, turn=is_turn)
                pages.append(cur)
            else:
                cur["cues"].append(i)
                cur["rows"] += rows
        for p in pages:
            p["start"] = cues[p["cues"][0]]["start"]
        for j, p in enumerate(pages):
            nx = pages[j + 1] if j + 1 < len(pages) else None
            last_end = cues[p["cues"][-1]]["end"]
            p["end"] = min(nx["start"] if nx else self.dur, last_end + .6, self.dur)
            p["gap_after"] = nx is None or nx["start"] > p["end"] + .01
        self.pages = pages
        self.page_starts = [p["start"] for p in pages]

    def _kc(self, i):
        if i not in self._kc_cache:
            px, nl = self.fit[i]
            lh = round(px * CAP_LR)
            P = self.P
            st = dict(key=CAP_FONT, sizes=[px], line_ratio=CAP_LR, max_w=CAP_MAX_W, tracking=CAP_TR,
                      dim=P["dim"], ink=P["ink"], accent=P["hl"], underline=4, ul_bottom=.08 * (lh - 4),
                      max_lines=1 if nl == 1 else 2)
            self._kc_cache[i] = C.KaraokeCaption(self.cue_words[i], st)
        return self._kc_cache[i]

    def _page(self, pi):
        """판 하나 — 줄마다 둥근 판(미리 그림) + 줄 글 자리."""
        if pi in self._pg_cache:
            return self._pg_cache[pi]
        p = self.pages[pi]
        keep = set(p["cues"])
        self._kc_cache = {k: v for k, v in self._kc_cache.items() if k in keep}
        self._pg_cache = {}
        rows = []
        for ci in p["cues"]:
            kc = self._kc(ci)
            is_key = p["key"]
            padx, pt, pb = PLATE[is_key]
            for li, (a, b) in enumerate(kc.lines):
                if b <= a:
                    continue
                x0, x1 = kc.boxes[a][0], kc.boxes[b - 1][1]
                rows.append(dict(ci=ci, kc=kc, li=li, x0=x0, x1=x1, w=x1 - x0 + 2 * padx,
                                 h=kc.line_h + pt + pb, padx=padx, pt=pt, key=is_key and li == 0))
        lw = int(max(r["w"] for r in rows)) + 4
        lh = int(sum(r["h"] for r in rows) + CAP_GAP * (len(rows) - 1)) + 2
        layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        y = 0.0
        for r in rows:
            px0 = (lw - r["w"]) / 2
            plate = _solid_rr(r["w"], r["h"], CAP_R, self.P["plate"])
            C.blit(layer, plate, px0, y)
            r["px0"], r["py0"] = px0, y
            r["tx"], r["ty"] = px0 + r["padx"], y + r["pt"]   # 줄 글 상자 왼쪽 위
            y += r["h"] + CAP_GAP
        pg = dict(layer=layer, rows=rows, w=lw, h=lh)
        self._pg_cache[pi] = pg
        return pg

    # ================= 미리 그리기 =================
    def _prep_hook(self):
        """큰 제목 — 명조 108px, 두 겹 그림자, 아래 금줄."""
        self.hook = None
        if not self.title:
            return
        P = self.P
        cx = HOOK_CX if self.side == "R" else W - HOOK_CX
        half = min(cx, W - cx) - 96
        f, lines = _fit_lines(self.title, SERIF, [108, 100, 92, 84, 76], half * 2, -.01, 2)
        if not lines:
            return
        px = f.size
        lh = px * 1.15
        tr = -.01
        widths = [C.text_w(t, f, tr) for t in lines]
        tw = max(widths)
        pad = 64
        iw, ih = int(tw + pad * 2), int(lh * len(lines) + pad * 2)
        ink = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        sh1 = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        sh2 = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        di, d1, d2 = ImageDraw.Draw(ink), ImageDraw.Draw(sh1), ImageDraw.Draw(sh2)
        for li, (t, w) in enumerate(zip(lines, widths)):
            x = pad + (tw - w) / 2
            base = C.line_baseline(pad + li * lh, lh, f)
            _draw_text(d1, x, base + 4, t, f, "rgba(0,0,0,.45)", tr)
            _draw_text(d2, x, base + 1, t, f, "rgba(0,0,0,.40)", tr)
            _draw_text(di, x, base, t, f, P["hookInk"], tr)
        out = sh1.filter(ImageFilter.GaussianBlur(14))
        out.alpha_composite(sh2.filter(ImageFilter.GaussianBlur(1.5)))
        out.alpha_composite(ink)
        block_h = lh * len(lines) + 26 + 5
        self.hook = dict(img=out, pad=pad, tw=tw, text_h=lh * len(lines), block_h=block_h, cx=cx)
        self.hook_rule = _rr(132, 5, 2.5, P["acc"])

    def _prep_band(self):
        """왼쪽 아래 제목 띠 — 위 띠(설교 제목 · 본문) + 아래 띠(설교자 · 교회) + 왼쪽 세로 막대.
        길면: 글자를 조금 줄이고(0.82배까지) → 본문을 아래 띠로 내리고 → 설교 제목을 두 줄로."""
        P = self.P
        self.band = None
        title, scr, who = self.sermon_title, self.scripture, self.who
        if not (title or scr or who):
            return
        BMAX = 1300

        def w1(k, with_scr):
            wb = C.text_w(title, C.font(SERIF, 50 * k), -.01) if title else 0
            ws = C.text_w(scr, C.font("sans_m", 27 * k)) if scr and with_scr else 0
            return 34 + wb + (26 if wb and ws else 0) + ws + 40

        plan = None
        for k in (1, .94, .88, .82):
            if w1(k, True) <= BMAX:
                plan = (k, True, [title] if title else [])
                break
        if plan is None and title:
            ft, lines = _fit_lines(title, SERIF, [50, 47, 44, 41, 38], BMAX - 74, -.01, 2)
            plan = (ft.size / 50, False, lines)
        if plan is None:      # 설교 제목 없이 본문만 아주 길 때
            plan = (.82, True, [])
        k, with_scr, tlines = plan
        fb, fs = C.font(SERIF, 50 * k), C.font("sans_m", 27 * k)
        t1 = None
        lh = round(50 * k * 1.2)
        t1_h = 86 + (len(tlines) - 1) * lh if tlines else 86
        if tlines or (scr and with_scr):
            wb = max((C.text_w(t, fb, -.01) for t in tlines), default=0)
            ws = C.text_w(scr, fs) if scr and with_scr else 0
            w = 34 + wb + (26 if wb and ws else 0) + ws + 40
            t1 = Image.new("RGBA", (int(round(w)), int(t1_h)), C.col(P["bandBg"]))
            d = ImageDraw.Draw(t1)
            top = (t1_h - fb.size - (len(tlines) - 1) * lh) / 2 if tlines else 0
            for li, t in enumerate(tlines):
                _draw_text(d, 34, C.line_baseline(top + li * lh, fb.size, fb), t, fb, P["bandInk"], -.01)
            if ws:
                x = 34 + (wb + 26 if wb else 0)
                sh = fs.size
                _draw_text(d, x, C.line_baseline((t1_h - sh - 6) / 2 + 6, sh, fs), scr, fs, P["bandSub"])
        t2 = None
        low = " · ".join(p for p in ((scr if not with_scr else ""), who) if p)
        if low:
            px = 25
            while px > 18 and C.text_w(low, C.font("sans_sb", px), .01) > BMAX - 64:
                px -= 1
            f2 = C.font("sans_sb", px)
            w2 = 34 + C.text_w(low, f2, .01) + 30
            t2 = Image.new("RGBA", (int(round(w2)), 46), C.col(P["band2Bg"]))
            _draw_text(ImageDraw.Draw(t2), 34, C.line_baseline((46 - px) / 2, px, f2), low, f2, P["band2Ink"], .01)
        bar_h = (t1.height if t1 else 0) + (46 if t2 else 0)
        self.band = dict(t1=t1, t2=t2, bar_h=bar_h, y=BAND_Y - (t1_h - 86 if t1 else 0),
                         bar=Image.new("RGB", (8, bar_h), C.col(P["acc"])[:3]))

    def _prep_chapters(self):
        """장 카드 — 장마다 몸통(그림자 포함)과 조각(번호·장 제목)을 미리."""
        P = self.P
        ctx = self.ctx
        self.cards = {}
        n_all = len(ctx.chapters)
        self.chaps = [(ci, ch) for ci, ch in enumerate(ctx.chapters) if ch["start"] > .5]
        self.chap_starts = [ch["start"] for _, ch in self.chaps]
        self.card_x = CARD_X if self.side == "R" else W - CARD_X - CARD_W
        inner = CARD_W - 2 * CARD_PAD[1]
        seg_w = min(76.0, (inner - 10 * (n_all - 1)) / max(1, n_all))
        for ci, ch in self.chaps:
            ft, lines = _fit_lines(ch["title"].strip() or " ", SERIF, [58, 52, 46], inner, -.01, 2)
            if len(lines) > 2:
                ft, lines = _fit_lines(ch["title"].strip(), SERIF, [46, 42, 38], inner, -.01, 3, start_lines=3)
            lh = ft.size * 1.22
            tt_top = CARD_PAD[0] + 84 + 24 + 3 + 24
            seg_top = tt_top + lh * max(1, len(lines)) + 32
            ch_h = seg_top + 5 + CARD_PAD[2]
            M = CARD_M
            body = Image.new("RGBA", (int(CARD_W + 2 * M), int(ch_h + 2 * M)), (0, 0, 0, 0))
            body.alpha_composite(C.drop_shadow(body.size, (M, M, M + CARD_W, M + ch_h), CARD_R, (0, 22), 30,
                                               P["cardShadow"]))
            C.blit(body, _solid_rr(CARD_W, ch_h, CARD_R, P["card"]), M, M)
            # 장 위치 막대 (꺼진 칸)
            for j in range(n_all):
                sx = M + CARD_PAD[1] + j * (seg_w + 10)
                C.blit(body, _solid_rr(seg_w, 5, 2.5, P["segOff"]), sx, M + seg_top)
            # 번호
            fn = C.font(SERIF, 84)
            no = C.text_sprite(f"{ci + 1:02d}", fn, P["acc"], tracking=.02)
            # 장 제목
            tt = Image.new("RGBA", (int(inner + 24), int(lh * max(1, len(lines)) + 24)), (0, 0, 0, 0))
            dt = ImageDraw.Draw(tt)
            for li, t in enumerate(lines):
                _draw_text(dt, 12, C.line_baseline(12 + li * lh, lh, ft), t, ft, P["cardInk"], -.01)
            card_y = min(CARD_Y, CARD_BOTTOM_MAX - ch_h)
            self.cards[ci] = dict(body=body, no=no, no_base=C.line_baseline(CARD_PAD[0], 84, fn), tt=tt,
                                  tt_top=tt_top, seg_top=seg_top, seg_w=seg_w, h=ch_h, y=card_y, n_all=n_all)
        # 장 카드 뒤 화면 어둡게(boost) — 카드 쪽 가로 그라데이션
        tb = C.col(P["tintB"])
        xs = np.arange(W, dtype=np.float32) + .5
        if self.side == "R":
            a = np.interp(xs, [880, 1320], [0, tb[3]])
        else:
            a = np.interp(xs, [W - 1320, W - 880], [tb[3], 0])
        nz = np.flatnonzero(a > 0)
        self.boost = None
        if len(nz):
            x0, x1 = int(nz[0]), int(nz[-1]) + 1
            rgba = np.zeros((1, x1 - x0, 4), np.uint8)
            rgba[..., :3] = tb[:3]
            rgba[0, :, 3] = a[x0:x1].astype(np.uint8)
            self.boost = (Image.fromarray(rgba, "RGBA").resize((x1 - x0, H), Image.NEAREST), x0)

    def _prep_end(self):
        """끝 화면 — 빈 틀(동영상 2칸·구독 원) · 「설교 전체 보기 →」 · 설교 제목 · 줄 · 본문/설교자·교회."""
        P = self.P
        self.slot = _rr(SLOT_W, SLOT_H, SLOT_R, P["frameFill"], P["frame"], 2)
        self.sub = _ellipse(SUB_D, P["frameFill"], P["frame"], 2)
        # 「설교 전체 보기 →」
        fl = C.font("sans_sb", 31)
        lw = C.text_w("설교 전체 보기", fl)
        lbl = Image.new("RGBA", (int(lw + 16 + 58 + 8), 40), (0, 0, 0, 0))
        _draw_text(ImageDraw.Draw(lbl), 0, C.line_baseline(0, 31, fl), "설교 전체 보기", fl, P["acc"])
        s = 4
        ar = Image.new("RGBA", (58 * s, 22 * s), (0, 0, 0, 0))
        da = ImageDraw.Draw(ar)
        acc = C.col(P["acc"])
        sw = 2.6 * s
        da.line([(1 * s, 11 * s), (54 * s, 11 * s)], fill=acc, width=int(sw))
        da.line([(45 * s, 3 * s), (54 * s, 11 * s), (45 * s, 19 * s)], fill=acc, width=int(sw), joint="curve")
        for (px, py) in ((1, 11), (54, 11), (45, 3), (45, 19)):
            da.ellipse([px * s - sw / 2, py * s - sw / 2, px * s + sw / 2, py * s + sw / 2], fill=acc)
        ar = ar.resize((58, 22), Image.LANCZOS)
        lbl.alpha_composite(ar, (int(round(lw + 16)), 4))
        self.end_lbl = lbl
        # 설교 제목
        self.end_ttl = None
        extra = 0.0
        if self.sermon_title:
            ft, lines = _fit_lines(self.sermon_title, SERIF, [88, 80, 72, 64, 58], END_TTL_MAX, -.015, 2)
            lh = ft.size * 1.15
            tw = max(C.text_w(t, ft, -.015) for t in lines)
            img = Image.new("RGBA", (int(tw + 40), int(lh * len(lines) + 40)), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            for li, t in enumerate(lines):
                _draw_text(d, 20, C.line_baseline(20 + li * lh, lh, ft), t, ft, P["endInk"], -.015)
            self.end_ttl = (img, tw)
            extra = lh * len(lines) - 101.2
        self.end_shift = max(0.0, extra) if self.sermon_title else -60.0
        # 본문 / 설교자 · 교회
        lines = []
        if self.scripture:
            lines.append((self.scripture, C.font("sans_sb", 32), P["endInk"]))
        if self.who:
            lines.append((self.who, C.font("sans_m", 32), P["endSub"]))
        self.end_inf = None
        if lines:
            iw = max(C.text_w(t, f) for t, f, _ in lines)
            img = Image.new("RGBA", (int(iw + 8), int(49.6 * len(lines) + 12)), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            for li, (t, f, c) in enumerate(lines):
                _draw_text(d, 0, C.line_baseline(li * 49.6, 49.6, f), t, f, c)
            self.end_inf = img
        self.veil_rgb = Image.new("RGB", (W, H), C.col(P["veil"])[:3])
        self.veil_a = C.col(P["veil"])[3] / 255
        self.hveil_rgb = Image.new("RGB", (W, H), C.col(P["hookVeil"])[:3])
        self.hveil_a = C.col(P["hookVeil"])[3] / 255
        self.black = Image.new("RGB", (W, H), (0, 0, 0))

    # ================= 영상 =================
    def _small(self, src):
        """흐린 영상 (1/k 크기) — 흐림 · 밝기 · 채도 · 색 막."""
        if self._small_cache is not None and self._small_cache[0] is src:
            return self._small_cache[1]
        sm = src.reduce(self.k) if self.k > 1 else src.copy()
        if sm.size != self.small_size:
            sm = sm.resize(self.small_size, Image.BILINEAR)
        sm = sm.filter(ImageFilter.GaussianBlur(self.sigma))
        sm = ImageEnhance.Brightness(sm).enhance(self.P["bb"])
        sm = ImageEnhance.Color(sm).enhance(BLUR_SAT)
        if self.tint is not None:
            sm = sm.convert("RGBA")
            sm.alpha_composite(self.tint)
            sm = sm.convert("RGB")
        self._small_cache = (src, sm)
        return sm

    def _alpha_row(self, box, m):
        """화면 가로 자리마다 흐린 영상 비율(0~1). m = 끝 화면에서 흐림이 번진 정도."""
        bx0, _, bx1, _ = box
        S = W / (bx1 - bx0)
        xs = self.xs
        a = np.zeros(W, np.float32)
        covers = self.covers or ([("V", 0, 0)] if m > 0 else [])
        for kind, p, q in covers:
            if kind == "R":
                xa, xb = (p - bx0) * S, (q - bx0) * S
            elif kind == "L":
                xf, xz = (p - bx0) * S, (q - bx0) * S
            else:                                   # 덮개 없음: 끝 화면에서 오른쪽 밖에서부터 번진다
                xa, xb = W + 10.0, W + 240.0
            if kind in ("R", "V"):
                xa, xb = xa * (1 - m) - 420 * m, xb * (1 - m) - 200 * m
                a = np.maximum(a, np.clip((xs - xa) / max(1e-3, xb - xa), 0, 1))
            else:
                xf, xz = xf * (1 - m) + (W + 200) * m, xz * (1 - m) + (W + 420) * m
                a = np.maximum(a, np.clip((xz - xs) / max(1e-3, xz - xf), 0, 1))
        return a

    def _compose(self, src, box, alpha):
        """선명한 칸 · 흐린 칸 · 섞이는 칸으로 나눠 필요한 칸만 키운다."""
        bx0, by0, bx1, by1 = box
        S = W / (bx1 - bx0)
        cat = np.where(alpha <= .002, 0, np.where(alpha >= .998, 1, 2)).astype(np.int8)
        if not cat.any():
            return src.resize((W, H), Image.BICUBIC, box=box)
        small = self._small(src)
        k = self.k
        sx, sy = small.width / (src.width / k), small.height / (src.height / k)
        cuts = [0] + (np.flatnonzero(np.diff(cat)) + 1).tolist() + [W]
        out = Image.new("RGB", (W, H))
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b <= a:
                continue
            c = int(cat[a])
            sb = (bx0 + a / S, by0, bx0 + b / S, by1)
            if c in (1, 2):
                blr = small.resize((b - a, H), Image.BILINEAR,
                                   box=(sb[0] / k * sx, sb[1] / k * sy, sb[2] / k * sx, sb[3] / k * sy))
            if c == 0:
                out.paste(src.resize((b - a, H), Image.BICUBIC, box=sb), (a, 0))
            elif c == 1:
                out.paste(blr, (a, 0))
            else:
                shp = src.resize((b - a, H), Image.BICUBIC, box=sb)
                row = (alpha[a:b] * 255 + .5).astype(np.uint8)
                mask = Image.frombytes("L", (b - a, 1), row.tobytes()).resize((b - a, H), Image.NEAREST)
                shp.paste(blr, (0, 0), mask)
                out.paste(shp, (a, 0))
        return out

    def _src_box(self, src, box):
        """ctx 원본 크기와 실제 프레임 크기가 다르면 창을 맞춘다."""
        if src.size == (self.ctx.src_w, self.ctx.src_h):
            return box
        kx, ky = src.width / self.ctx.src_w, src.height / self.ctx.src_h
        return (box[0] * kx, box[1] * ky, box[2] * kx, box[3] * ky)

    def _video(self, T, src):
        kind, z = self._shot(T)
        box = self._src_box(src, self._box(kind, z))
        if not self.covers:
            return src.resize((W, H), Image.BICUBIC, box=box)
        return self._compose(src, box, self._alpha_row(box, 0.0))

    def _outro_bg(self, v, src):
        if self._end_cache is None or self._end_cache[0] is not src:
            kind, z = self.end_shot
            box = self._src_box(src, self._box(kind, z))
            sharp = src.resize((W, H), Image.BICUBIC, box=box)
            small = self._small(src)
            k = self.k
            sx, sy = small.width / (src.width / k), small.height / (src.height / k)
            blur = small.resize((W, H), Image.BILINEAR,
                                box=(box[0] / k * sx, box[1] / k * sy, box[2] / k * sx, box[3] / k * sy))
            end_bg = Image.blend(blur, self.veil_rgb, self.veil_a)
            self._end_cache = (src, box, sharp, blur, end_bg)
        _, box, sharp, blur, end_bg = self._end_cache
        m = C.ease_in_out(C.prog(v, 0, .9))
        if m < 1:
            row = (self._alpha_row(box, m) * 255 + .5).astype(np.uint8)
            mask = Image.frombytes("L", (W, 1), row.tobytes()).resize((W, H), Image.NEAREST)
            fr = Image.composite(blur, sharp, mask)
            return Image.blend(fr, self.veil_rgb, self.veil_a * m) if m > 0 else fr
        out = self.ctx.outro
        zz = 1 + .03 * C.ease_in_out(C.prog(v, 2, max(2.5, out - 1)))
        if zz <= 1.0001:
            return end_bg.copy()
        k = 1 / zz
        cx, cy = W / 2, H / 2
        return end_bg.resize((W, H), Image.BILINEAR, box=(cx - cx * k, cy - cy * k, cx + cx * k, cy + cy * k))

    # ================= 그리기 =================
    def _draw_hook(self, base, T):
        hk = self.hook
        hin = C.ease_out(C.prog(T, 0, .7))
        hout = C.ease_in_out(C.prog(T, 1.0, 1.4))
        op = 1 - hout
        if op <= 0:
            return
        sc = 1.05 - .05 * hin
        cy = HOOK_CY - 20 * hout
        cx = hk["cx"]
        img, pad = hk["img"], hk["pad"]
        if abs(sc - 1) > 1e-3:
            img = img.resize((max(1, round(img.width * sc)), max(1, round(img.height * sc))), Image.BILINEAR)
        # 글 상자 왼쪽 위 = (cx - tw/2, cy - block_h/2) — 가운데를 기준으로 sc 배
        x = cx + (-hk["tw"] / 2 - pad) * sc
        y = cy + (-hk["block_h"] / 2 - pad) * sc
        C.paste_img(base, img, x, y, op)
        rr = C.ease_out(C.prog(T, .1, .65))
        if rr > 0:
            rw = 132 * rr * sc
            ry = cy + (-hk["block_h"] / 2 + hk["text_h"] + 26) * sc
            rule = self.hook_rule.resize((max(1, round(rw)), max(1, round(5 * sc))), Image.BILINEAR)
            C.paste_img(base, rule, cx - rw / 2, ry, op)

    def _draw_band(self, base, T):
        b = self.band
        r1 = C.clamp(1 - C.ease_out(C.prog(T, 1.25, 1.8)) + C.ease_in_out(C.prog(T, 4.35, 4.8)), 0, 1)
        r2 = C.clamp(1 - C.ease_out(C.prog(T, 1.45, 2.0)) + C.ease_in_out(C.prog(T, 4.2, 4.6)), 0, 1)
        bk = C.ease_out(C.prog(T, 1.1, 1.35)) * (1 - C.ease_in_out(C.prog(T, 4.65, 4.95)))
        if bk > 0:
            bh = b["bar_h"] * bk
            y0 = b["y"] + b["bar_h"] - bh
            if bh >= 1:
                base.paste(b["bar"].crop((0, 0, 8, int(round(bh)))), (BAND_X, int(round(y0))))
        y = b["y"]
        for img, r in ((b["t1"], r1), (b["t2"], r2)):
            if img is None:
                continue
            vis = int(round(img.width * (1 - r)))
            if vis >= 1:
                part = img.crop((0, 0, vis, img.height))
                C.paste_img(base, part, BAND_X + 8, y)
            y += img.height

    def _draw_chap(self, base, T):
        j = bisect.bisect_right(self.chap_starts, T) - 1
        if j < 0:
            return
        ci, ch = self.chaps[j]
        u = T - ch["start"]
        if u >= CHAP_HOLD:
            return
        cd = self.cards[ci]
        cin = C.ease_out(C.prog(u, 0, .45))
        cout = C.ease_in_out(C.prog(u, 2.0, 2.5))
        op = cin * (1 - cout)
        if op <= .003:
            return
        if self.boost is not None:
            bimg, bx = self.boost
            C.paste_img(base, bimg, bx, 0, op * .7)
        M = CARD_M
        lay = cd["body"].copy()
        pl, pt = M + CARD_PAD[1], M
        en = C.ease_out(C.prog(u, .08, .42))
        if en > 0:
            C.paste(lay, cd["no"], pl, pt + cd["no_base"] + 14 * (1 - en), en)
        rl = C.ease_out(C.prog(u, .15, .6))
        if rl > 0:
            _bar(lay, pl, pt + CARD_PAD[0] + 84 + 24, pl + 112 * rl, pt + CARD_PAD[0] + 84 + 24 + 2,
                 C.col(self.P["acc"]))
        tv = C.ease_in_out(C.prog(u, .22, .8))
        if tv > 0:
            vis = int(round(12 + (CARD_W - 2 * CARD_PAD[1]) * tv))
            part = cd["tt"].crop((0, 0, min(cd["tt"].width, vis), cd["tt"].height))
            C.blit(lay, part, pl - 12, pt + cd["tt_top"] - 12)
        so = C.prog(u, .45, .85)
        if so > 0:
            acc = C.col(self.P["acc"])
            sw = cd["seg_w"]
            sy = pt + cd["seg_top"]
            for jj in range(cd["n_all"]):
                f = 1.0 if jj < ci else (C.ease_out(C.prog(u, .55, 1.1)) if jj == ci else 0.0)
                if f <= 0:
                    continue
                seg = _solid_rr(sw, 5, 2.5, acc[:3] + (int(acc[3] * so),))
                seg = seg.crop((0, 0, max(1, int(round(sw * f))), 5))
                C.blit(lay, seg, pl + jj * (sw + 10), sy)
        dx = 36 * (1 - cin) + 24 * cout
        C.paste_img(base, lay, self.card_x - M + dx, cd["y"] - M, op)

    def _draw_caps(self, base, T):
        if T >= self.dur or not self.pages:
            return
        j = bisect.bisect_right(self.page_starts, T + 1e-3) - 1
        if j < 0:
            return
        p = self.pages[j]
        if not (p["start"] - 1e-3 <= T < p["end"]):
            return
        ap = 1.0 if p["start"] < .05 else C.ease_out(C.prog(T, p["start"] - .02, p["start"] + .16))
        dp = C.ease_in_out(C.prog(T, p["end"] - .22, p["end"])) if p["gap_after"] else 0.0
        op = ap * (1 - dp)
        if op <= .003:
            return
        pg = self._page(j)
        lay = pg["layer"].copy()
        imgs = {}
        for r in pg["rows"]:
            kc = r["kc"]
            if r["ci"] not in imgs:
                imgs[r["ci"]] = kc.image(T)
            im = imgs[r["ci"]]
            top = kc.pad + r["li"] * kc.line_h
            part = im.crop((int(r["x0"]) - 8, top - 3, int(r["x1"]) + 9, top + kc.line_h + 3))
            C.blit(lay, part, r["tx"] - (r["x0"] - int(r["x0"])) - 8, r["ty"] - 3)
            if r["key"]:
                kr = C.ease_in_out(C.prog(T, p["start"], p["start"] + .7))
                if kr > 0:
                    x0 = r["px0"] + 16
                    _bar(lay, x0, r["py0"], x0 + (r["w"] - 32) * kr, r["py0"] + 3, C.col(self.P["acc"]))
        C.paste_img(base, lay, W / 2 - pg["w"] / 2, CAP_BOTTOM - pg["h"] + 2 + 10 * (1 - ap), op)

    def _draw_end(self, base, v):
        fr = C.ease_out(C.prog(v, .3, 1.0))
        if fr > 0:
            for y in SLOT_YS:
                C.paste_img(base, self.slot, SLOT_X, y, fr)
            C.paste_img(base, self.sub, SUB_X, SUB_Y, fr)
        sh = self.end_shift
        lv = C.ease_out(C.prog(v, .6, 1.05))
        if lv > 0:
            C.paste_img(base, self.end_lbl, 96 - 16 * (1 - lv), 244, lv)
        if self.end_ttl is not None:
            tv = C.ease_in_out(C.prog(v, .75, 1.5))
            if tv > 0:
                img, tw = self.end_ttl
                vis = int(round(20 + tw * tv)) if tv < 1 else img.width
                C.paste_img(base, img.crop((0, 0, min(img.width, vis), img.height)), 92 - 20, 298 - 20)
        rl = C.ease_out(C.prog(v, 1.15, 1.6)) if self.end_ttl is not None else 0.0
        if rl > 0:
            _bar(base, 96, 428 + sh, 96 + 96 * rl, 430 + sh, C.col(self.P["acc"])[:3])
        if self.end_inf is not None:
            iv = C.ease_out(C.prog(v, 1.25, 1.8))
            if iv > 0:
                C.paste_img(base, self.end_inf, 96, 458 + sh + 10 * (1 - iv), iv)

    def frame(self, T: float, src: Image.Image) -> Image.Image:
        dur = self.dur
        T = max(0.0, T)
        v = T - dur
        base = self._video(T, src) if v < 0 else self._outro_bg(v, src)
        if v < 0:
            if self.chaps:
                self._draw_chap(base, T)
            if T < 1.6 and self.hook is not None:
                hv = 1 - C.ease_in_out(C.prog(T, .9, 1.6))
                if hv > 0:
                    base = Image.blend(base, self.hveil_rgb, self.hveil_a * hv)
            if self.hook is not None and T < 1.4:
                self._draw_hook(base, T)
            if self.band is not None and 1.05 < T < 5:
                self._draw_band(base, T)
            self._draw_caps(base, T)
        else:
            self._draw_end(base, v)
            out = self.ctx.outro
            close = C.ease_in_out(C.prog(v, out - 1, out))
            if close > 0:
                base = Image.blend(base, self.black, close)
        return base
