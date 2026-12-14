#!/usr/bin/env python3
"""Extract sermon metadata from file name and text.

This module is deterministic and read-only.
"""
from __future__ import annotations

from pathlib import Path
from datetime import datetime
import json
import re
import sys
from typing import Any

import urllib.parse

from extract_bible_refs import extract as extract_bible_refs, extract_name_refs, merge_refs
from config_loader import default_config, load_config
from note_utils import compare_key, sanitize_title

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

DATE_PATTERNS = [
    re.compile(r"(?P<date>\d{6})[_\-\s]+(?P<rest>.+)$"),
    re.compile(r"(?P<date>\d{4}[-.]?\d{2}[-.]?\d{2})[_\-\s]+(?P<rest>.+)$"),
    # 제로패딩 없는 앞자리 날짜 ("2026-7-19 제목") — 구분자가 있어야만 날짜로 본다.
    re.compile(r"(?P<date>\d{4}[-.]\d{1,2}[-.]\d{1,2})[_\-\s.]+(?P<rest>.+)$"),
    # 날짜가 뒤에 붙는 파일명 ("제목.2026-7-19.docx"). 구분자 있는 연-월-일만
    # 인정해 제목 속 숫자(요한복음3-16 등)를 날짜로 오독하지 않는다.
    re.compile(r"(?P<rest>.+?)[_\-\s.]+(?P<date>\d{4}[-.]\d{1,2}[-.]\d{1,2})$"),
]


# 원고 앞부분에 적힌 날짜 — 「2026년 1월 4일」 · 「2026. 1. 4」 · 「2026-01-04」 · 「2026/1/4」.
# 두 자리 연도(26.1.4)는 구절·번호와 헷갈려 읽지 않는다.
TEXT_DATE_RE = re.compile(
    r"(?<!\d)(?P<y>(?:19|20)\d{2})\s*(?:년|[.\-/])\s*(?P<m>\d{1,2})\s*(?:월|[.\-/])\s*(?P<d>\d{1,2})(?!\d)")
TEXT_DATE_HEAD_LINES = 15
TEXT_DATE_HEAD_CHARS = 800
# 문서 첫 줄에서 제목이 아닌 줄 — 파워포인트 읽기의 「슬라이드 1」 머리, 표 테두리
SLIDE_HEADING_RE = re.compile(r"^(?:슬라이드|slide)\s*\d+$", re.IGNORECASE)
TABLE_RULE_RE = re.compile(r"^[|\s:\-+=]+$")
TITLE_MAX_CHARS = 60
# 제목에서 구절을 떼고 남는 이음매 글자 · 구절만 감싸던 괄호(「(롬15_1)」)
JOIN_CHARS = " _-–—~·,"
BRACKETS = {"(": ")", "[": "]", "{": "}", "（": "）", "【": "】", "「": "」", "『": "』"}
EMPTY_BRACKETS_RE = re.compile(r"[(\[{（【「『]\s*[)\]}）】」』]")


def split_date(stem: str) -> dict[str, str]:
    """파일 이름에서 날짜를 떼어 낸다 — 노트 이름(extract_meta)과 원고 분석(guess_naming)이 같은 규칙을 쓴다.

    돌려주는 것: date(YYYY-MM-DD, 없으면 ""), rest(날짜를 뗀 나머지), raw(이름에 적힌 날짜 글자),
    position(front 앞 / back 끝 / ""), sep(날짜 바로 뒤 구분 글자 — 앞 날짜일 때).
    """
    for pat in DATE_PATTERNS:
        m = pat.match(stem)
        if not m:
            continue
        normalized = normalize_date(m.group("date"))
        if not normalized:
            # 날짜 꼴이지만 값이 안 되는 숫자("1004-2-3")면 제목을 깎지 않는다.
            continue
        position = "back" if m.start("date") > 0 else "front"
        sep = stem[m.end("date"):m.end("date") + 1] if position == "front" else ""
        return {"date": normalized, "rest": m.group("rest"), "raw": m.group("date"),
                "position": position, "sep": sep}
    return {"date": "", "rest": stem, "raw": "", "position": "", "sep": ""}


def date_form(raw: str, position: str = "front") -> str:
    """이름에 적힌 날짜의 꼴 — YYMMDD · YYYYMMDD · YYYY-MM-DD · YYYY.M.D … (끝에 붙으면 「(끝)」)."""
    if not raw:
        return ""
    if re.fullmatch(r"\d{6}", raw):
        form = "YYMMDD"
    elif re.fullmatch(r"\d{8}", raw):
        form = "YYYYMMDD"
    else:
        sep = "." if "." in raw else "-"
        parts = re.split(r"[-.]", raw)
        padded = len(parts) == 3 and len(parts[1]) == 2 and len(parts[2]) == 2
        form = sep.join(["YYYY", "MM" if padded else "M", "DD" if padded else "D"])
    return form + (" (끝)" if position == "back" else "")


