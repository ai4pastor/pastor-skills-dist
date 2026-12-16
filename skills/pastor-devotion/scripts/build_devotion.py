#!/usr/bin/env python3
"""「손으로 만지는 묵상」 6형식을 HTML 한 장으로 만든다 — Claude는 5일 내용 JSON만 쓴다.

    python3 build_devotion.py list
    python3 build_devotion.py check   --data <5일 JSON> --source <설교 파일 또는 원문>
    python3 build_devotion.py build   --design <형식> --palette <색> --data <5일 JSON> --source <설교 원문> --out <저장 경로>
    python3 build_devotion.py preview --data <5일 JSON> --source <설교 원문> [--open]

- 형식은 코드(reader)나 이름(말씀 읽기), 색은 번호(1~3)나 이름(두루마리)으로 준다.
- build·preview 는 먼저 check 를 돌리고, 하나라도 걸리면 아무것도 만들지 않는다.
  성경 구절·주일 말씀 발췌·한 주 발췌·낱말 메모는 설교 원문에 글자 그대로 있어야 한다.
- 본보기(templates/interactive/*.html)는 Claude가 읽을 필요가 없다 — 이 스크립트가 JSON만 갈아 끼운다.
- 같은 이름의 파일이 있으면 덮어쓰지 않고 _2, _3 … 을 붙인다.
- preview 는 임시 폴더에 6형식과 비교 페이지(미리보기.html)를 만든다 — 설교 파일 옆에는 아무것도 쓰지 않는다.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import hashlib
import html
import json
import re
import sys
import tempfile
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_quotes import check as quote_check, load_source  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

SKILL = Path(__file__).resolve().parents[1]
TEMPLATES = SKILL / "templates" / "interactive"

DESIGNS: dict[str, dict] = {
    "reader":  {"name": "말씀 읽기",   "palettes": ["두루마리", "청옥", "등불"],
                "for": "장년·어르신 — 책처럼 차분히 읽기 (낱말 메모·형광펜·천천히 읽기·본문 듣기·글자 크기)"},
    "memory":  {"name": "암송 카드",   "palettes": ["감람나무", "석류", "무지개"],
                "for": "어린이·청소년·가정 — 카드를 뒤집고 가리며 구절 외우기, 다섯 구절 복습"},
    "lectio":  {"name": "거룩한 읽기", "palettes": ["새벽 미명", "밤의 기도", "이슬"],
                "for": "장년·청년 — 읽기·머물기·듣기·응답·기도문·기도(시간을 정해) 한 걸음씩"},
    "quiz":    {"name": "복습 퀴즈",   "palettes": ["갈릴리 바다", "겨자씨", "포도나무"],
                "for": "어린이부·청소년부·소그룹 — 구절 퍼즐·설교 빈칸·도장판, 교회 TV로 함께"},
    "notes":   {"name": "묵상 노트",   "palettes": ["백합화", "성막", "광야"],
                "for": "청년·장년·구역 모임 — 질문마다 적고, 금요일에 「나의 한 주」로 모아 나누기"},
    "journey": {"name": "여정 지도",   "palettes": ["시온의 대로", "생수의 강", "별빛"],
                "for": "전교인·가정예배 — 길 위 다섯 정거장, 걸을수록 칠해지는 말씀길"},
}
SLIDES = ["poster", "classic", "narrative", "dawn", "journal", "liturgy", "card"]
WEEKDAYS = ["월", "화", "수", "목", "금"]

# 글자 수 상한 — 넘으면 화면이 깨진다. 시험 견본 tests/pastor-devotion/fixtures/days_max.json 이
# 모든 칸을 이 상한까지 채워 여섯 형식이 깨지지 않는 것을 확인한다 (상한을 올리면 견본도 다시 만들고 화면을 다시 볼 것).
TOP_LIMITS = {"series": 30, "sermon_title": 30, "cover_line1": 14, "cover_line2": 16,
              "cover_intro": 120, "cover_guide": 50, "week_quote": 160}
DAY_LIMITS = {"weekday": 1, "label": 10, "one_word": 4, "title_line1": 10, "title_line2": 13,
              "subhead": 60, "scripture": 130, "scripture_cite": 16, "cite_short": 12,
              "sermon_quote": 130, "key1": 22, "key2": 24, "med_p1": 140, "med_p2": 140,
              "app_headline": 28, "q1": 70, "q2": 70, "prayer": 170}
PHRASES = (2, 6, 30)        # 개수 최소·최대, 한 마디 글자 수
MEMORY_HIDE = (1, 6)
FOCUS_WORDS = (0, 3, 14, 70)  # 개수 최소·최대, 낱말 글자 수, 메모 글자 수
QUIZ_WORD = 8
PRAYER_LINES = (1, 4, 40)

JSON_BLOCK = re.compile(r'(<script type="application/json" id="devotion-data">)(.*?)(</script>)', re.S)
HTML_TAG = re.compile(r"<html\b[^>]*>")
TITLE_TAG = re.compile(r"<title>.*?</title>", re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)


# ── 검증 ─────────────────────────────────────────────────────────────
def _day_name(i: int) -> str:
    return f"{WEEKDAYS[i]}요일" if 0 <= i < 5 else f"{i + 1}일차"


def validate(data: object, source_text: str) -> dict:
    """5일 JSON을 검사한다. errors 가 하나라도 있으면 만들면 안 된다."""
    errors: list[str] = []
    warnings: list[str] = []

    def text_field(obj: dict, key: str, limit: int, where: str) -> str:
        val = obj.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{where} {key} — 비어 있거나 글자가 아닙니다")
            return ""
        if len(val) > limit:
            errors.append(f"{where} {key} — {len(val)}자, {limit}자 이하로 줄여 주세요")
        return val

    if not isinstance(data, dict):
        return {"ok": False, "errors": ["JSON 맨 바깥이 객체({ … })가 아닙니다"], "warnings": []}
    for key, limit in TOP_LIMITS.items():
        text_field(data, key, limit, "표지")

    days = data.get("days")
    if not isinstance(days, list) or len(days) != 5:
        errors.append("days — 월~금 다섯 날이 있어야 합니다")
        days = days if isinstance(days, list) else []

    grounded: list[tuple[str, str]] = []  # (어디, 원문에 그대로 있어야 할 글)
    if isinstance(data.get("week_quote"), str):
        grounded.append(("표지 week_quote(한 주 발췌)", data["week_quote"]))

    for i, day in enumerate(days[:5]):
        where = _day_name(i)
        if not isinstance(day, dict):
            errors.append(f"{where} — 객체({{ … }})가 아닙니다")
            continue
        for key, limit in DAY_LIMITS.items():
            text_field(day, key, limit, where)
        if day.get("weekday") not in (None, WEEKDAYS[i]) and isinstance(day.get("weekday"), str):
            errors.append(f"{where} weekday — 「{WEEKDAYS[i]}」이어야 합니다 (월~금 차례)")

        scripture = day.get("scripture") if isinstance(day.get("scripture"), str) else ""
        quote = day.get("sermon_quote") if isinstance(day.get("sermon_quote"), str) else ""
        if scripture:
            grounded.append((f"{where} scripture(성경 구절)", scripture))
        if quote:
            grounded.append((f"{where} sermon_quote(주일 말씀 발췌)", quote))

        # 끊어 읽기
        phrases = day.get("phrases")
        lo, hi, plen = PHRASES
        if not isinstance(phrases, list) or not all(isinstance(p, str) and p.strip() for p in phrases):
            errors.append(f"{where} phrases — 글자 목록이어야 합니다")
        else:
            if not lo <= len(phrases) <= hi:
                errors.append(f"{where} phrases — {len(phrases)}마디, {lo}~{hi}마디로 나눠 주세요")
            for p in phrases:
                if len(p) > plen:
                    errors.append(f"{where} phrases — 「{p[:12]}…」 {len(p)}자, 한 마디는 {plen}자 이하")
            if scripture and " ".join(phrases) != scripture:
                errors.append(f"{where} phrases — 공백 하나로 이으면 scripture 와 글자 그대로 같아야 합니다")

        # 가릴 낱말
        hide = day.get("memory_hide")
        tokens = scripture.split(" ") if scripture else []
        if not isinstance(hide, list) or not all(isinstance(h, str) and h for h in hide):
            errors.append(f"{where} memory_hide — 글자 목록이어야 합니다")
        else:
            if not MEMORY_HIDE[0] <= len(hide) <= MEMORY_HIDE[1]:
                errors.append(f"{where} memory_hide — {len(hide)}개, {MEMORY_HIDE[0]}~{MEMORY_HIDE[1]}개")
            for h in hide:
                if tokens and h not in tokens:
                    errors.append(f"{where} memory_hide — 「{h}」가 구절을 공백으로 나눈 낱말(문장부호 포함)과 같지 않습니다")
            if len(set(hide)) != len(hide):
                errors.append(f"{where} memory_hide — 같은 낱말이 두 번 있습니다")

        # 낱말 메모 — 메모는 설교 원문 문장 그대로
        fws = day.get("focus_words", [])
        fmin, fmax, wlen, nlen = FOCUS_WORDS
        if not isinstance(fws, list):
            errors.append(f"{where} focus_words — 목록이어야 합니다 (없으면 [])")
            fws = []
        if not fmin <= len(fws) <= fmax:
            errors.append(f"{where} focus_words — {len(fws)}개, {fmax}개 이하")
        for j, fw in enumerate(fws):
            tag = f"{where} focus_words[{j}]"
            if not isinstance(fw, dict):
                errors.append(f"{tag} — {{\"word\":…, \"note\":…}} 모양이어야 합니다")
                continue
            word, note = fw.get("word"), fw.get("note")
            if not isinstance(word, str) or not word.strip():
                errors.append(f"{tag}.word — 비어 있습니다")
            else:
                if len(word) > wlen:
                    errors.append(f"{tag}.word — {len(word)}자, {wlen}자 이하")
                if scripture and word not in scripture:
                    errors.append(f"{tag}.word — 「{word}」가 구절 안에 글자 그대로 없습니다")
            if not isinstance(note, str) or not note.strip():
                errors.append(f"{tag}.note — 비어 있습니다 (마땅한 원문 문장이 없으면 이 낱말을 빼 주세요)")
            else:
                if len(note) > nlen:
                    errors.append(f"{tag}.note — {len(note)}자, {nlen}자 이하")
                grounded.append((f"{tag}.note(낱말 메모)", note))

        # 빈칸 문제
        quiz = day.get("quiz")
        if not isinstance(quiz, dict):
            errors.append(f"{where} quiz — {{\"answer\":…, \"choices\":[…3개]}} 모양이어야 합니다")
        else:
            ans, choices = quiz.get("answer"), quiz.get("choices")
            if not isinstance(ans, str) or not ans.strip():
                errors.append(f"{where} quiz.answer — 비어 있습니다")
            else:
                if len(ans) > QUIZ_WORD:
                    errors.append(f"{where} quiz.answer — {len(ans)}자, {QUIZ_WORD}자 이하")
                if quote and ans not in quote:
                    errors.append(f"{where} quiz.answer — 「{ans}」가 sermon_quote 안에 글자 그대로 없습니다")
                elif quote and quote.count(ans) > 1:
                    errors.append(f"{where} quiz.answer — 「{ans}」가 발췌에 두 번 이상 나옵니다 — 빈칸 아닌 자리에서 답이 보이니, "
                                  "발췌에 한 번만 나오는 낱말로 골라 주세요")
            if (not isinstance(choices, list) or len(choices) != 3
                    or not all(isinstance(c, str) and c.strip() for c in choices)):
                errors.append(f"{where} quiz.choices — 보기 3개(글자)여야 합니다")
            else:
                if len(set(choices)) != 3:
                    errors.append(f"{where} quiz.choices — 보기가 겹칩니다")
                if isinstance(ans, str) and ans not in choices:
                    errors.append(f"{where} quiz.choices — 정답 「{ans}」가 보기에 없습니다")
                for c in choices:
                    if len(c) > QUIZ_WORD:
                        errors.append(f"{where} quiz.choices — 「{c}」 {len(c)}자, {QUIZ_WORD}자 이하")

        # 기도문 줄
        prayer = day.get("prayer")
        if isinstance(prayer, str) and prayer.strip():
            lines = [ln for ln in prayer.split("\n") if ln.strip()]
            pmin, pmax, plen2 = PRAYER_LINES
            if not pmin <= len(lines) <= pmax:
                errors.append(f"{where} prayer — {len(lines)}줄, {pmin}~{pmax}줄 (줄바꿈은 \\n)")
            for ln in lines:
                if len(ln) > plen2:
                    errors.append(f"{where} prayer — 한 줄 {len(ln)}자, {plen2}자 이하")
            if lines and lines[-1].strip().rstrip(".").endswith("아멘"):
                warnings.append(f"{where} prayer — 끝의 「아멘」은 디자인이 붙입니다 (빼 주세요)")

    # 원문 대조 — 목사님의 육성과 성경 본문은 한 글자도 지어내지 않는다
    if source_text.strip():
        result = quote_check(source_text, [g[1] for g in grounded])
        missing = {m["quote"]: m["missing_segments"] for m in result["missing"]}
        for where, text in grounded:
            if text in missing:
                seg = " / ".join(missing[text])[:60]
                errors.append(f"{where} — 설교 원문에 글자 그대로 없습니다: 「{seg}」")
    else:
        errors.append("설교 원문(--source)이 비어 있습니다 — 발췌를 대조할 수 없습니다")

    if days and all(isinstance(d, dict) and not d.get("focus_words") for d in days):
        warnings.append("다섯 날 모두 낱말 메모가 없습니다 — 괜찮지만, 원문에 풀이 문장이 있으면 넣어 주세요")
    return {"ok": not errors, "errors": errors, "warnings": warnings}


# ── 빌드 ─────────────────────────────────────────────────────────────
def resolve_design(value: str) -> str:
    v = value.strip().replace(" ", "")
    for code, meta in DESIGNS.items():
        if v == code or v == meta["name"].replace(" ", ""):
            return code
    if v in SLIDES:
        raise SystemExit(f"「{value}」는 슬라이드 시안입니다 — 본보기 HTML을 읽고 직접 만드는 길(SKILL.md Step 3)로 가세요")
    raise SystemExit(f"모르는 형식: {value} — list 로 형식 목록을 보세요")


def resolve_palette(code: str, value: str | int | None) -> int:
    if value is None or str(value).strip() == "":
        return 1
    v = str(value).strip()
    if v in ("1", "2", "3"):
        return int(v)
    names = [p.replace(" ", "") for p in DESIGNS[code]["palettes"]]
    if v.replace(" ", "") in names:
        return names.index(v.replace(" ", "")) + 1
    raise SystemExit(f"「{DESIGNS[code]['name']}」의 색은 {', '.join(DESIGNS[code]['palettes'])} (또는 1~3) 중 하나입니다")


def doc_id(data: dict) -> str:
    canon = json.dumps(data, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(canon.encode("utf-8")).hexdigest()[:10]


def _one_outside_comments(pattern: re.Pattern, src: str, what: str) -> re.Match:
    spans = [m.span() for m in COMMENT.finditer(src)]
    hits = [m for m in pattern.finditer(src)
            if not any(a <= m.start() < b for a, b in spans)]
    if len(hits) != 1:
        raise RuntimeError(f"본보기에서 {what} 를 정확히 하나 찾지 못했습니다 ({len(hits)}개)")
    return hits[0]


def render(code: str, palette: int, data: dict, mode: str = "build") -> str:
    tpl = TEMPLATES / f"{code}.html"
    if not tpl.exists():
        raise SystemExit(f"본보기가 없습니다: templates/interactive/{code}.html")
    src = tpl.read_text(encoding="utf-8")
    # JSON 안의 < > & 는 \\u 로 — </script> 나 <!-- 가 본문에 있어도 블록이 깨지지 않는다
    payload = json.dumps(data, ensure_ascii=False, indent=1)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    m = _one_outside_comments(JSON_BLOCK, src, "devotion-data 블록")
    src = src[:m.start(2)] + "\n" + payload + "\n" + src[m.end(2):]
    m = _one_outside_comments(HTML_TAG, src, "<html> 태그")
    doc = doc_id(data)
    if mode != "build":  # 미리보기에서 눌러 본 기록이 같은 기기의 최종본에 섞이지 않게
        doc = "p" + doc[1:]
    tag = f'<html lang="ko" data-palette="{palette}" data-mode="{mode}" data-doc="{doc}">'
    src = src[:m.start()] + tag + src[m.end():]
    m = _one_outside_comments(TITLE_TAG, src, "<title>")
    title = f"5일 묵상 — {data['cover_line1']} {data['cover_line2']} · {DESIGNS[code]['name']}"
    src = src[:m.start()] + "<title>" + html.escape(title, quote=False) + "</title>" + src[m.end():]
    return src


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for n in range(2, 100):
        cand = path.with_name(f"{path.stem}_{n}{path.suffix}")
        if not cand.exists():
            return cand
    raise SystemExit(f"같은 이름이 너무 많습니다: {path.name}")


def read_source(path: Path) -> str:
    """설교 원문 — extract_text 결과 JSON · 텍스트 · 또는 설교 원본 파일(.docx·.hwp·.pdf … — 추출 캐시를 쓴다)."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        return load_source(path)
    if suffix in (".txt", ".md"):
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "cp949"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                pass
        return raw.decode("utf-8", "replace")
    from extract_text import extract_cached  # 원고 파일이면 Step 0 에서 만든 캐시를 그대로 쓴다 (다시 변환하지 않음)
    return str(extract_cached(path).get("text") or "")


