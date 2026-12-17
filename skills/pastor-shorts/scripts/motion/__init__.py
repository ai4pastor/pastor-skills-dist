"""움직이는 디자인 — 형식 목록 · 렌더 · 장면 정지 그림.

형식마다 모듈 하나(Design 클래스: key · kind · size · palettes · frame(T, 원본 프레임)).
"""
from __future__ import annotations

from importlib import import_module
from pathlib import Path
import time

from PIL import Image, ImageDraw

from . import core

# 형식 키 → (모듈, 종류). 이번 판에서 준비된 것만 READY 에 둔다.
DESIGNS = {
    "액자": ("d_frame", "shorts"),
    "말씀카드": ("d_card", "shorts"),
    "큰글자": ("d_kinetic", "shorts"),
    "질문": ("d_question", "shorts"),
    "한문장": ("d_quote", "shorts"),
    "방송": ("l_broadcast", "long"),
    "노트": ("l_notes", "long"),
}
READY = ["액자", "말씀카드", "큰글자", "질문", "한문장", "방송", "노트"]
# 옛 시안 번호(1.0) → (형식, 색 번호). 3(시네마틱)은 없어졌다 — 렌더 전에 여쭙는다.
LEGACY = {"1": ("액자", 0), "2": ("액자", 1), "4": ("말씀카드", 0)}
OUTRO = {"shorts": 3.0, "long": 20.0}


def design_class(key: str):
    mod, _ = DESIGNS[key]
    return import_module(f"{__name__}.{mod}").Design


def palette_index(key: str, spec) -> int:
    """'1'~'3' 또는 색 이름 → 0~2."""
    pals = design_class(key).palettes
    if spec in (None, ""):
        return 0
    s = str(spec).strip()
    if s.isdigit():
        return max(0, min(len(pals) - 1, int(s) - 1))
    for i, p in enumerate(pals):
        if p["name"].replace(" ", "") == s.replace(" ", ""):
            return i
    raise ValueError(f"「{key}」 형식에 「{s}」 색이 없습니다. 있는 색: " + ", ".join(p["name"] for p in pals))


def resolve(spec: str, kind: str = "shorts"):
    """--design 값 → [(형식, 색 번호 또는 None)]. 'all' = 그 종류의 준비된 형식 전부."""
    out = []
    for part in [p.strip() for p in str(spec).split(",") if p.strip()]:
        if part == "all":
            out += [(k, None) for k in READY if DESIGNS[k][1] == kind]
        elif part in LEGACY:
            out.append(LEGACY[part])
        elif part == "3":
            raise LookupError("옛 시안 3번(시네마틱)은 2.0 에서 없어졌습니다. 목사님께 새 형식 가운데 고르시게 여쭤 주세요: "
                              + ", ".join(k for k in READY if DESIGNS[k][1] == kind))
        elif part in DESIGNS:
            if part not in READY:
                raise LookupError(f"「{part}」 형식은 아직 준비 중입니다. 지금 쓸 수 있는 형식: " + ", ".join(READY))
            out.append((part, None))
        else:
            raise LookupError(f"「{part}」 형식이 없습니다. 쓸 수 있는 형식: " + ", ".join(READY))
    return out


def render(key: str, palette: int, ctx: core.Ctx, master: Path, dest: Path, ff: str, progress=None) -> dict:
    """master 를 처음부터 읽어 프레임마다 그리고 mp4 로 쓴다."""
    D = design_class(key)(ctx, palette)
    w, h = D.size
    # 다 그릴 때까지는 「_미완성」 이름으로 쓴다 — 도중에 멈춰도 완성본으로 오해하지 않게
    part = dest.with_name(dest.stem + "_미완성" + dest.suffix)
    reader = core.FrameReader(ff, master, ctx.src_w, ctx.src_h)
    writer = core.FrameWriter(ff, part, w, h, ctx.fps, master, ctx.total)
    n = int(round(ctx.total * ctx.fps))
    n_video = int(ctx.dur * ctx.fps)
    t0 = time.time()
    src = None
    try:
        for i in range(n):
            T = i / ctx.fps
            if i < n_video or src is None:
                nxt = reader.next()
                if nxt is not None:
                    src = nxt
            writer.write(D.frame(T, src))
            if progress and i % int(ctx.fps * 10) == 0:
                progress(i / n)
    finally:
        reader.close()
        writer.close()
    part.replace(dest)
    return {"frames": n, "seconds": round(time.time() - t0, 1)}


def still(key: str, palette: int, ctx: core.Ctx, T: float, src: Image.Image) -> Image.Image:
    return design_class(key)(ctx, palette).frame(T, src)


def grid_sheet(rows: list, col_labels: list, row_labels: list, path: Path, cell_w: int = 360):
    """그림 표 한 장 — rows[r][c] = 그림. 위에 장면 이름, 왼쪽에 형식·색 이름."""
    f = core.font("sans_sb", 26)
    fs = core.font("sans_m", 22)
    w0 = rows[0][0].width
    k = cell_w / w0
    ch = int(rows[0][0].height * k)
    lab_w = 200 if any(row_labels) else 0
    pad, top = 20, 56
    out = Image.new("RGB", (lab_w + pad + len(col_labels) * (cell_w + pad), top + len(rows) * (ch + pad) + pad),
                    (236, 233, 228))
    d = ImageDraw.Draw(out)
    for c, lab in enumerate(col_labels):
        x = lab_w + pad + c * (cell_w + pad)
        d.text((x + cell_w / 2, top / 2 + 4), lab, font=f, fill=(40, 36, 32), anchor="mm")
    for r, row in enumerate(rows):
        y = top + r * (ch + pad)
        if lab_w:
            for j, line in enumerate(str(row_labels[r]).split("\n")):
                d.text((pad, y + ch / 2 - 16 + j * 30), line, font=f if j == 0 else fs, fill=(40, 36, 32))
        for c, im in enumerate(row):
            out.paste(im.convert("RGB").resize((cell_w, ch), Image.LANCZOS), (lab_w + pad + c * (cell_w + pad), y))
    out.save(path)
    return path
