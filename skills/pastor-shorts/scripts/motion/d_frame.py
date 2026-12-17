"""쇼츠 형식 「액자」 (시안 S1 금테 액자) — 가는 이중 테두리 속 설교자, 말한 낱말까지 차오르는 자막.

시작: 테두리가 위 가운데에서 양쪽으로 그려지고, 크게 뜬 제목이 위 자리로 올라간다(0~1.4초).
말하는 중: 낱말이 흐린 글자에서 진하게 차오른다 · 진행선 · 장 이름 · 본문·설교자 명판.
핵심 문장: 자막이 명조로 바뀌고 위아래 장식선, 영상이 아주 천천히 당겨진다.
끝(3초): 영상이 멈춰 바래고 「설교 전체 보기」 카드 + 본문 구절.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageEnhance

from . import core as C

W, H = 1080, 1920
WIN = (64, 396, 952, 820)            # x, y, w, h
HEIGHT_RATIO = 820 / (1080 * 1.62)   # 원본 높이의 몇 배를 창에 — 1080p 원본이면 1.62배 확대
PUSH = 1.045                         # 핵심 문장 동안 천천히 당겨 찍기
OUT_G, OUT_T, INN_G, INN_T = 16, 2, 7, 1
CAP_CY = 1402
TITLE_Y, TITLE_BIG_Y, TITLE_BIG = 246, 1046, 1.25
PROG_X, PROG_Y, PROG_W = 170, 1262, 740
INTRO_END = 1.41

PALETTES = [
    dict(name="네이비 금테", bg="#0D1830", bg_hi="#182A4E", band="#0F1C38",
         foot=("rgba(6,11,24,0)", "rgba(6,11,24,.7)"), foot_line=None,
         frame="#C9A86A", accent="#D4B47A", ink="#F4ECDD", sub="rgba(244,236,221,.80)", dim="rgba(244,236,221,.30)",
         track="rgba(201,168,106,.28)", track2="rgba(201,168,106,.6)", shadow="rgba(0,0,0,.55)",
         veil="rgba(6,10,22,.74)", card="#0F1C38", card_ink="#F4ECDD", card_sub="rgba(244,236,221,.78)"),
    dict(name="아이보리 버건디", bg="#EEE7DA", bg_hi="#F7F3EB", band="#F3EEE5",
         foot="#26211D", foot_line="#8C2A2A",
         frame="#3A312B", accent="#8C2A2A", ink="#26211D", sub="#5E5247", dim="rgba(38,33,29,.27)",
         track="rgba(58,49,43,.2)", track2="rgba(58,49,43,.5)", shadow="rgba(70,48,28,.22)",
         veil="rgba(24,18,14,.64)", card="#F6F1E8", card_ink="#26211D", card_sub="#5E5247"),
    dict(name="감람과 주홍", bg="#323D27", bg_hi="#465436", band="#36422A",
         foot=("rgba(22,28,16,0)", "rgba(22,28,16,.72)"), foot_line=None,
         frame="#D9C9A0", accent="#EE9B6E", ink="#F5EEDC", sub="rgba(245,238,220,.80)", dim="rgba(245,238,220,.30)",
         track="rgba(217,201,160,.28)", track2="rgba(217,201,160,.6)", shadow="rgba(8,12,4,.5)",
         veil="rgba(14,18,10,.72)", card="#36422A", card_ink="#F5EEDC", card_sub="rgba(245,238,220,.8)"),
]


def _rect(d, x0, y0, x1, y1, color):
    """[x0, x1) × [y0, y1) 칠하기 — 1픽셀보다 좁으면 건너뛴다(첫 프레임의 아주 짧은 선)."""
    if x1 - x0 >= 1 and y1 - y0 >= 1:
        d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=color)


def _hline(d, x0, x1, y, h, color):
    _rect(d, x0, y, x1, y + h, color)


class Design:
    key, kind, size = "액자", "shorts", (W, H)
    palettes = PALETTES

    def __init__(self, ctx: C.Ctx, palette: int = 0):
        self.ctx, self.P = ctx, PALETTES[palette]
        P, m = self.P, ctx.meta
        x, y, w, h = WIN
        self.dur = ctx.dur
        # 핵심 문장 구간 (붙어 있는 줄은 하나로)
        iv = []
        for i in sorted(ctx.key_lines):
            c = ctx.cues[i]
            if iv and i == iv[-1][2] + 1:
                iv[-1] = (iv[-1][0], c["end"], i)
            else:
                iv.append((c["start"], c["end"], i))
        self.key_iv = [(a, b) for a, b, _ in iv]
        self.turn = ctx.cues[ctx.turn_line]["start"] if ctx.turn_line is not None else None

        # ---- 배경 (그라데이션 · 아래 받침 · 창 그림자) ----
        bg = C.radial_bg((W, H), P["bg_hi"], P["bg"], (540, 768), (860, 1180)).convert("RGBA")
        if isinstance(P["foot"], tuple):
            bg.alpha_composite(C.vgradient((W, H - 1574), P["foot"][0], P["foot"][1], (0, 0.6)), (0, 1574))
        else:
            ImageDraw.Draw(bg).rectangle([0, 1574, W, H], fill=C.col(P["foot"]))
            if P["foot_line"]:
                ImageDraw.Draw(bg).rectangle([0, 1574, W, 1576], fill=C.col(P["foot_line"]))
        bg.alpha_composite(C.drop_shadow((W, H), (x, y, x + w, y + h), 0, (0, 26), 30, P["shadow"]))
        self.bg = bg.convert("RGB")

        # ---- 머리: 라벨 · 제목 · 부제 ----
        label = m.get("label_en", "SUNDAY SERMON")
        if label:
            f = C.font("latin", 30)
            self.label = C.text_sprite(label, f, P["accent"], tracking=0.34)
            self.label_w = self.label.w + 0.34 * 30  # CSS letter-spacing + padding-left
        else:
            f = C.font("serif_b", 28)
            self.label = C.text_sprite(m.get("label_ko", "주일 말씀"), f, P["accent"], tracking=0.2)
            self.label_w = self.label.w + 0.2 * 28
        self.label_base = C.line_baseline(140, 40, f)
        title = m.get("title", "")
        tsize = 88
        while tsize > 56 and C.text_w(title, C.font("serif_xb", tsize), -0.01) > 940:
            tsize -= 2
        self.title_f = C.font("serif_xb", tsize)
        self.title = C.text_sprite(title, self.title_f, P["ink"], tracking=-0.01)
        self.title_big = C.text_sprite(title, C.font("serif_xb", tsize * TITLE_BIG), P["ink"], tracking=-0.01)
        self.title_off = C.line_baseline(TITLE_Y - 52, 104, self.title_f) - TITLE_Y  # 줄 가운데 → 기준선
        hook = m.get("hook", "")
        hs = 36
        while hs > 26 and C.text_w(hook, C.font("serif_r", hs)) > 960:
            hs -= 2
        self.hook = C.text_sprite(hook, C.font("serif_r", hs), P["sub"]) if hook else None
        self.hook_base = C.line_baseline(306, 46.8, C.font("serif_r", hs))

        # ---- 조각: 모서리 · 마름모 ----
        k = 4
        cs = Image.new("RGBA", (14 * k, 14 * k), C.col(P["bg"]))
        dc = ImageDraw.Draw(cs)
        dc.rectangle([0, 0, 14 * k - 1, 14 * k - 1], outline=C.col(P["frame"]), width=int(1.5 * k))
        dc.rectangle([3 * k + int(1.5 * k), 3 * k + int(1.5 * k), 8 * k + int(1.5 * k), 8 * k + int(1.5 * k)],
                     fill=C.col(P["frame"]))
        self.corner = cs.resize((14, 14), Image.LANCZOS)
        g = OUT_G + 1
        self.corner_xy = [(x - g, y - g), (x + w + g, y - g), (x - g, y + h + g), (x + w + g, y + h + g)]
        self.dia = C.diamond(14, fill=P["frame"])
        self.dia_xy = [(540, y - OUT_G + 1), (540, y + h + OUT_G + 1)]

        # ---- 진행선 (가만히 있는 부분) ----
        pl = Image.new("RGBA", (PROG_W + 40, 40), (0, 0, 0, 0))
        dp = ImageDraw.Draw(pl)
        ox, oy = 20, 20  # 진행선 (PROG_X, PROG_Y) 이 이 그림의 (20, 20)
        dp.rectangle([ox, oy, ox + PROG_W - 1, oy + 1], fill=C.col(P["track"]))
        for tx in (0, PROG_W - 1):
            dp.rectangle([ox + tx, oy - 6, ox + tx + 1, oy + 7], fill=C.col(P["track2"]))
        if self.turn is not None:
            tx = PROG_X + PROG_W * self.turn / self.dur
            self.turn_x = tx
            td = C.diamond(16, fill=P["bg"], outline=P["accent"], width=1.5)
            pl.alpha_composite(td, (int(round(tx - PROG_X + ox - td.width / 2)), int(round(oy + 1 - td.height / 2))))
            self.turn_fill = C.diamond(11, fill=P["accent"])
            self.turn_big = C.diamond(16, fill=P["accent"], outline=P["accent"])
        self.prog_layer = pl

        # ---- 장 이름 · 명판 ----
        self.chaps = [self._chap_sprite(i + 1, ch["title"]) for i, ch in enumerate(ctx.chapters)]
        self.plaque = self._plaque_sprite()

        # ---- 끝 화면: 카드 · 구절 ----
        self.card = self._card_sprite()
        self.verse = self._verse_sprite()

        # ---- 자막 스타일 ----
        self.cap_style = dict(key="sans_sb", sizes=[54, 50, 46], line_ratio=1.37, max_w=760, tracking=-0.01,
                              dim=P["dim"], ink=P["ink"], accent=P["accent"], underline=4, ul_bottom=2)
        self.key_style = dict(self.cap_style, key="serif_b", sizes=[58, 54, 50], line_ratio=1.38, tracking=0,
                              ul_bottom=4)
        self._cap_cache = {}

        # ---- 시작이 끝난 뒤 늘 같은 바탕 ----
        st = self.bg.copy()
        self._chrome(st, 99.0)
        self.steady = st

    # ---------- 조각 만들기 ----------
    def _chap_sprite(self, no, title):
        P = self.P
        fn, ft = C.font("sans_sb", 20), C.font("sans_m", 27)
        tw = C.text_w(title, ft, 0.02)
        wdt = int(34 + 14 + tw + 8)
        img = Image.new("RGBA", (wdt * 3, 36 * 3), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([1, 3, 34 * 3 - 2, 3 + 34 * 3 - 3], outline=C.col(P["accent"]), width=int(1.5 * 3))
        img = img.resize((wdt, 36), Image.LANCZOS)
        d = ImageDraw.Draw(img)
        d.text((17, 18), str(no), font=fn, fill=C.col(P["accent"]), anchor="mm")
        x = 48
        base = C.line_baseline(0, 36, ft)
        for c in title:
            d.text((x, base), c, font=ft, fill=C.col(P["sub"]), anchor="ls")
            x += ft.getlength(c) + 0.02 * 27
        return img

    def _plaque_sprite(self):
        P, m = self.P, self.ctx.meta
        f = C.font("sans_m", 30)
        parts = [p for p in (m.get("scripture"), m.get("preacher")) if p]
        if not parts:
            return None
        gap = 20 + 7 + 20
        tw = sum(C.text_w(p, f) for p in parts) + gap * (len(parts) - 1)
        img = Image.new("RGBA", (int(tw) + 8, 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        base = C.line_baseline(0, 40, f)
        x = 4
        dm = C.diamond(7, fill=P["accent"])
        for i, p in enumerate(parts):
            if i:
                img.alpha_composite(dm, (int(x + 20 + 3.5 - dm.width / 2), int(base - 11 - dm.height / 2)))
                x += gap
            d.text((x, base), p, font=f, fill=C.col(P["sub"]), anchor="ls")
            x += C.text_w(p, f)
        return img

    def _card_sprite(self):
        P, m = self.P, self.ctx.meta
        cw, ch, mg = 780, 520, 90
        img = Image.new("RGBA", (cw + mg * 2, ch + mg * 2), (0, 0, 0, 0))
        img.alpha_composite(C.drop_shadow(img.size, (mg, mg, mg + cw, mg + ch), 0, (0, 24), 30, "rgba(0,0,0,.45)"))
        d = ImageDraw.Draw(img)
        d.rectangle([mg, mg, mg + cw - 1, mg + ch - 1], fill=C.col(P["card"]))
        fr = C.col(P["frame"])
        d.rectangle([mg + 14, mg + 14, mg + cw - 15, mg + ch - 15], outline=fr, width=2)
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).rectangle([mg + 24, mg + 24, mg + cw - 25, mg + ch - 25], outline=fr, width=1)
        img.alpha_composite(C.with_opacity(lay, 0.6))
        cx = mg + cw / 2
        # 「설교 전체 보기」 줄
        fk = C.font("sans_sb", 30)
        k = C.text_sprite("설교 전체 보기", fk, P["accent"], tracking=0.2)
        kw = k.w + 0.2 * 30
        acc = C.col(P["accent"])
        ky = mg + 93
        d.rectangle([cx - kw / 2 - 20 - 46, ky - 1, cx - kw / 2 - 20, ky], fill=acc)
        d.rectangle([cx + kw / 2 + 20, ky - 1, cx + kw / 2 + 20 + 46, ky], fill=acc)
        C.paste(img, k, cx - kw / 2 + 0.2 * 30, C.line_baseline(mg + 78, 30, fk))
        # 설교 제목
        title = m.get("sermon_title") or m.get("title", "")
        ts = 78
        while ts > 40 and C.text_w(title, C.font("serif_xb", ts)) > 700:
            ts -= 2
        ft = C.font("serif_xb", ts)
        C.paste(img, C.text_sprite(title, ft, P["card_ink"]), cx, C.line_baseline(mg + 142, 93.6, ft), anchor="c")
        # 장식선
        dy = mg + 269
        d.rectangle([cx - 5 - 14 - 72, dy - 1, cx - 5 - 14, dy], fill=fr)
        d.rectangle([cx + 5 + 14, dy - 1, cx + 5 + 14 + 72, dy], fill=fr)
        dm = C.diamond(10, fill=P["frame"])
        img.alpha_composite(dm, (int(cx - dm.width / 2), int(dy - dm.height / 2)))
        # 본문 · 설교자
        if m.get("scripture"):
            fs = C.font("serif_r", 38)
            C.paste(img, C.text_sprite(m["scripture"], fs, P["card_ink"]), cx, C.line_baseline(mg + 310, 49.4, fs),
                    anchor="c")
        who = " · ".join(p for p in (m.get("preacher"), m.get("church")) if p)
        if who:
            fp = C.font("sans_m", 30)
            ps = 30
            while ps > 22 and C.text_w(who, C.font("sans_m", ps)) > 700:
                ps -= 2
            fp = C.font("sans_m", ps)
            C.paste(img, C.text_sprite(who, fp, P["card_sub"]), cx, C.line_baseline(mg + 380, 39, fp), anchor="c")
        return C.Sprite(img, mg, mg, cw)

    def _verse_sprite(self):
        P, m = self.P, self.ctx.meta
        if not m.get("verse"):
            return None
        fq = C.font("serif_b", 44)
        toks = f"“{m['verse']}”".split(" ")
        widths = [fq.getlength(t) for t in toks]
        lines = C.split_lines(toks, widths, fq.getlength(" "), 780, 3) or [(0, len(toks))]
        lh = 62
        fr = C.font("sans_m", 28)
        hgt = lh * len(lines) + 10 + 34 + 10
        img = Image.new("RGBA", (780, int(hgt)), (0, 0, 0, 0))
        for i, (a, b) in enumerate(lines):
            C.paste(img, C.text_sprite(" ".join(toks[a:b]), fq, P["ink"]), 390, C.line_baseline(i * lh, lh, fq),
                    anchor="c")
        if m.get("verse_ref"):
            C.paste(img, C.text_sprite(m["verse_ref"], fr, P["accent"], tracking=0.04), 390,
                    C.line_baseline(lh * len(lines) + 10, 33.6, fr), anchor="c")
        return img

    # ---------- 그리기 ----------
    def _frame_lines(self, base, p_out, p_in):
        x, y, w, h = WIN
        lay = Image.new("RGBA", (w + 2 * OUT_G + 4, h + 2 * OUT_G + 4), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        ox, oy = x - OUT_G - 2, y - OUT_G - 2
        for g, t, p, color in ((OUT_G, OUT_T, p_out, C.col(self.P["frame"])),
                               (INN_G, INN_T, p_in, C.col(self.P["frame"])[:3] + (158,))):
            if p <= 0:
                continue
            fx, fy, fw, fh = x - g - ox, y - g - oy, w + 2 * g, h + 2 * g
            L = p * (fw + fh)
            a = min(L, fw / 2)
            b = C.clamp(L - fw / 2, 0, fh)
            c = C.clamp(L - fw / 2 - fh, 0, fw / 2)
            _hline(d, fx + fw / 2 - a, fx + fw / 2, fy, t, color)
            _hline(d, fx + fw / 2, fx + fw / 2 + a, fy, t, color)
            _rect(d, fx, fy, fx + t, fy + b, color)
            _rect(d, fx + fw - t, fy, fx + fw, fy + b, color)
            _hline(d, fx, fx + c, fy + fh - t, t, color)
            _hline(d, fx + fw - c, fx + fw, fy + fh - t, t, color)
        base.paste(lay, (ox, oy), lay)

    def _chrome(self, base, T):
        """테두리·모서리·마름모·라벨·부제·진행선 바탕 — 시작 화면 동안은 움직이고, 그 뒤엔 steady 에 한 번 그려 둔다."""
        self._frame_lines(base, C.ease_in_out(C.prog(T, 0.04, 0.95)), C.ease_in_out(C.prog(T, 0.16, 1.08)))
        for i, (cx, cy) in enumerate(self.corner_xy):
            k = C.ease_out(C.prog(T, 0.92 + i * 0.03, 1.2 + i * 0.03))
            if k > 0:
                im = self.corner.resize((max(1, round(14 * (0.6 + 0.4 * k))),) * 2, Image.LANCZOS) if k < 1 else self.corner
                C.paste_img(base, im.convert("RGBA"), cx - im.width / 2, cy - im.height / 2, k)
        for (cx, cy), k in zip(self.dia_xy, (C.ease_back(C.prog(T, 0, 0.16)), C.ease_back(C.prog(T, 0.9, 1.08)))):
            if k > 0.01:
                im = self.dia if abs(k - 1) < 1e-3 else self.dia.resize((max(1, round(self.dia.width * k)),) * 2,
                                                                         Image.LANCZOS)
                C.paste_img(base, im, cx - im.width / 2, cy - im.height / 2)
        # 라벨: 양옆 선이 안쪽에서 바깥으로 · 글자는 떠오름
        lab = C.ease_out(C.prog(T, 1.0, 1.38))
        if lab > 0:
            d = ImageDraw.Draw(base, "RGBA")
            fr = C.col(self.P["frame"])
            lw = 84 * lab
            left = 540 - self.label_w / 2 - 24
            right = 540 + self.label_w / 2 + 24
            d.rectangle([left - lw, 159, left, 160], fill=fr[:3] + (int(fr[3] * 0.9),))
            d.rectangle([right, 159, right + lw, 160], fill=fr[:3] + (int(fr[3] * 0.9),))
            C.paste(base, self.label, 540 - self.label_w / 2 + (self.label_w - self.label.w), self.label_base, lab)
        hk = C.ease_out(C.prog(T, 1.06, 1.4))
        if self.hook and hk > 0:
            C.paste(base, self.hook, 540, self.hook_base + (1 - hk) * 12, hk, anchor="c")
        low = C.ease_out(C.prog(T, 0.95, 1.4))
        C.paste_img(base, self.prog_layer, PROG_X - 20, PROG_Y - 20, low)
        if T >= INTRO_END:
            C.paste(base, self.title, 540, TITLE_Y + self.title_off, anchor="c")

    def _key_on(self, T, a_in, a_out, b_in, b_out):
        v = 0.0
        for a, b in self.key_iv:
            v = max(v, C.prog(T, a + a_in, a + a_out) * (1 - C.prog(T, b + b_in, b + b_out)))
        return v

    def _caption(self, T):
        ctx, dur = self.ctx, self.dur
        if T >= dur:
            i = len(ctx.cues) - 1
            op = 1 - C.prog(T, dur, dur + 0.3)
        else:
            i, cue = ctx.cue_at(T)
            op = 1.0
            if cue is None:
                i = ctx.last_started(T)
                if i < 0:
                    return None
                c = ctx.cues[i]
                op = 1 - C.prog(T, c["end"] + 0.35, c["end"] + 0.6)
        if op <= 0 or i < 0:
            return None
        if i not in self._cap_cache:
            self._cap_cache = {k: v for k, v in self._cap_cache.items() if abs(k - i) <= 1}
            style = self.key_style if i in ctx.key_lines else self.cap_style
            self._cap_cache[i] = C.KaraokeCaption(ctx.cues[i]["words"], style)
        return i, op, self._cap_cache[i]

    def frame(self, T: float, src: Image.Image) -> Image.Image:
        P, ctx, dur = self.P, self.ctx, self.dur
        x, y, w, h = WIN
        intro = T < INTRO_END
        base = self.bg.copy() if intro else self.steady.copy()
        outro = C.prog(T, dur, dur + 0.6)

        # ---- 영상 창 ----
        push = 1
        if self.key_iv:
            push = 1 + (PUSH - 1) * C.ease_in_out(C.prog(T, self.key_iv[0][0], self.key_iv[-1][1]))
        box = C.crop_box(ctx.src_w, ctx.src_h, w, h, ctx.focus, HEIGHT_RATIO, push, 0.5, 0.33, ctx.keep_in)
        vid = C.crop_resize(src, box, (w, h))
        if outro > 0:
            vid = ImageEnhance.Color(vid).enhance(1 - 0.65 * outro)
            veil = Image.new("RGBA", (w, h), C.col(P["veil"]))
            vid = vid.convert("RGBA")
            vid.alpha_composite(C.with_opacity(veil, C.ease_out(outro)))
            vid = vid.convert("RGB")
        # 제목 띠 (시작 화면 — 창 안에서 올라가며 위 가장자리에서 잘린다)
        fly = C.ease_in_out(C.prog(T, 0.62, 1.3))
        cy = TITLE_BIG_Y + (TITLE_Y - TITLE_BIG_Y) * fly
        if intro:
            top = cy - 98 - y
            if top + 196 > 0:
                d = ImageDraw.Draw(vid)
                d.rectangle([0, top, w, top + 195], fill=C.col(P["band"]))
                fr = C.col(P["frame"])
                d.rectangle([18, top + 16, w - 19, top + 17], fill=fr)
                d.rectangle([18, top + 196 - 18, w - 19, top + 196 - 17], fill=fr)
        base.paste(vid, (x, y))

        if intro:
            self._chrome(base, T)
        low = C.ease_out(C.prog(T, 0.95, 1.4))

        # ---- 진행선 채움 · 꺾임표 ----
        pr = C.clamp(T / dur, 0, 1)
        d = ImageDraw.Draw(base, "RGBA")
        acc = C.col(P["accent"])
        acc_l = acc[:3] + (int(acc[3] * low),)
        if pr > 0 and low > 0:
            d.rectangle([PROG_X, PROG_Y, PROG_X + PROG_W * pr, PROG_Y + 1], fill=acc_l)
            hx = PROG_X + PROG_W * pr
            d.ellipse([hx - 5, PROG_Y - 4, hx + 5, PROG_Y + 6], fill=acc_l)
        if self.turn is not None and T >= self.turn:
            tp = C.prog(T, self.turn, self.turn + 0.5)
            s = 1 + 0.45 * math.sin(math.pi * tp)
            im = self.turn_fill
            if s > 1.01:
                big = self.turn_big
                im2 = big.resize((max(1, round(big.width * s)),) * 2, Image.LANCZOS)
                C.paste_img(base, im2, self.turn_x - im2.width / 2, PROG_Y + 1 - im2.height / 2)
            C.paste_img(base, im, self.turn_x - im.width / 2, PROG_Y + 1 - im.height / 2)

        # ---- 장 이름 · 명판 (핵심 문장 동안 비켜 줌) ----
        key_hide = self._key_on(T, -0.1, 0.25, 0.3, 0.7)
        cur = ctx.chapter_at(T)
        if cur and self.chaps:
            ci, ch = cur
            ch_in = C.ease_out(C.prog(T, ch["start"], ch["start"] + 0.45)) if ch["start"] > 0 else 1
            op = low * ch_in * (1 - key_hide) * (1 - outro)
            im = self.chaps[ci]
            C.paste_img(base, im, 540 - im.width / 2, 1284 + (1 - ch_in) * 10, op)
        if self.plaque is not None:
            C.paste_img(base, self.plaque, 540 - self.plaque.width / 2, 1512, low * (1 - key_hide))

        # ---- 자막 ----
        cap = self._caption(T)
        cap_h = 148
        if cap:
            i, op, kc = cap
            cue = ctx.cues[i]
            ap = 1.0 if cue["start"] < 0.05 else C.ease_out(C.prog(T, cue["start"] - 0.02, cue["start"] + 0.2))
            cap_h = kc.text_h
            img = kc.image(T)
            C.paste_img(base, img, 540 - kc.w / 2, CAP_CY - cap_h / 2 - kc.pad + (1 - ap) * 16, op * ap)

        # ---- 핵심 문장 장식선 ----
        k_on = 0.0
        for a, b in self.key_iv:
            k_on = max(k_on, C.ease_out(C.prog(T, a, a + 0.45)) * (1 - C.prog(T, b + 0.25, b + 0.6)))
        if k_on > 0:
            fr, ac = C.col(P["frame"]), C.col(P["accent"])
            for yy in (CAP_CY - cap_h / 2 - 20 + 7, CAP_CY + cap_h / 2 + 6 + 7):
                lw = 150 * k_on
                d.rectangle([540 - 5 - 16 - lw, yy - 1, 540 - 5 - 16, yy], fill=fr[:3] + (int(fr[3] * k_on),))
                d.rectangle([540 + 5 + 16, yy - 1, 540 + 5 + 16 + lw, yy], fill=fr[:3] + (int(fr[3] * k_on),))
                dm = C.diamond(10, fill=ac)
                C.paste_img(base, dm, 540 - dm.width / 2, yy - dm.height / 2, k_on)

        # ---- 끝 화면 ----
        if T > dur:
            cd = C.ease_out(C.prog(T, dur + 0.25, dur + 0.85))
            if cd > 0:
                sp = self.card
                C.paste_img(base, sp.img, 150 - sp.ox, 540 - sp.oy + (1 - cd) * 36, cd)
            vs = C.ease_out(C.prog(T, dur + 0.55, dur + 1.1))
            if self.verse is not None and vs > 0:
                C.paste_img(base, self.verse, 150, 1330 + (1 - vs) * 12, vs)

        # ---- 제목 (시작 화면: 크게 → 위 자리로) ----
        if intro:
            settle = C.ease_out(C.prog(T, 0, 0.22))
            big = TITLE_BIG * (0.94 + 0.06 * settle)
            k = big + (1 - big) * fly
            sp = self.title_big.scaled(k / TITLE_BIG)
            C.paste(base, sp, 540, cy + self.title_off * k, anchor="c")
        return base