def text_date(text: str) -> str:
    """원고 앞부분(첫 15줄 · 800자 안)에 적힌 날짜. 없으면 빈 문자열."""
    lines = [line for line in (text or "").splitlines() if line.strip()][:TEXT_DATE_HEAD_LINES]
    head = "\n".join(lines)[:TEXT_DATE_HEAD_CHARS]
    for m in TEXT_DATE_RE.finditer(head):
        year, month, day = int(m.group("y")), int(m.group("m")), int(m.group("d"))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{year:04d}-{month:02d}-{day:02d}"
    return ""


def file_date(path: Path) -> str:
    """파일 날짜 — 마지막으로 저장한 날(수정 시각). 읽을 수 없으면 빈 문자열."""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
    except (OSError, ValueError, OverflowError):
        return ""


def fallback_date(path: Path, text: str, mode: str) -> str:
    """이름에 날짜가 없을 때 — mode: file(파일 날짜) / text(원고 앞부분 날짜) / ""(날짜 없이)."""
    if mode == "file":
        return file_date(path)
    if mode == "text":
        return text_date(text)
    return ""


def name_date(date: str) -> str:
    """노트 이름 자리 {yymmdd} — 날짜가 없으면 비운다(「undated_」를 이름에 넣지 않는다)."""
    return compact_date(date) if date else ""


def document_title(text: str, fallback: str = "") -> str:
    """문서의 제목줄 — 첫 번째 뜻 있는 줄.

    마크다운 머리말의 title, 「슬라이드 1」 같은 파워포인트 읽기 머리, 표 테두리(| --- |)는 건너뛰고,
    표 칸 경계(|)·제목 기호(#)·인용 기호(>)는 떼어 낸다. 너무 길면 60자 안에서 낱말 단위로 자른다.
    """
    lines = (text or "").splitlines()
    if lines and lines[0].strip() == "---":
        for idx, line in enumerate(lines[1:], 1):
            if line.strip() == "---":
                for head in lines[1:idx]:
                    m = re.match(r"\s*title\s*:\s*(.+?)\s*$", head)
                    if m:
                        value = sanitize_title(m.group(1).strip("'\""), "")
                        if value:
                            return value[:TITLE_MAX_CHARS]
                lines = lines[idx + 1:]
                break
    for line in lines:
        raw = line.strip()
        if not raw or TABLE_RULE_RE.match(raw):
            continue
        cleaned = raw.strip("|").strip()
        cleaned = re.sub(r"^#+\s*", "", cleaned)
        cleaned = re.sub(r"^>\s*", "", cleaned)
        cleaned = re.sub(r"\s*\|\s*", " ", cleaned)
        cleaned = sanitize_title(cleaned, "")
        if len(cleaned) < 2 or SLIDE_HEADING_RE.match(cleaned):
            continue
        if len(cleaned) > TITLE_MAX_CHARS:
            cut = cleaned[:TITLE_MAX_CHARS]
            cleaned = cut.rsplit(" ", 1)[0] if " " in cut[20:] else cut
        return cleaned
    return fallback


def normalize_date(raw: str) -> str:
    raw = raw.strip().replace(".", "-")
    if re.fullmatch(r"\d{6}", raw):
        yy = int(raw[:2])
        year = 2000 + yy if yy < 70 else 1900 + yy
        return f"{year:04d}-{raw[2:4]}-{raw[4:6]}"
    if re.fullmatch(r"\d{8}", raw):
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", raw)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1900 <= year <= 2099 and 1 <= month <= 12 and 1 <= day <= 31:
            return f"{year:04d}-{month:02d}-{day:02d}"
    return ""


def compact_date(date: str) -> str:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return date[2:4] + date[5:7] + date[8:10]
    return "undated"


def folder_target(path: Path, config: dict[str, Any]) -> str:
    """Fall back to the containing folder name for the audience marker."""
    naming = config.get("naming", {})
    if not naming.get("target_from_folder", True):
        return ""
    mapping = naming.get("folder_to_target") or {}
    if not mapping:
        return ""
    strip_prefix = naming.get("folder_number_prefix_strip", True)
    lookup = {compare_key(folder): str(target) for folder, target in mapping.items()}
    for parent in list(path.parents)[:2]:
        name = parent.name
        if strip_prefix:
            name = re.sub(r"^\d+\.\s*", "", name)
        hit = lookup.get(compare_key(name))
        if hit:
            return hit
    return ""


