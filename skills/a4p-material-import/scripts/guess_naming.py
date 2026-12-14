#!/usr/bin/env python3
"""원고 폴더를 훑어 이름 꼴 · 설교 구분 · 설교 아닌 파일 · 날짜 없는 파일을 정리하고, 노트 이름 예시를 만든다.

    python3 scripts/guess_naming.py "{설교 폴더}" ["{설교 폴더 2}" …] [--limit 2000]
    python3 scripts/guess_naming.py "{폴더}" --labels '{"주일대예배": "대예배"}'  # 직접 정한 표시 글자로 이름 예시
    python3 scripts/guess_naming.py "{폴더}" --date-fallback file|text|none     # 날짜 없는 원고를 정한 뒤 다시
    python3 scripts/guess_naming.py "{폴더}" --default-kind 주일대예배            # 구분 단서 없는 원고를 이 구분으로
    python3 scripts/guess_naming.py "{자료 폴더}" --mode material                 # 자료 정리 — 노트 이름 예시 세 가지
    python3 scripts/guess_naming.py "{강의안 폴더}" --mode lecture                # 강의 정리 — 같은 세 가지(lectures.* 칸)

온보딩 STEP 2(분석 결과) · STEP 3(어떤 설교) · STEP 4(노트 이름 규칙)의 재료다. 목사님께 「파일명 규칙이
있으세요?」라고 묻지 않고, 파일을 먼저 읽어 「이렇게 정리돼 있습니다, 맞습니까?」로 확인받는다.
이름 예시는 정리(build_notes)와 **같은 코드**로 만든다 — 예시와 실제 노트 이름이 어긋나지 않는다.

읽기 전용이다(이름 예시용 본문 추출 캐시만 설정 홈에 남는다).
"""
from __future__ import annotations

from pathlib import Path
import argparse
import copy
import json
import re
import sys
import unicodedata
import urllib.parse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_notes import apply_pattern, note_name_values  # noqa: E402
from config_loader import default_config  # noqa: E402
from extract_bible_refs import BOOK_CHAPTER_RE  # noqa: E402
from extract_meta import (date_form, extract_meta, file_date, material_meta, parse_filename,  # noqa: E402
                          resolve_sermon_kind, split_date, text_date)
from extract_text import SUPPORTED, extract_cached, is_source, iter_sources  # noqa: E402
from note_utils import compare_key, sanitize_title, sidecar_reason  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

# 설교 구분 사전. 목회 현장은 청소년부·어린이부보다 대예배·수요·새벽 쪽이 훨씬 많다.
# 한 낱말이 여러 구분에 걸리면 **가장 긴 낱말**이 이긴다(「주일오후」는 주일대예배가 아니라 주일오후예배).
KIND_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("주일대예배", ("주일대예배", "대예배", "주일예배", "주일오전", "1부예배", "2부예배", "3부예배",
               "장년부", "장년", "전교인", "주일설교", "주일말씀", "주일")),
    ("주일오후예배", ("주일오후예배", "주일오후", "주일저녁", "오후예배", "저녁예배", "찬양예배")),
    ("수요기도회", ("수요기도회", "수요예배", "수요저녁", "수요설교", "수요")),
    ("새벽기도회", ("특별새벽기도회", "새벽기도회", "새벽기도", "새벽예배", "특새", "새벽")),
    ("금요기도회", ("금요기도회", "금요철야", "금요예배", "철야", "금요")),
    ("특별집회", ("부흥회", "사경회", "특별집회", "집회", "수련회")),
    ("청년부", ("청년부", "대학부", "대학청년부", "청년")),
    ("청소년부", ("청소년부", "중고등부", "중등부", "고등부", "학생부", "청소년")),
    ("어린이부", ("어린이부", "유년부", "유치부", "초등부", "주일학교", "아동부", "어린이")),
    ("심방·경조사", ("심방", "장례", "추도", "결혼", "임직", "돌잔치")),
    ("성경공부", ("성경공부", "제자훈련", "교리공부", "세미나", "강의")),
]
# 노트 이름에 쓸 한 글자 표시(추천). 원고에 이미 한 글자 표시가 있으면 그것을 먼저 쓴다.
SHORT_LABELS = {"주일대예배": "대", "주일오후예배": "오", "수요기도회": "수", "새벽기도회": "새",
                "금요기도회": "금", "특별집회": "특", "청년부": "청년", "청소년부": "청", "어린이부": "어",
                "심방·경조사": "심", "성경공부": "성"}
# 원고의 한 글자 표시 → 구분 (옛 버전과 같은 대·청·어·새·수 + 위 추천 글자)
SHORT_MARKER_KINDS = {label: kind for kind, label in SHORT_LABELS.items() if len(label) == 1}
# 예배·모임 이름으로 끝나는 낱말은 한 번만 나와도 구분 표시로 본다(제목 첫 낱말일 가능성이 낮다).
SERVICE_TAILS = ("예배", "기도회", "기도", "부", "설교", "말씀", "집회", "철야", "사경회", "부흥회", "수련회")
# 설교가 아닌 듯한 파일 — 이름 낱말
NON_SERMON_WORDS = ("주보", "광고", "공지", "회의록", "순서지", "예배순서", "안내문", "신청서", "명단", "예산",
                    "결산", "보고서", "계획서", "일정표", "출석부", "헌금", "콘티", "큐시트", "악보", "가사")
