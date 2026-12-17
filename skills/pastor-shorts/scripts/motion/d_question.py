"""쇼츠 형식 「질문」 (시안 S5 질문 머리판) — 위 머리판에 설교자의 질문 한 줄, 아래는 가로 가득 영상과 자막 판.

시작: 머리판에 질문이 낱말마다 도장처럼 찍히고(크게→제자리) 위 겹줄이 왼쪽부터 그어진 뒤 진행 표시 두 칸이 펼쳐진다.
말하는 중: 자막 판에서 말한 낱말까지 차오른다 · 설교자가 머리판의 질문을 말하는 동안 질문 밑에 밑줄이 그어진다.
질문이 바뀌는 순간(clip 의 questions 둘째 줄): 옛 질문이 위로 말려 나가고 새 질문이 말하는 낱말마다 찍힌다 —
  그 문장 동안 자막 판은 비키고, 진행 점이 둘째 칸으로 건너가고, 영상은 넓게→가깝게.
핵심 문장: 자막 판 위에 강조색 띠가 쓸려 들어오고 글자가 커지며 머리판 질문은 살짝 흐려진다.
끝(3초): 머리판이 내려와 화면을 덮고 「설교 전체 보기」 · 설교 제목 · 본문 · 설교자 · 교회가 차례로 올라온다.

질문 고르기: clip 의 questions(질문 cue 번호 1~2개). 없으면 첫 질문 = meta.title(설교자가 그 말을 했으면 그때 밑줄),
전환(둘째 질문)은 turn_line 이 물음표로 끝날 때만.
"""
from __future__ import annotations

import math
import re

from PIL import Image, ImageDraw

from . import core as C

W, H = 1080, 1920
BOARD_H = 600                     # 머리판 높이 (끝 화면에서 1560 까지 내려온다)
BOARD_END = 1560
VID_Y, VID_H = 600, 1160          # 영상 창 (가로 가득)
FOOT_Y = 1760                     # 맨 아래 어두운 띠
FOOT = "#0d0c0c"
CAP_X, CAP_Y, CAP_W, CAP_H = 52, 1356, 976, 204
CAP_BOTTOM = CAP_Y + CAP_H
CAP_PAD = 24                      # 자막 판 안 좌우 여백
QX, QW = 76, 928                  # 머리판 글 칸
QA_Y, QA_H = 214, 270             # 질문 칸 (밖은 잘린다)
LEAD = 0.15                       # 자막 줄은 말보다 0.15초 먼저 뜬다
WIDE, CLOSE = 1.6, 1.8            # 넓게(이야기) → 가깝게(우리 이야기) — 1080p 원본 기준 확대
FACE_Y = {"wide": 220 / 725, "close": 170 / (1160 / 1.8)}  # 창 높이 가운데 얼굴(초점)이 올 자리 — 시안 실측값
PTR_Y, PTR_W, PTR_H = 548, 452, 6
PTR_X = (76, 552)
PLAB_X = (102, 578)
PLAB_Y = 503
PDOT = (83, 513)                  # 진행 점 가운데 (지름 14)
PDOT_STEP = 476
LABELS = ("이야기", "우리 이야기")

PALETTES = [
    dict(name="흰 종이", board="#F5F2EA", ink="#161513", sub="#5E5A52", rule="#161513", acc="#B3261E", acct="#B3261E",
         track="rgba(22,21,19,.13)", fill="#161513", qf="serif_xb", qls=-2, edgeh=4, r1h=3, r2op=1.0,
         capbg="#F5F2EA", capbd=3, capbdc="#161513", capr=6, capink="#161513", capdim="#6E6A62", hl="#B3261E"),
    dict(name="하늘빛", board="#CFE6F5", ink="#0B2B4A", sub="#36597A", rule="#0B2B4A", acc="#E0561F", acct="#9E3609",
         track="rgba(11,43,74,.16)", fill="#0B2B4A", qf="sans_xb", qls=-3, edgeh=0, r1h=2, r2op=0.0,
         capbg="#FFFFFF", capbd=0, capbdc=None, capr=28, capink="#0B2B4A", capdim="#59718A", hl="#C4420E"),
    dict(name="짙은 남색", board="#0E1A30", ink="#F4EFE4", sub="#A7B2C6", rule="#F2C35E", acc="#F2C35E", acct="#F2C35E",
         track="rgba(255,255,255,.16)", fill="#F2C35E", qf="serif_xb", qls=-2, edgeh=0, r1h=2, r2op=0.0,
         capbg="rgba(14,26,48,.95)", capbd=0, capbdc=None, capr=28, capink="#F4EFE4", capdim="#7F8AA0", hl="#F2C35E"),
]

QUOTES = "“”\"‘’'「」"


def _norm(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s or "")


def _clean(t: str) -> str:
    """머리판에 걸 낱말 — 따옴표만 뗀다(말은 그대로)."""
    return "".join(c for c in t if c not in QUOTES)