def resolve_sermon_kind(path: Path, target: str, config: dict[str, Any]) -> str:
    """설교 구분(주일대예배·수요기도회·새벽기도회 …)을 정한다.

    순서는 파일명 표시 → 폴더 이름 → 빈 값이다. 목회 현장은 예배 이름이 교회마다
    달라서 짐작하지 않는다 — sermon_kinds.values 에 목사님이 선언한 구분과
    marker_to_kind 로 이어지는 것만 인정하고, 못 찾으면 비워 둔 채 보고한다.
    """
    kinds = config.get("sermon_kinds") or {}
    declared = [str(v).strip() for v in (kinds.get("values") or []) if str(v).strip()]
    if not declared:
        return ""
    by_key = {compare_key(v): v for v in declared}
    marker_map = {compare_key(k): str(v).strip() for k, v in (kinds.get("marker_to_kind") or {}).items()}

    def lookup(token: str) -> str:
        if not token:
            return ""
        key = compare_key(token)
        if key in by_key:            # 파일명·폴더에 정식 구분명이 그대로 있는 경우
            return by_key[key]
        mapped = marker_map.get(key)  # "새벽" → "새벽기도회"
        if mapped and compare_key(mapped) in by_key:
            return by_key[compare_key(mapped)]
        return ""

    hit = lookup(target)
    if hit:
        return hit
    strip_prefix = config.get("naming", {}).get("folder_number_prefix_strip", True)
    for parent in list(path.parents)[:3]:
        name = parent.name
        if strip_prefix:
            name = re.sub(r"^\d+[.\-]?\s*", "", name)
        hit = lookup(name)
        if hit:
            return hit

    # 마지막 수단: 파일명 어디에든 구분 이름이나 표시가 들어 있는 경우
    # ("260201 새벽기도회 은혜.docx"). 폴더 판정을 먼저 한 뒤에 보는 이유는,
    # "새벽에 부르시는 하나님" 같은 제목을 구분으로 오독하지 않기 위해서다.
    stem_key = compare_key(path.stem)
    for token, kind in sorted(marker_map.items(), key=lambda kv: -len(kv[0])):
        if token and token in stem_key and compare_key(kind) in by_key:
            return by_key[compare_key(kind)]
    for key, value in sorted(by_key.items(), key=lambda kv: -len(kv[0])):
        if key and key in stem_key:
            return value
    # 단서가 하나도 없으면 목사님이 정한 기본 구분(예: 주일 설교만 모아 둔 폴더) — 없으면 빈 값.
    default = compare_key(str(kinds.get("default_kind") or ""))
    return by_key.get(default, "") if default else ""


def parse_filename(path: Path, config: dict[str, Any] | None = None) -> dict[str, str]:
    """Split a file name into date / audience marker / title.

    The audience marker is only extracted when the pastor declared their markers
    in naming.target_markers. With an empty list the whole remainder is the
    title — otherwise "260101_믿음의 길.md" would yield target="믿음의",
    title="길", which is how the previous heuristic mangled every file name that
    did not use a marker.
    """
    config = config or default_config()
    naming = config.get("naming", {})
    raw_stem = path.stem
    if "%" in raw_stem:
        raw_stem = urllib.parse.unquote(raw_stem)
    stem = sanitize_title(raw_stem)

    date = ""
    rest = stem
    if naming.get("date_from_filename", True):
        split = split_date(stem)
        date, rest = split["date"], split["rest"]

    target = ""
    title = rest
    markers = [str(m).strip() for m in (naming.get("target_markers") or []) if str(m).strip()]
    if markers:
        # Longest first so "청소년" wins over "청"; the lookahead keeps "대하여"
        # from being read as the marker "대".
        alt = "|".join(re.escape(m) for m in sorted(markers, key=len, reverse=True))
        m = re.match(rf"^(?P<target>{alt})(?=[\s_\-]|$)[\s_\-]*-?\s*(?P<title>.*)$", rest)
        if m and m.group("title").strip():
            target = sanitize_title(m.group("target"))
            title = m.group("title")
    if not target:
        target = folder_target(path, config)
    return {"date": date, "target": target, "title": sanitize_title(title)}


def first_nonempty_line(text: str) -> str:
    """파일 이름에 제목이 없을 때 쓰는 원고 첫 줄 — 표 테두리·슬라이드 머리는 건너뛴다."""
    return document_title(text, "untitled")