SUFFIX_LABELS = {".pptx": "파워포인트", ".ppt": "파워포인트", ".key": "키노트", ".xlsx": "엑셀", ".xls": "엑셀",
                 ".csv": "표(CSV)", ".jpg": "사진", ".jpeg": "사진", ".png": "사진", ".heic": "사진",
                 ".epub": "전자책", ".html": "웹 문서", ".htm": "웹 문서", ".pages": "Pages"}
YEAR_RE = re.compile(r"^(?:19|20)\d{2}(?:년)?$")
# 날짜 바로 뒤의 짧은 토큰 = 설교 구분 표시 후보
MARKER_RE = re.compile(r"^(?P<marker>[가-힣A-Za-z0-9]{1,6})(?P<sep>[\s_\-]+)")
EXAMPLES = 4
TEXT_DATE_CHECKS = 10
GENERIC_STEMS = {"untitled", "document", "문서", "새 문서", "제목 없음", "scan", "scanned", "image", "img"}

PATTERN_WITH_LABEL = "{yymmdd}_{label}_{title}_{main_passage}.md"
PATTERN_NO_LABEL = "{yymmdd}_{title}_{main_passage}.md"


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def clean_stem(path: Path) -> str:
    """정리(extract_meta.parse_filename)와 같은 모양의 이름 — 퍼센트 인코딩 풀기 · 금지 문자 공백."""
    raw = nfc(path.stem)
    if "%" in raw:
        raw = urllib.parse.unquote(raw)
    return sanitize_title(raw)


def kind_words() -> list[tuple[str, str]]:
    """(낱말, 구분) — 긴 낱말부터."""
    pairs = [(word, kind) for kind, words in KIND_PATTERNS for word in words]
    return sorted(pairs, key=lambda p: -len(p[0]))


def kind_match(text: str) -> tuple[str, str]:
    """글 안에 든 구분 낱말 중 가장 긴 것 — (구분, 낱말). 못 찾으면 ("", "")."""
    low = nfc(text).lower().replace(" ", "")
    for word, kind in kind_words():
        if word.lower() in low:
            return kind, word
    return "", ""


def kind_for(text: str) -> str:
    """폴더명·파일명 조각에서 설교 구분을 알아낸다. 못 찾으면 빈 문자열."""
    return kind_match(text)[0]


def dictionary_kind(token: str) -> str:
    """토큰이 사전 낱말 **그 자체**일 때의 구분(포함이 아니라 같음)."""
    if token in SHORT_MARKER_KINDS:
        return SHORT_MARKER_KINDS[token]
    key = nfc(token).lower()
    for word, kind in kind_words():
        if word.lower() == key:
            return kind
    return ""


def marker_kind(token: str) -> str:
    return dictionary_kind(token) or kind_for(token)


def is_service_word(word: str) -> bool:
    return word.endswith(SERVICE_TAILS)


def collect(folders: list[Path], limit: int) -> tuple[list[tuple[Path, Path]], bool]:
    """(뿌리 폴더, 파일) 목록. 숨김·잠금·구글 링크 파일은 뺀다."""
    out: list[tuple[Path, Path]] = []
    for folder in folders:
        if is_source(folder):
            out.append((folder.parent, folder))
            continue
        for path in sorted(iter_sources(folder)):  # Pages 꾸러미 폴더는 문서 하나
            if not is_source(path) or path.suffix.lower() not in SUPPORTED or sidecar_reason(path):
                continue
            out.append((folder, path))
            if len(out) >= limit:
                return out, True
    return out, False


def non_sermon_reason(path: Path, sermon_suffixes: set[str]) -> tuple[str, str]:
    """설교가 아닌 듯한 파일이면 (종류, 값) — ("word", "주보") / ("suffix", ".pptx"). 아니면 ("", "")."""
    stem = compare_key(path.stem)
    for word in NON_SERMON_WORDS:
        if word in stem:
            return "word", word
    if path.suffix.lower() not in sermon_suffixes:
        return "suffix", path.suffix.lower()
    return "", ""


def folder_layout(roots: list[Path]) -> dict:
    """원고 폴더 바로 아래 하위 폴더가 연도별인지, 구분(부서)별인지."""
    years: list[str] = []
    kind_folders: dict[str, str] = {}
    others: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        try:
            subs = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
        except OSError:
            continue
        for sub in subs:
            name = re.sub(r"^\d+[.\-]?\s+", "", nfc(sub.name)) if not YEAR_RE.match(nfc(sub.name)) else nfc(sub.name)
            if YEAR_RE.match(name):
                years.append(name)
            elif kind_for(name):
                kind_folders[nfc(sub.name)] = kind_for(name)
            else:
                others.append(nfc(sub.name))
    if len(years) >= 2 and kind_folders:
        layout = "연도·구분별"
    elif len(years) >= 2:
        layout = "연도별"
    elif kind_folders:
        layout = "구분(부서)별 — " + " · ".join(kind_folders)
    elif not (years or kind_folders or others):
        layout = "한 폴더"
    else:
        layout = "하위 폴더 — " + " · ".join(years + others[:5])
    return {"layout": layout, "years": years, "kind_folders": kind_folders, "other_folders": others[:10],
            "subfolders": len(years) + len(kind_folders) + len(others)}