def _comp(dst: Image.Image, img: Image.Image, x: float, y: float, op: float = 1.0):
    """투명한 RGBA 판 위에 겹치기 — Image.paste(…, mask) 는 투명 판에서 알파를 제곱해(가장자리·반투명이 옅어짐) 쓰지 않는다."""
    if op <= 0.003:
        return
    x, y = int(round(x)), int(round(y))
    sx, sy = max(0, -x), max(0, -y)
    if sx >= img.width or sy >= img.height or x >= dst.width or y >= dst.height:
        return
    if op < 0.997:
        img = C.with_opacity(img, op)
    dst.alpha_composite(img, (max(0, x), max(0, y)), (sx, sy))


def _put(dst: Image.Image, sp: C.Sprite, x: float, baseline: float, op: float = 1.0):
    """글자 조각을 투명 판에 — 글자 왼쪽 x · 기준선."""
    _comp(dst, sp.img, x - sp.ox, baseline - sp.oy, op)


def _erf_strip(w: int, h: int, offset: float, sigma: float, alpha: float) -> Image.Image:
    """위가 막힌 판 아래로 드리우는 그림자 띠 (CSS box-shadow 0 offset blur) — 판 가장자리가 이 그림의 y=0."""
    import numpy as np
    d = np.arange(h, dtype=np.float32)
    a = alpha * 0.5 * (1 + np.vectorize(math.erf)((offset - d) / (sigma * math.sqrt(2))))
    rows = np.zeros((h, 4), np.uint8)
    rows[:, 3] = np.clip(np.round(a * 255), 0, 255).astype(np.uint8)
    return Image.fromarray(np.repeat(rows[:, None, :], w, axis=1), "RGBA")