def widen_span(title: str, start: int, end: int) -> tuple[int, int]:
    """구절만 감싼 괄호(「떠나라(롬15_1)」)는 괄호째 뗀다."""
    i, j = start, end
    while i > 0 and title[i - 1].isspace():
        i -= 1
    while j < len(title) and title[j].isspace():
        j += 1
    if i > 0 and j < len(title) and BRACKETS.get(title[i - 1]) == title[j]:
        return i - 1, j + 1
    return start, end


def strip_spans(title: str, spans: list[tuple[int, int]]) -> str:
    """제목에서 구절 글자를 떼고 이음매를 하나로(「_」가 있던 자리는 「_」, 아니면 띄어쓰기). 남는 낱말이 없으면 빈 문자열."""
    pieces: list[str] = []
    last = 0
    for start, end in sorted(spans):
        pieces.append(title[last:start])
        last = end
    pieces.append(title[last:])
    out = pieces[0]
    for piece in pieces[1:]:
        left, right = out.rstrip(JOIN_CHARS), piece.lstrip(JOIN_CHARS)
        gap = out[len(left):] + piece[:len(piece) - len(right)]
        out = f"{left}{'_' if '_' in gap else ' '}{right}" if left and right else (left or right)
    out = re.sub(r"\s{2,}", " ", EMPTY_BRACKETS_RE.sub(" ", out)).strip(JOIN_CHARS)
    return out if re.search(r"\w", out) else ""