def scan(rows: list[tuple[Path, Path]], sermon_suffixes: set[str]) -> dict:
    """1차: 이름만 본다 — 날짜 꼴 · 표시 후보(토큰과 뒤 구분 글자) · 폴더 구분 · 이름 속 구분 낱말 · 설교 아닌 파일."""
    files: list[dict] = []
    non_sermon: list[dict] = []
    marker_seen: dict[str, dict] = {}       # 토큰 → {count, structural, spaced}
    folder_kinds: dict[str, str] = {}       # 폴더 이름(번호 뗀) → 구분
    in_name_words: dict[str, str] = {}      # 이름 속 예배 이름 낱말 → 구분
    for root, path in rows:
        reason, value = non_sermon_reason(path, sermon_suffixes)
        if reason:
            non_sermon.append({"path": path, "reason": reason, "value": value})
            continue
        stem = clean_stem(path)
        split = split_date(stem)
        rest = split["rest"] if split["date"] else stem
        mm = MARKER_RE.match(rest)
        if mm:
            token = mm.group("marker")
            sep = mm.group("sep")
            seen = marker_seen.setdefault(token, {"count": 0, "structural": 0, "spaced": 0, "dated": 0})
            seen["count"] += 1
            seen["structural" if sep[0] in "_-" else "spaced"] += 1
            if split["date"]:
                seen["dated"] += 1
        for parent in list(path.parents)[:3]:
            name = re.sub(r"^\d+[.\-]?\s*", "", nfc(parent.name))
            hit = kind_for(name)
            if hit:
                folder_kinds[name] = hit
                break
        kind, word = kind_match(stem)
        if kind and is_service_word(word):
            in_name_words[word] = kind
        files.append({"root": root, "path": path, "stem": stem, "split": split,
                      "token": mm.group("marker") if mm else "", "token_sep": mm.group("sep")[0] if mm else ""})
    return {"files": files, "non_sermon": non_sermon, "marker_seen": marker_seen,
            "folder_kinds": folder_kinds, "in_name_words": in_name_words}


def accept_marker(token: str, seen: dict, folder_kind_values: set[str], spaced_letter_convention: bool) -> bool:
    """구분 표시로 인정할까 — 제목 첫 낱말을 표시로 잘못 읽지 않는 것이 먼저다.

    | 토큰                | 뒤가 _ · -        | 뒤가 띄어쓰기                                  |
    |---------------------|-------------------|------------------------------------------------|
    | 한 글자             | 인정              | 「날짜 글자 제목」이 날짜 있는 원고 절반 넘는 관례일 때만 |
    | 사전 낱말(대예배 …) | 인정(한 번도)      | 예배 이름 꼴이면 한 번도, 아니면 두 번            |
    | 폴더 구분과 같음     | 인정              | 인정                                            |
    | 그 밖(세 글자까지)   | 두 번 이상         | 인정 안 함                                      |

    띄어 쓴 한 글자는 「새 노래」·「새 하늘과 새 땅」·「참 포도나무」처럼 제목 첫 낱말인 일이 흔하다.
    """
    count, structural, spaced = seen["count"], seen["structural"], seen["spaced"]
    if BOOK_CHAPTER_RE.fullmatch(token):
        return False  # 「250122_롬15_1_제목」의 「롬15」 — 이름 속 구절이지 구분 표시가 아니다
    kind = marker_kind(token)
    if kind and kind in folder_kind_values and dictionary_kind(token):
        return True
    if len(token) == 1:
        if structural >= 1:
            return True
        return spaced_letter_convention and token in SHORT_MARKER_KINDS and spaced >= 2
    if dictionary_kind(token):
        return structural >= 1 or is_service_word(token) or count >= 2
    if re.fullmatch(r"\d+", token):
        return False
    return len(token) <= 3 and structural >= 2


def suggest_labels(kinds: list[str], markers_by_kind: dict[str, list[str]]) -> dict[str, str]:
    """구분마다 한 글자 표시 — 원고에 이미 쓰는 한 글자가 있으면 그것, 없으면 추천표, 겹치면 두 글자."""
    labels: dict[str, str] = {}
    used: set[str] = set()
    for kind in kinds:
        own = [m for m in markers_by_kind.get(kind, []) if len(m) == 1 and m not in used]
        candidates = own + [SHORT_LABELS.get(kind, "")] + [kind[:1], kind[:2], kind]
        for label in candidates:
            label = label.strip()
            if label and label not in used and not re.search(r"[_/\\:]", label):
                labels[kind] = label
                used.add(label)
                break
    return labels