def _pill(w: int, h: int, color, k: int = 4) -> Image.Image:
    """양끝이 둥근 막대 (계단 없이)."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    img = Image.new("RGBA", (w, h), C.col(color))
    m = C.rounded_mask(w, h, h / 2, k)
    a = img.getchannel("A")
    from PIL import ImageChops
    img.putalpha(ImageChops.multiply(a, m))
    return img


def _dot(d: float, color, k: int = 4) -> Image.Image:
    n = int(math.ceil(d)) + 2
    big = Image.new("RGBA", (n * k, n * k), (0, 0, 0, 0))
    o = (n - d) / 2 * k
    ImageDraw.Draw(big).ellipse([o, o, o + d * k - 1, o + d * k - 1], fill=C.col(color))
    return big.resize((n, n), Image.LANCZOS)


def _lines_n(toks, widths, space, nl):
    """낱말을 꼭 nl 줄로 — 끊는 자리는 core 규칙(split_lines·break_cost)."""
    n = len(toks)

    def lw(a, b):
        return sum(widths[a:b]) + space * max(0, b - a - 1)

    if nl <= 1 or n < 2:
        return [(0, n)]
    if nl == 2 or n < 3:
        return C.split_lines(toks, widths, space, lw(0, n) - 0.5, 2)
    best2 = min(max(lw(0, k), lw(k, n)) for k in range(1, n))
    return C.split_lines(toks, widths, space, best2 - 0.5, 3) or C.split_lines(toks, widths, space, lw(0, n) - 0.5, 2)


class _Question:
    """머리판 질문 한 개 — 낱말마다 조각을 미리 그려 두고 찍힘(크기·투명도)만 바꿔 붙인다. 좌표는 질문 칸(1080×270) 기준."""

    def __init__(self, words, fkey, base, one_max, min_size, ls_px, color, t0s, sdur):
        self.words = words  # [(낱말, 시작, 끝)]
        self.t0s, self.sdur = t0s, sdur
        self.done_t = (max(t0s) + sdur) if t0s else -1
        toks = [w[0] for w in words]
        n = len(toks)

        def measure(sz):
            f = C.font(fkey, sz)
            tr = ls_px / sz
            ws = [C.text_w(t, f, tr) + ls_px for t in toks]  # CSS: 글자마다 자간(끝 글자 뒤에도)
            return f, ws, f.getlength(" ") + ls_px

        f, widths, space = measure(base)
        total = sum(widths) + space * (n - 1)
        cands = ([1] if total <= one_max or n == 1 else []) + [k for k in (2, 3) if n >= k]
        choice = None
        for nl in cands:
            lines = _lines_n(toks, widths, space, nl)
            if not lines:
                continue
            wmax = max(sum(widths[a:b]) + space * (b - a - 1) for a, b in lines)
            sz = int(base * min(1.0, QW / max(1.0, wmax), QA_H / (len(lines) * 1.2 * base)))
            choice = (sz, lines)
            if sz >= min_size:
                break
        sz, lines = choice
        f, widths, space = measure(sz)
        while sz > 20 and max(sum(widths[a:b]) + space * (b - a - 1) for a, b in lines) > QW:
            sz -= 1
            f, widths, space = measure(sz)
        self.size, self.lines = sz, lines
        lh = 1.2 * sz
        top0 = (QA_H - lh * len(lines)) / 2
        self.items = []      # (조각, x, 기준선, 찍힘 기준 y)
        self.line_boxes = []  # (x0, 너비, 밑줄 y)
        tr = ls_px / sz
        for li, (a, b) in enumerate(lines):
            top = top0 + li * lh
            base_y = C.line_baseline(top, lh, f)
            x = QX
            for i in range(a, b):
                sp = C.text_sprite(toks[i], f, color, tracking=tr)
                self.items.append((sp, x, base_y, top + 0.75 * lh))
                x += widths[i] + (space if i < b - 1 else 0)
            self.line_boxes.append((QX, x - QX, top + lh - 0.02 * sz))
        self.full = Image.new("RGBA", (W, QA_H), (0, 0, 0, 0))
        for sp, x, by, _ in self.items:
            _put(self.full, sp, x, by)

    def stamp(self, T, i):
        """i 번째 낱말의 (크기, 투명도) — 크게(1.3) 찍혀 제자리(1)로."""
        t0 = self.t0s[i]
        k = C.prog(T, t0, t0 + self.sdur)
        o = C.prog(T, t0, t0 + self.sdur * 0.45)
        return 1.3 - 0.3 * C.ease_out(k), o

    def visible(self, T):
        return bool(self.t0s) and T >= self.t0s[0]

    def image(self, T, ul_frac=0.0, ul_color=None) -> Image.Image:
        if T >= self.done_t:
            img = self.full if ul_frac <= 0 else self.full.copy()
        else:
            img = Image.new("RGBA", (W, QA_H), (0, 0, 0, 0))
            for i, (sp, x, by, oy) in enumerate(self.items):
                s, o = self.stamp(T, i)
                if o <= 0:
                    continue
                if abs(s - 1) > 1e-3:
                    _put(img, sp.scaled(s), x, oy + (by - oy) * s, o)
                else:
                    _put(img, sp, x, by, o)
        if ul_frac > 0 and ul_color is not None:
            d = ImageDraw.Draw(img)
            total = sum(w for _, w, _ in self.line_boxes)
            left = total * ul_frac
            for x0, w, y in self.line_boxes:
                if left <= 0:
                    break
                ww = min(w, left)
                if ww >= 0.5:
                    d.rectangle([x0, y, x0 + ww - 1, y + 6], fill=C.col(ul_color))
                left -= w
        return img


class Design:
    key, kind, size = "질문", "shorts", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        P, m, cues = self.P, ctx.meta, ctx.cues
        self.dur = ctx.dur
        n = len(cues)

        # ---- 질문 둘 · 전환 시각 ----
        q1w, q2i, self.q1_said = self._pick_questions()
        self.q2_cue = q2i
        self.t_q2 = cues[q2i]["start"] if q2i is not None else None
        if ctx.turn_line is not None:
            self.t_split = cues[ctx.turn_line]["start"]
        else:
            self.t_split = self.t_q2
        if self.t_split is not None and not (0.3 < self.t_split < self.dur - 0.3):
            self.t_split = None
        self.t_close = self.t_q2 if self.t_q2 is not None else self.t_split

        # 핵심 문장 묶음 (붙어 있는 줄은 하나로) — 켜짐·꺼짐 시각은 자막 줄과 같이 LEAD 만큼 먼저
        groups = []
        for i in sorted(set(ctx.key_lines)):
            if groups and i == groups[-1][1] + 1:
                groups[-1][1] = i
            else:
                groups.append([i, i])
        self.key_iv = []
        for a, b in groups:
            on = cues[a]["start"] - LEAD
            off = cues[b + 1]["start"] - LEAD if b + 1 < n else self.dur
            self.key_iv.append((on, off))

        # 자막 판이 비키는 구간 (둘째 질문을 말하는 동안 — 머리판이 곧 자막)
        if q2i is not None:
            self.cap_hide = (cues[q2i]["start"] - LEAD,
                             cues[q2i + 1]["start"] - LEAD if q2i + 1 < n else self.dur + 10)
        else:
            self.cap_hide = None

        # ---- 질문 조각 ----
        qf, qls, ink = P["qf"], P["qls"], P["ink"]
        han = C.font(qf, 88).getlength("가")
        if q1w:
            step = min(0.42, 1.26 / max(1, len(q1w) - 1))
            t0s = [-0.1 + i * step for i in range(len(q1w))]
            self.q1 = _Question(q1w, qf, 112, 10 ** 6, 80, qls, ink, t0s, 0.3)
        else:
            self.q1 = None
        if q2i is not None:
            q2w = [(_clean(w[0]), w[1], w[2]) for w in cues[q2i]["words"] if _clean(w[0])]
            self.q2 = _Question(q2w, qf, 88, 9 * han, 64, qls, ink, [w[1] - 0.04 for w in q2w], 0.26) if q2w else None
        else:
            self.q2 = None
        self._q_sig, self._q_img = None, None

        # ---- 바탕 (머리판 · 머리줄 · 맨 아래 띠) ----
        self.tpl_bare = self._template(rules=False)
        self.tpl = self._template(rules=True)
        # 영상 위 그늘: 위(머리판 그림자 + 어둠) · 아래(어둠 그라데이션)
        vtop = C.vgradient((W, 90), "rgba(0,0,0,.22)", "rgba(0,0,0,0)")
        self.board_shadow = _erf_strip(W, 72, 10, 17, 0.30)
        top = Image.new("RGBA", (W, 90), (0, 0, 0, 0))
        top.alpha_composite(vtop)
        top.alpha_composite(self.board_shadow, (0, 0))
        self.vtop = vtop
        self.vtop_shadow = top
        sh = 1761 - 1420
        shade = Image.new("RGBA", (W, sh), (0, 0, 0, 0))
        g1 = C.vgradient((W, int(sh * 0.55)), "rgba(13,12,12,0)", "rgba(13,12,12,.55)")
        g2 = C.vgradient((W, sh - g1.height), "rgba(13,12,12,.55)", "rgba(13,12,12,1)")
        shade.paste(g1, (0, 0))
        shade.paste(g2, (0, g1.height))
        self.vshade = shade

        # ---- 자막 판 ----
        self._box_cache = {}
        self._cap_cache = {}
        self.bar_full = self._cap_bar()

        # ---- 진행 표시 ----
        self.track = _pill(PTR_W if self.t_split is not None else QW, PTR_H, P["track"])
        self.fill = _pill(PTR_W if self.t_split is not None else QW, PTR_H, P["fill"])
        self.dot = _dot(14, P["acc"])
        fl = C.font("sans_b", 27)
        self.plabs = [C.text_sprite(t, fl, P["ink"], tracking=-0.2 / 27) for t in LABELS]
        self.plab_base = C.line_baseline(PLAB_Y, 27, fl)

        # ---- 끝 화면 ----
        self._build_end()

    # ---------- 질문 고르기 ----------
    def _pick_questions(self):
        """돌려줌: (첫 질문 낱말들 [(t, s, e)], 둘째 질문 cue 번호 또는 None, 첫 질문을 말한 구간 또는 None)."""
        ctx, cues = self.ctx, self.ctx.cues
        qs = ctx.clip.get("questions") or []
        idx = []
        for q in qs:
            if isinstance(q, int) and 0 <= q < len(cues) and q not in idx and cues[q]["words"]:
                idx.append(q)
        idx = sorted(idx)[:2]
        if idx:
            ws = [(_clean(w[0]), w[1], w[2]) for w in cues[idx[0]]["words"] if _clean(w[0])]
            said = (ws[0][1], ws[-1][2]) if ws else None
            return ws, (idx[1] if len(idx) > 1 else None), said
        # 질문을 고르지 않았으면 — 제목을 걸고, 전환 문장이 물음표로 끝날 때만 바꾼다
        title = (ctx.meta.get("title") or ctx.meta.get("hook") or "").strip()
        toks = [_clean(t) for t in title.split() if _clean(t)]
        q2 = None
        if ctx.turn_line is not None and cues[ctx.turn_line]["text"].rstrip().rstrip(QUOTES).rstrip().endswith("?"):
            q2 = ctx.turn_line
        said = self._find_said(title)
        return [(t, None, None) for t in toks], q2, said

    def _find_said(self, text):
        """설교자가 그 말을 한 구간 (낱말 이어 붙여 글자가 같은 곳) — 없으면 None."""
        target = _norm(text)
        if not target:
            return None
        for c in self.ctx.cues:
            ws = c["words"]
            for i in range(len(ws)):
                acc = ""
                for j in range(i, len(ws)):
                    acc += _norm(ws[j][0])
                    if acc == target:
                        return (ws[i][1], ws[j][2])
                    if len(acc) >= len(target):
                        break
        return None

    # ---------- 미리 그리기 ----------
    def _template(self, rules: bool) -> Image.Image:
        P = self.P
        img = Image.new("RGB", (W, H), C.col(FOOT)[:3])
        d = ImageDraw.Draw(img, "RGBA")
        d.rectangle([0, 0, W - 1, BOARD_H - 1], fill=C.col(P["board"]))
        if P["edgeh"]:
            d.rectangle([0, BOARD_H - P["edgeh"], W - 1, BOARD_H - 1], fill=C.col(P["rule"]))
        self._mast(img)
        if rules:
            self._rules(img, 1.0, 1.0)
        return img

    def _mast(self, img):
        """머리줄: 「주일 말씀 | 설교 제목」 ……… 날짜."""
        P, m = self.P, self.ctx.meta
        label = m.get("label_ko") or "주일 말씀"
        title = m.get("sermon_title") or ""
        date = m.get("date") or ""
        size = 28
        while True:
            f, fb = C.font("sans_sb", size), C.font("sans_b", size)
            tr = -0.2 / size
            lw = C.text_w(label, f, tr) + ((16 + 2 + 16 + C.text_w(title, fb, tr)) if title else 0)
            dw = C.text_w(date, f, tr) if date else 0
            if lw + dw + (24 if date else 0) <= QW or size <= 20:
                break
            size -= 1
        base = C.line_baseline(130, 40, f)
        C.paste(img, C.text_sprite(label, f, P["sub"], tracking=tr), QX, base)
        if title:
            x = QX + C.text_w(label, f, tr) - 0.2 + 16
            bar = Image.new("RGBA", (2, 24), C.col(P["sub"])[:3] + (int(255 * 0.6),))
            img.paste(bar, (int(round(x)), int(round(base + 3 - 24))), bar)
            C.paste(img, C.text_sprite(title, fb, P["ink"], tracking=tr), x + 2 + 16, base)
        if date:
            C.paste(img, C.text_sprite(date, f, P["sub"], tracking=tr), QX + QW, base, anchor="r")

    def _rules(self, img, r1, r2):
        P = self.P
        d = ImageDraw.Draw(img, "RGBA")
        rc = C.col(P["rule"])
        if r1 > 0 and QW * r1 >= 1:
            d.rectangle([QX, 186, QX + QW * r1 - 1, 186 + P["r1h"] - 1], fill=rc)
        if P["r2op"] > 0 and r2 > 0 and QW * r2 >= 1:
            d.rectangle([QX, 194, QX + QW * r2 - 1, 194], fill=rc[:3] + (int(rc[3] * P["r2op"]),))

    def _cap_box(self, bh: int):
        """자막 판(그림자 포함) — 높이마다 한 번. 돌려줌 (그림, 판 왼쪽 위가 그림 안 어디인지)."""
        if bh in self._box_cache:
            return self._box_cache[bh]
        P = self.P
        mg = 64
        img = Image.new("RGBA", (CAP_W + mg * 2, bh + mg * 2), (0, 0, 0, 0))
        img.alpha_composite(C.drop_shadow(img.size, (mg, mg, mg + CAP_W, mg + bh), P["capr"], (0, 10), 15,
                                          "rgba(0,0,0,.32)"))
        body = Image.new("RGBA", (CAP_W, bh), C.col(P["capbg"]))
        outer = C.rounded_mask(CAP_W, bh, P["capr"])
        if P["capbd"]:
            b = P["capbd"]
            edge = Image.new("RGBA", (CAP_W, bh), C.col(P["capbdc"]))
            inner = Image.new("L", (CAP_W, bh), 0)
            inner.paste(C.rounded_mask(CAP_W - 2 * b, bh - 2 * b, max(0, P["capr"] - b)), (b, b))
            edge.paste(body, (0, 0), inner)
            body = edge
        from PIL import ImageChops
        body.putalpha(ImageChops.multiply(body.getchannel("A"), outer))
        img.alpha_composite(body, (mg, mg))
        self._box_cache[bh] = (img, mg)
        return self._box_cache[bh]

    def _cap_bar(self):
        """핵심 문장 띠 — 판 안쪽 위 8px, 둥근 모서리에 잘린 모양."""
        P = self.P
        b = P["capbd"]
        iw = CAP_W - 2 * b
        mask = C.rounded_mask(iw, CAP_H - 2 * b, max(0, P["capr"] - b)).crop((0, 0, iw, 8))
        bar = Image.new("RGBA", (iw, 8), C.col(P["acc"]))
        bar.putalpha(mask)
        return bar

    def _caption(self, i):
        """cue i 의 낱말 차오르는 자막 — 크기·줄 수는 core 규칙으로 고른다."""
        if i in self._cap_cache:
            return self._cap_cache[i]
        self._cap_cache = {k: v for k, v in self._cap_cache.items() if abs(k - i) <= 1}
        P, ctx = self.P, self.ctx
        key = i in ctx.key_lines
        base = 58 if key else 54
        inner = CAP_W - 2 * P["capbd"] - 2 * CAP_PAD
        toks = [w[0] for w in ctx.cues[i]["words"]] or [""]
        pick = None
        # 한 줄 기준폭(시안 13.4em·핵심 12.4em) → 판 너비 두 줄 → 글자 줄이기 → 세 줄
        for px, mw, nl in ([(base, (12.4 if key else 13.4) * base * 0.87, 2), (base, inner, 2)]
                           + [(s, inner, 2) for s in (50, 46, 42)] + [(s, inner, 3) for s in (46, 42, 38, 34)]):
            f = C.font("sans_b", px)
            ws = [C.text_w(t, f, -0.5 / px) for t in toks]
            if C.split_lines(toks, ws, f.getlength(" "), mw, nl):
                pick = (px, mw, nl)
                break
        px, mw, nl = pick or (34, inner, 3)
        style = dict(key="sans_b", sizes=[px], line_ratio=1.34, max_w=mw, tracking=-0.5 / px,
                     dim=P["capdim"], ink=P["capink"], accent=P["hl"], underline=0, max_lines=nl)
        kc = C.KaraokeCaption(ctx.cues[i]["words"], style)
        self._cap_cache[i] = kc
        return kc

    def _build_end(self):
        P, m = self.P, self.ctx.meta
        qf, qls = P["qf"], P["qls"]
        self.end = []  # (이름, 시작 시각, 조각 그림, x, y)
        # 「설교 전체 보기」
        fl = C.font("sans_b", 34)
        asc, desc = fl.getmetrics()
        lab = C.text_sprite("설교 전체 보기", fl, P["acct"], tracking=-0.2 / 34)
        lh = asc + desc
        img = Image.new("RGBA", (int(44 + 18 + lab.w + 8), lh), (0, 0, 0, 0))
        ImageDraw.Draw(img).rectangle([0, (lh - 4) // 2, 43, (lh - 4) // 2 + 3], fill=C.col(P["acc"]))
        _put(img, lab, 44 + 18, asc)
        self.end.append(("lab", 0.42, img, QX, 640))
        # 설교 제목 (칸 너비에 맞춰 줄이고, 너무 작아지면 두 줄)
        title = m.get("sermon_title") or m.get("title") or ""
        y = 702
        if title:
            toks = title.split()
            size = 112
            f = C.font(qf, size)
            ws = [C.text_w(t, f, qls / size) + qls for t in toks]
            sp = f.getlength(" ") + qls
            tot = sum(ws) + sp * (len(toks) - 1)
            lines = [(0, len(toks))]
            if tot > QW:
                size = int(size * QW / tot)
                if size < 72 and len(toks) > 1:
                    size = 112
                    lines = _lines_n(toks, ws, sp, 2) or lines
            while True:
                f = C.font(qf, size)
                ws = [C.text_w(t, f, qls / size) + qls for t in toks]
                sp = f.getlength(" ") + qls
                if max(sum(ws[a:b]) + sp * (b - a - 1) for a, b in lines) <= QW or size <= 30:
                    break
                size -= 2
            lh = 1.2 * size
            img = Image.new("RGBA", (W, int(math.ceil(lh * len(lines))) + 4), (0, 0, 0, 0))
            wmax = 0
            for li, (a, b) in enumerate(lines):
                txt = " ".join(toks[a:b])
                _put(img, C.text_sprite(txt, f, P["ink"], tracking=qls / size), 0,
                     C.line_baseline(li * lh, lh, f))
                wmax = max(wmax, sum(ws[a:b]) + sp * (b - a - 1))
            img = img.crop((0, 0, int(math.ceil(wmax)) + 6, img.height))
            self.end.append(("tt", 0.52, img, QX, y))
            y += lh * len(lines)
        else:
            y += 134.4
        # 줄
        y += 45.6
        rule = Image.new("RGBA", (120, 3), C.col(P["rule"]))
        self.end.append(("rule", 0.72, rule, QX, y))
        y += 36
        for key, t0, fk, px, color, gap in (("sc", 0.78, "sans_sb", 42, P["sub"], 118),
                                            ("pr", 0.90, "sans_b", 46, P["ink"], 66),
                                            ("ch", 0.98, "sans_m", 38, P["sub"], 0)):
            txt = m.get({"sc": "scripture", "pr": "preacher", "ch": "church"}[key]) or ""
            if not txt:
                continue
            size = px
            while size > 24 and C.text_w(txt, C.font(fk, size)) > QW:
                size -= 2
            f = C.font(fk, size)
            asc, desc = f.getmetrics()
            sp = C.text_sprite(txt, f, color, tracking=(-0.3 if key == "pr" else -0.2) / size)
            img = Image.new("RGBA", (int(sp.w) + 8, asc + desc + 4), (0, 0, 0, 0))
            _put(img, sp, 0, asc)
            self.end.append((key, t0, img, QX, y))
            y += gap

    # ---------- 시각마다 ----------
    def _key_amt(self, T, a_in, b_in):
        v = 0.0
        for on, off in self.key_iv:
            v = max(v, min(C.prog(T, on, on + a_in), 1 - C.prog(T, off, off + b_in)))
        return v

    def _q_layer(self, T, outfade):
        """질문 칸 그림 (1080×270) — 바뀐 것이 없으면 앞 그림을 그대로."""
        P = self.P
        key_amt = self._key_amt(T, 0.35, 0.3)
        area = (1 - 0.32 * key_amt) * outfade
        if area <= 0.003:
            return None
        s1 = s2 = None
        q1, q2 = self.q1, self.q2
        if q1 is not None:
            if self.t_q2 is not None:
                ex = C.ease_in_out(C.prog(T, self.t_q2 - 0.36, self.t_q2))
                op1 = 1 - C.prog(T, self.t_q2 - 0.34, self.t_q2 - 0.04)
            else:
                ex, op1 = 0.0, 1.0
            if op1 > 0 and q1.visible(T):
                ul = 0.0
                if self.q1_said:
                    a, b = self.q1_said
                    ul = C.prog(T, a, b)
                s1 = ("full" if T >= q1.done_t else round(T, 3), round(-200 * ex), round(op1, 3), round(ul, 3))
        if q2 is not None and q2.visible(T):
            s2 = "full" if T >= q2.done_t else round(T, 3)
        if s1 is None and s2 is None:
            return None
        sig = (s1, s2, round(area, 3))
        if sig == self._q_sig:
            return self._q_img
        layer = None
        if s1 is not None:
            img = q1.image(T, s1[3], P["acc"])
            if s1[1]:
                img = img.crop((0, -s1[1], W, QA_H - s1[1]))
            layer = img if s1[2] >= 0.997 else C.with_opacity(img, s1[2])
        if s2 is not None:
            img = q2.image(T)
            if layer is None:
                layer = img
            else:
                layer = layer.copy()
                layer.alpha_composite(img)
        if area < 0.997:
            layer = C.with_opacity(layer, area)
        self._q_sig, self._q_img = sig, layer
        return layer

    def _video(self, T, src):
        ctx = self.ctx
        close = (self.t_close is not None and T >= self.t_close) or self._key_amt(T, 0.0, 0.0) > 0
        k = CLOSE if close else WIDE
        box = C.crop_box(ctx.src_w, ctx.src_h, W, VID_H, ctx.focus, VID_H / (1080 * WIDE), k / WIDE, 0.5,
                         FACE_Y["close" if close else "wide"], ctx.keep_in)
        return C.crop_resize(src, box, (W, VID_H))

    def _draw_caption(self, base, T):
        ctx, P, dur = self.ctx, self.P, self.dur
        cues = ctx.cues
        di = -1
        for i, c in enumerate(cues):
            if c["start"] - LEAD <= T:
                di = i
            else:
                break
        shown = di - 1 if (self.q2_cue is not None and di == self.q2_cue) else di
        intro = C.ease_out(C.prog(T, -0.12, 0.25))
        op = intro
        cap_y = 26 * (1 - intro)
        if self.cap_hide:
            t_in, t_out = self.cap_hide
            if T < t_out:
                op *= 1 - C.prog(T, t_in - 0.12, t_in + 0.08)
            else:
                op *= C.prog(T, t_out, t_out + 0.18)
        op *= 1 - C.prog(T, dur - 0.12, dur + 0.08)
        if op <= 0.003:
            return
        kc = self._caption(shown) if shown >= 0 else None
        bh = CAP_H
        if kc is not None:
            bh = max(CAP_H, int(math.ceil(kc.text_h + 2 * P["capbd"] + 12)))
        box, mg = self._cap_box(bh)
        top = CAP_BOTTOM - bh + cap_y
        # 핵심 문장 띠
        bar_w, bar_op = 0.0, 0.0
        for on, off in self.key_iv:
            w = C.ease_out(C.prog(T, on, on + 0.4))
            o = 1 - C.prog(T, off, off + 0.2)
            if w * o > bar_w * bar_op:
                bar_w, bar_op = w, o
        # 글자 (줄마다 아래에서 살짝 올라오며 나타남)
        txt = None
        if kc is not None:
            c = cues[shown]
            a = C.ease_out(C.prog(T, c["start"] - LEAD, c["start"] - LEAD + 0.18))
            if a > 0.003:
                txt = (kc.image(T), a, 14 * (1 - a))
        b = P["capbd"]
        if op >= 0.997:
            C.paste_img(base, box, CAP_X - mg, top - mg)
            if bar_w * bar_op > 0:
                bw = int(round(self.bar_full.width * bar_w))
                if bw >= 1:
                    C.paste_img(base, self.bar_full.crop((0, 0, bw, 8)), CAP_X + b, top + b, bar_op)
            if txt:
                img, a, dy = txt
                C.paste_img(base, img, W / 2 - kc.w / 2, top + bh / 2 - kc.text_h / 2 - kc.pad + dy, a)
            return
        grp = box.copy()
        if bar_w * bar_op > 0:
            bw = int(round(self.bar_full.width * bar_w))
            if bw >= 1:
                bar = self.bar_full.crop((0, 0, bw, 8))
                grp.alpha_composite(bar if bar_op >= 0.997 else C.with_opacity(bar, bar_op), (mg + b, mg + b))
        if txt:
            img, a, dy = txt
            x = int(round(mg + CAP_W / 2 - kc.w / 2))
            y = int(round(mg + bh / 2 - kc.text_h / 2 - kc.pad + dy))
            if x >= 0 and y >= 0:
                grp.alpha_composite(img if a >= 0.997 else C.with_opacity(img, a), (x, y))
        C.paste_img(base, grp, CAP_X - mg, top - mg, op)

    def _progress(self, base, T, pf):
        if pf <= 0.003:
            return
        P = self.P
        pin = C.ease_out(C.prog(T, 0.8, 1.3))
        if self.t_split is None:
            spans = [(QX, 0.0, self.dur)]
        else:
            spans = [(PTR_X[0], 0.0, self.t_split), (PTR_X[1], self.t_split, self.dur)]
        if pin > 0:
            for x, a, b in spans:
                tw = self.track.width * pin
                if tw < 1:
                    continue
                tr = self.track if pin >= 0.999 else self.track.resize((max(1, int(round(tw))), PTR_H), Image.BILINEAR)
                C.paste_img(base, tr, x, PTR_Y, pf)
                fp = C.prog(T, a, b)
                fw = int(round(self.fill.width * fp * pin))
                if fw >= 1:
                    fl = self.fill if pin >= 0.999 else self.fill.resize((max(1, int(round(tw))), PTR_H), Image.BILINEAR)
                    C.paste_img(base, fl.crop((0, 0, min(fw, fl.width), PTR_H)), x, PTR_Y, pf)
        if self.t_split is None:
            return
        pk = C.ease_in_out(C.prog(T, self.t_split - 0.1, self.t_split + 0.32))
        lin = C.prog(T, 0.85, 1.25)
        for sp, x, o in ((self.plabs[0], PLAB_X[0], lin * (1 - 0.58 * pk) * pf),
                         (self.plabs[1], PLAB_X[1], lin * (0.42 + 0.58 * pk) * pf)):
            C.paste(base, sp, x, self.plab_base, o)
        do = C.ease_out(C.prog(T, 1.0, 1.3)) * pf
        if do > 0.003:
            s = (0.4 + 0.6 * C.ease_back(C.prog(T, 1.0, 1.3))) * (1 + 0.5 * math.sin(math.pi * pk))
            im = self.dot
            if abs(s - 1) > 1e-3:
                n = max(1, int(round(im.width * s)))
                im = im.resize((n, n), Image.LANCZOS)
            C.paste_img(base, im, PDOT[0] + PDOT_STEP * pk - im.width / 2, PDOT[1] - im.height / 2, do)

    def _end(self, base, T):
        dur = self.dur
        for name, t0, img, x, y in self.end:
            a = C.ease_out(C.prog(T, dur + t0, dur + t0 + 0.38))
            if a <= 0.003:
                continue
            if name == "rule":
                w = int(round(img.width * a))
                if w >= 1:
                    C.paste_img(base, img.crop((0, 0, w, img.height)), x, y, a)
            elif name == "tt":
                s = 1.06 - 0.06 * a
                im = img
                if abs(s - 1) > 1e-3:
                    im = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.BILINEAR)
                C.paste_img(base, im, x + (img.width - im.width) / 2, y + 30 * (1 - a) + (img.height - im.height) / 2, a)
            else:
                C.paste_img(base, img, x, y + 24 * (1 - a), a)

    def frame(self, T: float, src: Image.Image) -> Image.Image:
        P, dur = self.P, self.dur
        r1 = C.ease_out(C.prog(T, -0.2, 0.4))
        r2 = C.ease_out(C.prog(T, -0.08, 0.5))
        steady_rules = r1 >= 0.9999 and r2 >= 0.9999
        base = (self.tpl if steady_rules else self.tpl_bare).copy()
        if not steady_rules:
            self._rules(base, r1, r2)

        # ---- 영상 · 그늘 ----
        base.paste(self._video(T, src), (0, VID_Y))
        down = C.ease_in_out(C.prog(T, dur - 0.05, dur + 0.6))  # 머리판이 내려온다
        if down <= 0:
            base.paste(self.vtop_shadow, (0, VID_Y), self.vtop_shadow)
        else:
            base.paste(self.vtop, (0, VID_Y), self.vtop)
        base.paste(self.vshade, (0, 1420), self.vshade)
        ImageDraw.Draw(base).rectangle([0, FOOT_Y, W - 1, H - 1], fill=C.col(FOOT))

        # ---- 자막 판 ----
        self._draw_caption(base, T)

        # ---- 끝 화면: 머리판이 내려와 덮는다 ----
        if down > 0:
            bh = BOARD_H + (BOARD_END - BOARD_H) * down
            d = ImageDraw.Draw(base)
            y1 = int(round(bh))
            d.rectangle([0, BOARD_H - max(1, P["edgeh"]), W - 1, y1 - 1], fill=C.col(P["board"]))
            if P["edgeh"]:
                d.rectangle([0, y1 - P["edgeh"], W - 1, y1 - 1], fill=C.col(P["rule"]))
            base.paste(self.board_shadow, (0, y1), self.board_shadow)

        # ---- 질문 ----
        outfade = 1 - C.prog(T, dur - 0.05, dur + 0.2)
        q = self._q_layer(T, outfade)
        if q is not None:
            base.paste(q, (0, int(round(QA_Y - 24 * (1 - outfade)))), q)

        # ---- 진행 표시 ----
        self._progress(base, T, outfade)

        # ---- 끝 화면 글 ----
        if T > dur:
            self._end(base, T)
        return base