def name_passages(title: str, config: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    """파일 이름에서 온 제목 속 구절 → (구절 목록, 구절을 뗀 제목).

    노트 이름 틀에 본문 자리({main_passage})가 있을 때만 제목에서 뗀다 — 구절은 본문 자리로 옮겨 간다
    (「250122_로마서 15장 1-2절_자신을 기쁘게 하지 않고」 → 「250122_자신을 기쁘게 하지 않고_롬15_1.md」).
    틀에 본문 자리가 없거나, 확인이 필요한 구절(거꾸로 된 범위 등)이거나, 이름이 구절뿐이면 제목은 그대로다.
    """
    groups = extract_name_refs(title, config)
    refs = [ref for group in groups for ref in group["refs"]]
    pattern = str((config.get("naming") or {}).get("main_note_pattern") or "")
    spans = [widen_span(title, *group["span"]) for group in groups
             if all(ref.get("status") == "ok" for ref in group["refs"])]
    if not spans or "{main_passage}" not in pattern:
        return refs, title
    return refs, sanitize_title(strip_spans(title, spans), "") or title


def resolve_label(kind: str, target: str, config: dict[str, Any]) -> str:
    """노트 이름 자리 {label} — 구분마다 정한 표시 글자.

    순서: sermon_kinds.label_by_kind[구분] → 구분 이름 → (구분을 모를 때) 원고에 적힌 표시 그대로.
    원고 표시가 대·대예배·주일설교로 제각각이어도 같은 구분이면 노트 이름은 한 글자로 맞춰진다.
    """
    if kind:
        labels = {compare_key(k): str(v).strip()
                  for k, v in ((config.get("sermon_kinds") or {}).get("label_by_kind") or {}).items()}
        return labels.get(compare_key(kind)) or kind
    return target or ""


def build_sermon_id(meta: dict[str, str], main_passage: str) -> str:
    date_part = compact_date(meta.get("date", ""))
    title_part = sanitize_title(meta.get("title", "untitled"))[:40]
    passage_part = sanitize_title(main_passage or "no본문")
    return sanitize_title(f"{date_part}_{title_part}_{passage_part}")


def bible_enabled(config: dict[str, Any]) -> bool:
    return bool((config.get("bible") or {}).get("enabled", True))


def material_meta(path: Path, text: str, config: dict[str, Any], section: str = "materials") -> dict[str, Any]:
    """자료(설교가 아닌 외부 문서)의 메타 — 설교 규칙(구분 표시·본문)은 쓰지 않는다.

    제목은 materials.title_source 에 따라 파일 이름(앞뒤 날짜는 떼어 날짜로) 또는 문서 첫 줄(제목줄)에서 온다.
    어느 쪽이든 비면 다른 쪽으로 채운다. 이름에 날짜가 없으면 materials.date_fallback(파일 날짜 / 문서 안 날짜).
    강의안은 같은 규칙을 lectures.* 칸으로 쓴다(section="lectures").
    """
    materials = config.get(section) or {}
    no_markers = {**config, "naming": {**config.get("naming", {}), "target_markers": [],
                                       "target_from_folder": False}}
    meta = parse_filename(path, no_markers)
    from_name = meta["title"] if meta["title"] and meta["title"] != "untitled" else ""
    if materials.get("title_source", "filename") == "text":
        title = document_title(text) or from_name or "untitled"
    else:
        title = from_name or first_nonempty_line(text)
    bible = extract_bible_refs(text, config) if bible_enabled(config) else []
    name_date_value = meta.get("date", "")
    date = name_date_value or fallback_date(path, text, str(materials.get("date_fallback") or ""))
    return {
        "source_path": str(path),
        "source_name": path.name,
        "date": date,
        "date_source": "filename" if name_date_value else (str(materials.get("date_fallback") or "") if date else ""),
        "yymmdd": name_date(date),
        "target": "",
        "sermon_kind": "",
        "label": "",
        "title": title,
        "main_passage": "",
        # 이어서 정리(--resume)가 같은 자료를 알아보는 열쇠 — 설교의 sermon_id 와 같은 자리를 쓴다.
        # 파일 이름에 적힌 날짜만 쓴다(파일 날짜는 다시 저장하면 바뀐다).
        "sermon_id": sanitize_title(f"{compact_date(name_date_value)}_{title[:40]}_{path.suffix.lower().lstrip('.')}"),
        "bible_refs": bible,
        "extracted_at": datetime.now().isoformat(timespec="minutes"),
    }


def extract_meta(path: Path, text: str, config: dict[str, Any]) -> dict[str, Any]:
    meta = parse_filename(path, config)
    use_bible = bible_enabled(config)
    name_refs: list[dict[str, Any]] = []
    if not meta["title"] or meta["title"] == "untitled":
        meta["title"] = first_nonempty_line(text)
    elif use_bible:
        # 파일 이름에 적힌 구절이 먼저다 — 본문에 책 이름 없이 「1절」로만 적은 원고도 대표 본문·성경구절이 찬다.
        name_refs, meta["title"] = name_passages(meta["title"], config)
    bible = merge_refs(name_refs, extract_bible_refs(text, config)) if use_bible else []
    ok_refs = [r for r in bible if r.get("status") == "ok"]
    main_passage = ok_refs[0]["normalized"] if ok_refs else ""
    # sermon_id 는 파일 이름에 적힌 날짜로만 만든다 — 파일 날짜는 다시 저장하면 바뀌어 같은 원고를 못 알아본다.
    sermon_id = build_sermon_id(meta, main_passage)
    mode = str(config.get("naming", {}).get("date_fallback") or "")
    date = meta.get("date", "") or fallback_date(path, text, mode)
    target = meta.get("target", "")
    sermon_kind = resolve_sermon_kind(path, target, config)
    return {
        "source_path": str(path),
        "source_name": path.name,
        "date": date,
        "date_source": "filename" if meta.get("date") else (mode if date else ""),
        "yymmdd": name_date(date),
        "target": target,
        "sermon_kind": sermon_kind,
        "label": resolve_label(sermon_kind, target, config),
        "title": meta.get("title", "untitled"),
        "main_passage": main_passage,
        "sermon_id": sermon_id,
        "bible_refs": bible,
        "extracted_at": datetime.now().isoformat(timespec="minutes"),
    }


# 정리 갈래 → 설정 칸. 설교는 extract_meta(설교 규칙), 자료·강의는 material_meta(그 칸의 제목·날짜 방식).
MODE_SECTION = {"material": "materials", "lecture": "lectures"}


def meta_for(path: Path, text: str, config: dict[str, Any], mode: str = "sermon") -> dict[str, Any]:
    section = MODE_SECTION.get(mode)
    return material_meta(path, text, config, section) if section else extract_meta(path, text, config)


def main(argv: list[str]) -> int:
    usage = "usage: extract_meta.py <file> [config.json] [--mode sermon|material|lecture]"
    args = list(argv[1:])
    mode = "sermon"
    if "--mode" in args:
        at = args.index("--mode")
        if at + 1 >= len(args) or args[at + 1] not in ("sermon", *MODE_SECTION):
            print(usage, file=sys.stderr)
            return 2
        mode = args[at + 1]
        del args[at:at + 2]
    if not args:
        print(usage, file=sys.stderr)
        return 2
    path = Path(args[0]).expanduser()
    config = load_config(args[1]) if len(args) >= 2 else default_config()
    text = path.read_text(encoding="utf-8") if path.suffix.lower() in {".md", ".txt"} else ""
    print(json.dumps(meta_for(path, text, config, mode), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