def build_draft(scanned: dict, args: argparse.Namespace) -> dict:
    """원고 이름에서 읽은 규칙을 정리 설정 꼴로 — 이름 예시·구분별 편수를 정리와 같은 코드로 세기 위해."""
    folder_kinds = scanned["folder_kinds"]
    folder_kind_values = set(folder_kinds.values())
    # 「260104 대 새해 첫 주일」처럼 날짜 뒤에 한 글자를 띄어 쓰는 것이 이 목사님의 관례인가 —
    # 날짜 있는 원고의 절반 넘게 그 꼴이어야 한다(제목 첫 글자 「새 노래」와 가르기 위해).
    front_dated = [f for f in scanned["files"] if f["split"]["position"] == "front"]
    spaced_letters = sum(1 for f in front_dated if len(f["token"]) == 1 and f["token_sep"] not in ("_", "-"))
    spaced_letter_convention = bool(front_dated) and spaced_letters * 2 > len(front_dated)
    markers = [t for t, seen in scanned["marker_seen"].items()
               if accept_marker(t, seen, folder_kind_values, spaced_letter_convention)]
    markers.sort(key=lambda t: (-scanned["marker_seen"][t]["count"], t))
    marker_to_kind = {t: marker_kind(t) for t in markers if marker_kind(t)}
    for word, kind in scanned["in_name_words"].items():
        marker_to_kind.setdefault(word, kind)
    kinds: list[str] = []
    for kind in list(folder_kinds.values()) + [marker_to_kind[t] for t in markers if t in marker_to_kind] + \
            list(scanned["in_name_words"].values()):
        if kind and kind not in kinds:
            kinds.append(kind)
    if args.default_kind and args.default_kind not in kinds:
        kinds.append(args.default_kind)
    draft = default_config()
    draft["naming"].update({"target_markers": markers, "folder_to_target": dict(folder_kinds),
                            "target_from_folder": bool(folder_kinds), "date_from_filename": True})
    draft["sermon_kinds"].update({"enabled": bool(kinds), "values": kinds, "marker_to_kind": marker_to_kind,
                                  "default_kind": args.default_kind or ""})
    return draft


def form_label(split: dict, has_marker: bool) -> str:
    sep = {"_": "_", "-": "-"}.get(split.get("sep", ""), " ")
    if split["position"] == "front":
        return f"날짜{sep}구분{sep}제목" if has_marker else f"날짜{sep}제목"
    if split["position"] == "back":
        return "구분_제목_날짜" if has_marker else "제목_날짜"
    return "구분_제목" if has_marker else "제목만"


def read_text(path: Path) -> tuple[str, str]:
    """이름 예시용 본문 — (본문, 못 읽은 까닭). 정리 때와 같은 추출 캐시를 쓴다."""
    try:
        result = extract_cached(path)
    except Exception as exc:  # noqa: BLE001 — 예시 한 편을 못 읽어도 분석은 계속한다
        return "", f"본문을 읽지 못했습니다({type(exc).__name__})"
    text = str(result.get("text") or "")
    if not text.strip():
        warnings = " ".join(str(w) for w in (result.get("warnings") or []))
        if "pdf" in path.suffix.lower() or "scanned" in warnings:
            return "", "PDF·스캔 원고는 도구 설치 뒤에 본문 구절이 붙습니다"
        return "", "본문이 비어 있습니다"
    return text, ""


def option_config(draft: dict, labels: dict[str, str], pattern: str) -> dict:
    cfg = copy.deepcopy(draft)
    cfg["sermon_kinds"]["label_by_kind"] = {k: v for k, v in labels.items() if k in cfg["sermon_kinds"]["values"]}
    # 이름 틀도 그 선택지의 것으로 — 본문 자리가 있는 틀이면 이름 속 구절을 제목에서 떼어 정리와 같은 이름이 된다.
    cfg["naming"]["main_note_pattern"] = pattern
    return cfg


def sermon_examples(picks: list[dict], draft: dict, options: dict[str, tuple[str, dict]]) -> list[dict]:
    out = []
    for row in picks:
        path = row["path"]
        text, note = read_text(path)
        try:
            rel = path.relative_to(row["root"]).as_posix()
        except ValueError:
            rel = path.name
        # rel = 고른 폴더 기준 위치(「청소년부/빛과 소금.docx」) — 화면에는 이것을 보여 준다.
        entry: dict = {"file": path.name, "rel": rel, "form": row["form"]}
        names: dict[str, str] = {}
        for label, (pattern, cfg) in options.items():
            meta = extract_meta(path, text, cfg)
            names[label] = apply_pattern(pattern, note_name_values(meta))
            entry.update({"kind": meta.get("sermon_kind", ""), "date": meta.get("date", ""),
                          "date_source": meta.get("date_source", ""), "title": meta.get("title", ""),
                          "main_passage": meta.get("main_passage", "")})
        entry["names"] = names
        if note:
            entry["note"] = note
        out.append(entry)
    return out