def load_inputs(args) -> tuple[dict, str, dict]:
    data = json.loads(Path(args.data).expanduser().read_text(encoding="utf-8"))
    source = read_source(Path(args.source).expanduser())
    return data, source, validate(data, source)


def cmd_list(_args) -> int:
    print(json.dumps({
        "interactive": [{"code": c, "name": m["name"], "palettes": m["palettes"], "for": m["for"]}
                        for c, m in DESIGNS.items()],
        "slides": SLIDES,
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args) -> int:
    _, _, report = load_inputs(args)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def cmd_build(args) -> int:
    code = resolve_design(args.design)
    palette = resolve_palette(code, args.palette)
    data, _, report = load_inputs(args)
    if not report["ok"]:
        print(json.dumps({"ok": False, "built": False, **report}, ensure_ascii=False, indent=2))
        return 1
    out = Path(args.out).expanduser()
    if out.suffix.lower() != ".html":
        out = out.with_suffix(".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out = unique_path(out)
    text = render(code, palette, data, args.mode)
    out.write_text(text, encoding="utf-8")
    print(json.dumps({"ok": True, "path": str(out), "design": code, "design_name": DESIGNS[code]["name"],
                      "palette": palette, "palette_name": DESIGNS[code]["palettes"][palette - 1],
                      "bytes": len(text.encode("utf-8")), "warnings": report["warnings"]},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_preview(args) -> int:
    data, _, report = load_inputs(args)
    if not report["ok"]:
        print(json.dumps({"ok": False, "built": False, **report}, ensure_ascii=False, indent=2))
        return 1
    outdir = Path(args.outdir).expanduser() if args.outdir else Path(tempfile.mkdtemp(prefix="devotion-preview-"))
    outdir.mkdir(parents=True, exist_ok=True)
    for code in DESIGNS:
        (outdir / f"{code}.html").write_text(render(code, 1, data, "preview"), encoding="utf-8")
    gallery_tpl = TEMPLATES / "_preview.html"
    gallery = outdir / "미리보기.html"
    meta = {"title": f"{data['cover_line1']} {data['cover_line2']}", "series": data.get("series", ""),
            "designs": [{"code": c, "name": m["name"], "palettes": m["palettes"], "for": m["for"]}
                        for c, m in DESIGNS.items()]}
    payload = json.dumps(meta, ensure_ascii=False).replace("<", "\\u003c")
    gsrc = gallery_tpl.read_text(encoding="utf-8")
    gsrc = re.sub(r'(<script type="application/json" id="preview-data">)(.*?)(</script>)',
                  lambda m: m.group(1) + payload + m.group(3), gsrc, count=1, flags=re.S)
    gallery.write_text(gsrc, encoding="utf-8")
    if args.open:
        webbrowser.open(gallery.resolve().as_uri())
    print(json.dumps({"ok": True, "preview": str(gallery), "folder": str(outdir),
                      "warnings": report["warnings"]}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="손으로 만지는 묵상 6형식 빌드")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="형식·색 목록")
    for name in ("check", "build", "preview"):
        p = sub.add_parser(name)
        p.add_argument("--data", required=True, help="5일 내용 JSON")
        p.add_argument("--source", required=True, help="설교 원문 — 설교 파일 그대로(.docx·.hwp·.pdf …) 또는 extract_text JSON·텍스트")
        if name == "build":
            p.add_argument("--design", required=True, help="형식 코드나 이름 (reader / 말씀 읽기 …)")
            p.add_argument("--palette", default=None, help="색 번호 1~3 또는 이름 (두루마리 …)")
            p.add_argument("--out", required=True, help="저장할 HTML 경로 — 있으면 _2 를 붙인다")
            p.add_argument("--mode", default="build", choices=["build", "preview", "demo"], help=argparse.SUPPRESS)
        if name == "preview":
            p.add_argument("--outdir", default=None, help=argparse.SUPPRESS)
            p.add_argument("--open", action="store_true", help="만든 뒤 브라우저로 연다")
    args = parser.parse_args(argv[1:])
    return {"list": cmd_list, "check": cmd_check, "build": cmd_build, "preview": cmd_preview}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