def pick_examples(rows: list[dict], count: int) -> list[dict]:
    """구분마다 한 편 → 아직 안 나온 이름 꼴마다 한 편 → 날짜 없는 원고 한 편.

    모두 합쳐 count 편까지 — 단, 구분이 그보다 많으면 구분 수만큼(최대 6편). 꼴이 여럿이면 다른 꼴을 먼저 고른다.
    """
    kinds = list(dict.fromkeys(row["kind"] for row in rows if row["kind"]))
    limit = min(max(count, len(kinds)), 6)
    picks: list[dict] = []
    seen_paths: set[Path] = set()

    def take(row: dict) -> None:
        if row["path"] not in seen_paths and len(picks) < limit:
            picks.append(row)
            seen_paths.add(row["path"])

    forms_done: set[str] = set()
    for kind in kinds:
        same = [row for row in rows if row["kind"] == kind]
        fresh = [row for row in same if row["form"] not in forms_done]
        row = (fresh or same)[0]
        take(row)
        forms_done.add(row["form"])
    forms: dict[str, list[dict]] = {}
    for row in rows:
        forms.setdefault(row["form"], []).append(row)
    for form in sorted(forms, key=lambda f: -len(forms[f])):
        if form not in forms_done:
            take(forms[form][0])
            forms_done.add(form)
    if not any(not row["date"] for row in picks):
        for row in rows:
            if not row["date"]:
                take(row)
                break
    # 남은 자리는 아직 안 나온 파일 형식(한글·워드 …)부터 채운다 — 내 원고 여러 가지가 보이게.
    suffixes_done = {row["path"].suffix.lower() for row in picks}
    for row in rows:
        if row["path"].suffix.lower() not in suffixes_done:
            take(row)
            suffixes_done.add(row["path"].suffix.lower())
    for row in rows:
        take(row)
    return picks


def undated_report(rows: list[dict]) -> dict:
    undated = [row for row in rows if not row["date"]]
    if not undated:
        return {"count": 0, "recommended": ""}
    file_dates = {row["path"].name: file_date(row["path"]) for row in undated}
    distinct = {d for d in file_dates.values() if d}
    same_day = len(undated) >= 3 and len(distinct) == 1
    found: dict[str, str] = {}
    checked = 0
    for row in undated[:TEXT_DATE_CHECKS]:
        text, _note = read_text(row["path"])
        checked += 1
        date = text_date(text)
        if date:
            found[row["path"].name] = date
    if checked and len(found) * 2 >= checked:
        recommended = "text"
    elif not same_day and distinct:
        recommended = "file"
    else:
        recommended = ""
    report = {
        "count": len(undated),
        "examples": [row["path"].name for row in undated[:5]],
        "file_date_examples": dict(list(file_dates.items())[:5]),
        "file_dates_same_day": same_day,
        "text_dates": {"checked": checked, "found": len(found), "examples": dict(list(found.items())[:5])},
        "recommended": recommended,
        "choices": {"file": "파일 날짜(마지막으로 저장한 날)", "text": "원고 앞부분에 적힌 날짜", "": "날짜 없이"},
    }
    if same_day:
        report["note_same_day"] = (f"날짜 없는 원고 {len(undated)}편의 파일 날짜가 모두 같은 날({next(iter(distinct))})입니다 — "
                                   "옮기거나 내려받으며 바뀐 날짜일 수 있습니다.")
    return report


def analyze(folders: list[Path], args: argparse.Namespace) -> dict:
    base = default_config()
    sermon_suffixes = {f".{t}" for t in base["input"]["file_types"]}
    rows, truncated = collect(folders, args.limit)
    scanned = scan(rows, sermon_suffixes)
    draft = build_draft(scanned, args)
    if args.date_fallback is not None:
        draft["naming"]["date_fallback"] = "" if args.date_fallback == "none" else args.date_fallback
    markers = draft["naming"]["target_markers"]
    marker_set = set(markers)

    # 2차: 정리와 같은 코드(parse_filename · resolve_sermon_kind)로 한 편씩 — 구분별 편수 · 이름 꼴
    per_file: list[dict] = []
    for item in scanned["files"]:
        path = item["path"]
        parsed = parse_filename(path, draft)
        kind = resolve_sermon_kind(path, parsed.get("target", ""), draft)
        has_marker = bool(item["token"]) and item["token"] in marker_set
        per_file.append({"path": path, "root": item["root"], "date": parsed.get("date", ""),
                         "split": item["split"], "target": parsed.get("target", ""), "kind": kind,
                         "title": parsed.get("title", ""), "form": form_label(item["split"], has_marker)})

    # 이름 꼴 묶음
    forms: dict[str, dict] = {}
    for row in per_file:
        entry = forms.setdefault(row["form"], {"form": row["form"], "count": 0, "date_forms": {}, "examples": []})
        entry["count"] += 1
        df = date_form(row["split"]["raw"], row["split"]["position"])
        if df:
            entry["date_forms"][df] = entry["date_forms"].get(df, 0) + 1
        if len(entry["examples"]) < 2:
            entry["examples"].append(row["path"].name)
    name_forms = sorted(forms.values(), key=lambda e: -e["count"])

    # 실제로 원고가 한 편도 가지 않는 구분은 뺀다(다른 표시에 밀린 폴더 구분 · 제목 속 낱말로만 잡힌 구분) —
    # 「0편」을 목사님께 보이지 않고, 설정 검사가 막지 않게 그 구분을 가리키는 표시·폴더도 함께 뺀다.
    resolved = {row["kind"] for row in per_file if row["kind"]}
    keep = [k for k in draft["sermon_kinds"]["values"] if k in resolved or k == args.default_kind]
    if keep != draft["sermon_kinds"]["values"]:
        draft["sermon_kinds"]["values"] = keep
        draft["sermon_kinds"]["enabled"] = bool(keep)
        draft["sermon_kinds"]["marker_to_kind"] = {t: k for t, k in draft["sermon_kinds"]["marker_to_kind"].items()
                                                   if k in keep}
        scanned["folder_kinds"] = {f: k for f, k in scanned["folder_kinds"].items() if k in keep}
        scanned["in_name_words"] = {w: k for w, k in scanned["in_name_words"].items() if k in keep}
        draft["naming"]["folder_to_target"] = dict(scanned["folder_kinds"])
        draft["naming"]["target_from_folder"] = bool(scanned["folder_kinds"])

    # 구분 — 표시 여러 개를 한 구분으로 묶는다
    kinds_order = draft["sermon_kinds"]["values"]
    kind_rows: dict[str, dict] = {k: {"kind": k, "files": 0, "markers": [], "folders": []} for k in kinds_order}
    for token, kind in draft["sermon_kinds"]["marker_to_kind"].items():
        if kind in kind_rows and token not in kind_rows[kind]["markers"]:
            kind_rows[kind]["markers"].append(token)
    for folder, kind in scanned["folder_kinds"].items():
        if kind in kind_rows:
            kind_rows[kind]["folders"].append(folder)
    unknown: list[str] = []
    for row in per_file:
        if row["kind"] in kind_rows:
            kind_rows[row["kind"]]["files"] += 1
        else:
            unknown.append(row["path"].name)
    markers_by_kind = {k: v["markers"] for k, v in kind_rows.items()}
    labels = suggest_labels(kinds_order, markers_by_kind)
    for kind, row in kind_rows.items():
        row["label"] = labels.get(kind, "")
    kinds = sorted(kind_rows.values(), key=lambda r: -r["files"])

    # 날짜
    date_hits: dict[str, int] = {}
    for row in per_file:
        df = date_form(row["split"]["raw"], row["split"]["position"])
        if df:
            date_hits[df] = date_hits.get(df, 0) + 1
    date_kind = max(date_hits, key=lambda k: date_hits[k]) if date_hits else ""
    total = len(per_file)
    undated = undated_report(per_file)
    if args.date_fallback is None:
        draft["naming"]["date_fallback"] = undated.get("recommended", "")

    # 이름 예시 — 정리와 같은 코드로, 내 원고 몇 편
    options: dict[str, tuple[str, dict]] = {}
    if kinds_order:
        options["한 글자"] = (PATTERN_WITH_LABEL, option_config(draft, labels, PATTERN_WITH_LABEL))
        options["구분 이름"] = (PATTERN_WITH_LABEL, option_config(draft, {}, PATTERN_WITH_LABEL))
        if args.labels:
            options["직접 정하기"] = (PATTERN_WITH_LABEL, option_config(draft, args.labels, PATTERN_WITH_LABEL))
    options["넣지 않기"] = (PATTERN_NO_LABEL, option_config(draft, {}, PATTERN_NO_LABEL))
    examples = sermon_examples(pick_examples(per_file, args.examples), draft, options)

    non_sermon = scanned["non_sermon"]
    by_word: dict[str, int] = {}
    by_suffix: dict[str, int] = {}
    for item in non_sermon:
        bucket = by_word if item["reason"] == "word" else by_suffix
        bucket[item["value"]] = bucket.get(item["value"], 0) + 1

    all_suffix: dict[str, int] = {}
    for _root, path in rows:
        all_suffix[path.suffix.lower()] = all_suffix.get(path.suffix.lower(), 0) + 1

    suggested = {
        "naming.main_note_pattern": PATTERN_WITH_LABEL if kinds_order else PATTERN_NO_LABEL,
        "naming.fragment_note_pattern": "{title}.md",
        "naming.target_markers": markers,
        # 폴더 이름 → 정식 구분명. extract_meta 가 이 값을 그대로 구분으로 읽는다.
        "naming.folder_to_target": dict(scanned["folder_kinds"]),
        "naming.date_from_filename": True,
        "naming.target_from_folder": bool(scanned["folder_kinds"]),
        "naming.date_fallback": draft["naming"]["date_fallback"],
        "sermon_kinds.values": kinds_order,
        "sermon_kinds.marker_to_kind": draft["sermon_kinds"]["marker_to_kind"],
        "sermon_kinds.enabled": bool(kinds_order),
        "sermon_kinds.label_by_kind": {k: v for k, v in labels.items()},
        "input.exclude_words": sorted(by_word, key=lambda w: -by_word[w]),
    }
    if args.default_kind:
        suggested["sermon_kinds.default_kind"] = args.default_kind

    rejected = {t: s["count"] for t, s in scanned["marker_seen"].items() if t not in marker_set}
    samples = [{"file": row["path"].name, "date_kind": date_form(row["split"]["raw"], row["split"]["position"]) or "-",
                "marker": row["target"] or "-", "kind": row["kind"] or "-", "title": row["title"]}
               for row in per_file[:6]]
    return {
        "folders": [str(f) for f in folders],
        "files_scanned": len(rows),
        "truncated": truncated,
        "by_suffix": dict(sorted(all_suffix.items(), key=lambda kv: -kv[1])),
        "sermon_files": total,
        "name_forms": name_forms,
        "folder_layout": folder_layout(folders),
        "kinds": kinds,
        "unknown_kind": {"count": len(unknown), "examples": unknown[:5]},
        "non_sermon": {"count": len(non_sermon), "by_word": by_word,
                       "by_suffix": {f"{s} ({SUFFIX_LABELS.get(s, '기타')})": n for s, n in by_suffix.items()},
                       "examples": [item["path"].name for item in non_sermon[:6]],
                       "choices": ["빼고 정리(추천)", "자료 정리로 따로", "함께 정리"]},
        "undated": undated,
        "name_examples": examples,
        "label_options": {
            "한 글자": {"naming.main_note_pattern": PATTERN_WITH_LABEL, "sermon_kinds.label_by_kind": labels},
            "구분 이름": {"naming.main_note_pattern": PATTERN_WITH_LABEL, "sermon_kinds.label_by_kind": {}},
            "직접 정하기": {"naming.main_note_pattern": PATTERN_WITH_LABEL,
                       "sermon_kinds.label_by_kind": "구분마다 목사님이 정한 글자 — --labels 로 예시를 다시 만든다"},
            "넣지 않기": {"naming.main_note_pattern": PATTERN_NO_LABEL, "sermon_kinds.label_by_kind": {}},
        },
        # ── 옛 출력(세밀판 온보딩 · 시험이 읽는다) ──
        "date_kind": date_kind or None,
        "date_hits": date_hits,
        "date_ratio": round((total - undated["count"]) / total, 2) if total else 0.0,
        "files_without_date": undated["count"],
        "target_markers": markers,
        "marker_hits": {m: scanned["marker_seen"][m]["count"] for m in markers},
        "rejected_markers": rejected,
        "reject_reason": "제목 첫 낱말을 구분 표시로 잘못 읽지 않으려고, 사전에 없는 낱말은 「_」로 이어져 두 번 이상 "
                         "나올 때만, 한 글자는 「_」로 이어지거나 세 번 이상일 때만 표시로 봅니다.",
        "folder_to_kind": dict(scanned["folder_kinds"]),
        "sermon_kinds_detected": kinds_order,
        "sermon_kind_hits": {"폴더": dict(scanned["folder_kinds"]),
                             "파일명 표시": {t: k for t, k in draft["sermon_kinds"]["marker_to_kind"].items() if t in marker_set},
                             "파일명 낱말": dict(scanned["in_name_words"])},
        "pattern_options": {
            "구분 표시 글자를 파일명에": PATTERN_WITH_LABEL,
            "구분을 파일명에": "{yymmdd}_{kind}_{title}_{main_passage}.md",
            "짧은 표시를 파일명에": "{yymmdd}_{target}_{title}_{main_passage}.md",
            "구분 없이": PATTERN_NO_LABEL,
        },
        "suggested": suggested,
        "samples": samples,
    }


def material_analyze(folders: list[Path], args: argparse.Namespace, mode: str = "material") -> dict:
    """자료·강의 정리 — 노트 이름 세 가지(문서 제목 · 파일 이름 · 날짜_제목)를 내 파일로 보여 준다.

    강의(mode="lecture")는 같은 세 가지를 lectures.* 칸(제목 방식 · 이름 틀 · 날짜 방식)으로 낸다.
    """
    section = "lectures" if mode == "lecture" else "materials"
    base = default_config()
    suffixes = {f".{t}" for t in base[section]["file_types"]} & set(SUPPORTED)
    rows, truncated = collect(folders, args.limit)
    rows = [(root, path) for root, path in rows if path.suffix.lower() in suffixes]
    options = {
        "문서 제목": {f"{section}.title_source": "text", f"{section}.main_note_pattern": "{title}.md",
                   f"{section}.date_fallback": ""},
        "파일 이름": {f"{section}.title_source": "filename", f"{section}.main_note_pattern": "{title}.md",
                  f"{section}.date_fallback": ""},
        "날짜_제목": {f"{section}.title_source": "text", f"{section}.main_note_pattern": "{yymmdd}_{title}.md",
                  f"{section}.date_fallback": "file"},
    }
    examples = []
    generic = 0
    for _root, path in rows:
        stem = clean_stem(path)
        bare = split_date(stem)["rest"] if split_date(stem)["date"] else stem
        if bare.lower() in GENERIC_STEMS or re.fullmatch(r"[A-Za-z0-9 _\-.()]+", bare):
            generic += 1
    for _root, path in rows[:args.examples]:
        text, note = read_text(path)
        names: dict[str, str] = {}
        for label, values in options.items():
            cfg = default_config()
            for key, value in values.items():
                section, field = key.split(".", 1)
                cfg[section][field] = value
            meta = material_meta(path, text, cfg, section)
            names[label] = apply_pattern(cfg[section]["main_note_pattern"], note_name_values(meta))
        entry = {"file": path.name, "names": names}
        if note:
            entry["note"] = note
        examples.append(entry)
    recommended = "문서 제목" if rows and generic * 2 >= len(rows) else "파일 이름"
    by_suffix: dict[str, int] = {}
    for _root, path in rows:
        by_suffix[path.suffix.lower()] = by_suffix.get(path.suffix.lower(), 0) + 1
    return {
        "mode": mode,
        "folders": [str(f) for f in folders],
        "files_scanned": len(rows),
        "truncated": truncated,
        "by_suffix": dict(sorted(by_suffix.items(), key=lambda kv: -kv[1])),
        "generic_names": generic,
        "name_examples": examples,
        "options": options,
        "recommended": recommended,
        "why": ("파일 이름이 영어·번호 위주라 문서 첫 줄(제목줄)이 더 알아보기 쉽습니다"
                if recommended == "문서 제목" else "파일 이름에 이미 제목이 잘 적혀 있습니다"),
    }


def parse_labels(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    candidate = Path(raw).expanduser()
    text = candidate.read_text(encoding="utf-8") if candidate.is_file() else raw
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("--labels 는 {\"구분\": \"표시 글자\"} 꼴이어야 합니다")
    return {str(k): str(v).strip() for k, v in data.items()}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="원고 이름 꼴·설교 구분 분석과 노트 이름 예시")
    parser.add_argument("folders", nargs="+")
    parser.add_argument("--limit", type=int, default=2000, help="이름을 볼 파일 수 상한")
    parser.add_argument("--examples", type=int, default=EXAMPLES, help="이름 예시로 보여 줄 원고 수")
    parser.add_argument("--labels", help='직접 정한 표시 글자 JSON(또는 그 파일 경로) — {"주일대예배": "대예배"}')
    parser.add_argument("--date-fallback", choices=["file", "text", "none"],
                        help="이름에 날짜가 없는 원고 — file 파일 날짜 / text 원고 안 날짜 / none 날짜 없이")
    parser.add_argument("--default-kind", default="", help="구분 단서가 없는 원고를 이 구분으로 본다")
    parser.add_argument("--mode", choices=["sermon", "material", "lecture"], default="sermon")
    args = parser.parse_args(argv[1:])
    try:
        args.labels = parse_labels(args.labels)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": f"--labels 를 읽지 못했습니다: {exc}"}, ensure_ascii=False))
        return 2

    folders = [Path(f).expanduser() for f in args.folders]
    missing = [str(f) for f in folders if not f.exists()]
    if missing:
        print(json.dumps({"error": f"경로를 찾을 수 없습니다: {', '.join(missing)}"}, ensure_ascii=False))
        return 1

    if args.mode in ("material", "lecture"):
        result = material_analyze(folders, args, args.mode)
        if not result["files_scanned"]:
            result["error"] = "강의안 파일을 찾지 못했습니다" if args.mode == "lecture" else "자료 파일을 찾지 못했습니다"
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    result = analyze(folders, args)
    if not result["sermon_files"]:
        types = " / ".join(sorted(f".{t}" for t in default_config()["input"]["file_types"]))
        result["error"] = f"설교 파일({types})을 찾지 못했습니다"
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1
    parts: list[str] = []
    forms = result["name_forms"]
    parts.append("이름 꼴 " + " · ".join(f"「{f['form']}」 {f['count']}개" for f in forms[:4]) + ".")
    if result["kinds"]:
        parts.append("설교 구분 " + " · ".join(
            f"{k['kind']} {k['files']}편" + (f"(표시: {' · '.join(k['markers'])})" if k["markers"] else "")
            for k in result["kinds"]) + ".")
    else:
        parts.append("설교 구분(대예배·수요·새벽 등)은 찾지 못했습니다 — 목사님께 직접 여쭤보세요.")
    if result["unknown_kind"]["count"] and result["kinds"]:
        parts.append(f"구분 단서가 없는 원고 {result['unknown_kind']['count']}편 — 어느 구분으로 볼지 여쭤보세요(--default-kind).")
    if result["non_sermon"]["count"]:
        parts.append(f"설교가 아닌 듯한 파일 {result['non_sermon']['count']}개.")
    if result["undated"]["count"]:
        parts.append(f"이름에 날짜가 없는 원고 {result['undated']['count']}편.")
    result["explain"] = " ".join(parts)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
