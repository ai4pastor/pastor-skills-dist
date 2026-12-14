#!/usr/bin/env python3
"""Build sermon import plan, dry-run preview, and approved writes.

Default mode is dry-run. Actual writes require both:
- --write
- --approve WRITE

Claude(LLM) 분석 결과 주입:
- --fragments fragments.json : prompts/split_fragments.md 결과 (의미 단위 조각)
- --word word.json           : prompts/word_classify.md 결과 (WORD/분류 제안)
둘 다 없으면 결정론 분해로 fallback하고 WORD frontmatter는 비워 둔다.
주입된 doctrine/tags는 config 허용 목록으로 검증하며, 목록 밖 값은 버리고 경고를 남긴다.

This script never modifies source sermon files and never overwrites existing vault notes.
"""
from __future__ import annotations

from pathlib import Path
from datetime import datetime
import argparse
import json
import re
import sys
from typing import Any, Iterable

from config_loader import load_config
from extract_text import SUPPORTED, extract as extract_text, extract_cached, is_source, iter_sources
from extract_meta import bible_enabled, extract_meta, material_meta
from note_utils import (
    check_title_style,
    collapse_separators,
    compare_key,
    ensure_relative_folder,
    format_frontmatter,
    is_sidecar,
    parse_bullets,
    sanitize_title,
    title_kind,
    unique_name,
    value_key,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

# 메인 노트에서 원고를 그대로 보존하는 영역의 제목 — 검증기가 이 줄로 메인 노트를 알아본다.
SERMON_MARKER = "# 원본 설교문"
MATERIAL_MARKER = "# 원문"
LECTURE_MARKER = "# 강의안 원문"
MODES = ("sermon", "material", "lecture")
# 갈래마다 읽는 설정 칸 — 설교 = input(+output·naming), 자료 = materials, 강의 = lectures.
SECTION = {"sermon": "input", "material": "materials", "lecture": "lectures"}
MARKER = {"sermon": SERMON_MARKER, "material": MATERIAL_MARKER, "lecture": LECTURE_MARKER}
# 조각 끝 링크 글
BACKLINK = {"sermon": "원본 설교", "material": "원본 자료", "lecture": "원본 강의"}
# 설정이 덜 됐을 때 알리는 이름
MODE_LABEL = {"material": "자료 정리", "lecture": "강의 정리"}


def backlink_label(mode: str) -> str:
    return BACKLINK.get(mode, BACKLINK["sermon"])


def section_of(mode: str) -> str:
    return SECTION.get(mode, "input")


def marker_of(mode: str) -> str:
    return MARKER.get(mode, SERMON_MARKER)


def excluded_word(path: Path, config: dict[str, Any] | None, section: str = "input") -> str:
    """이름에 설교가 아닌 표시(주보·광고·회의록 …)가 들어 있으면 그 낱말. 설교 정리(input)에만 쓴다."""
    if section != "input":
        return ""
    words = [str(w).strip() for w in ((config or {}).get("input", {}).get("exclude_words") or []) if str(w).strip()]
    if not words:
        return ""
    stem = compare_key(path.stem).lower()
    for word in sorted(words, key=len, reverse=True):
        if compare_key(word).lower() in stem:
            return word
    return ""


def walk_inputs(input_path: Path, config: dict[str, Any] | None = None,
                section: str = "input") -> tuple[list[Path], list[dict[str, str]]]:
    """(정리할 파일, 이름 낱말로 뺀 파일). 폴더를 훑을 때만 거른다 — 직접 고른 파일은 그대로 정리한다."""
    if is_source(input_path):
        return [input_path], []
    allowed = set(SUPPORTED)
    declared = {f".{str(t).lower().lstrip('.')}" for t in ((config or {}).get(section, {}).get("file_types") or [])}
    if declared:
        allowed &= declared
    files: list[Path] = []
    excluded: list[dict[str, str]] = []
    for p in sorted(iter_sources(input_path)):  # Pages 꾸러미 폴더는 문서 하나 — 안으로 들어가지 않는다
        if not is_source(p) or p.suffix.lower() not in allowed or is_sidecar(p):
            continue
        word = excluded_word(p, config, section)
        if word:
            excluded.append({"source": str(p), "word": word})
            continue
        files.append(p)
    return files, excluded


def collect_inputs(input_path: Path, config: dict[str, Any] | None = None, section: str = "input") -> list[Path]:
    """Collect source files, honouring <section>.file_types (input = 설교, materials = 자료).

    A file named explicitly is always processed; the filter only applies when
    walking a folder. 설교 정리(input)는 input.exclude_words 가 든 이름(주보·광고 …)도 뺀다.
    """
    return walk_inputs(input_path, config, section)[0]


def note_name_values(meta: dict[str, Any]) -> dict[str, str]:
    """메인 노트 이름 자리 — 정리(build_plan)와 이름 미리보기(guess_naming)가 같은 값을 쓴다."""
    return {
        "date": str(meta.get("date", "")),
        "yymmdd": str(meta.get("yymmdd", "")),
        "title": str(meta.get("title", "")),
        "main_passage": str(meta.get("main_passage", "")),
        "sermon_id": str(meta.get("sermon_id", "")),
        "target": str(meta.get("target", "")),
        "kind": str(meta.get("sermon_kind", "")),
        "label": str(meta.get("label", "")),
    }


def split_sentences(text: str) -> list[str]:
    compact = re.sub(r"\s+", " ", text).strip()
    if not compact:
        return []
    parts = re.split(r"(?<=[.!?。！？])\s+|(?<=다\.)\s+|(?<=요\.)\s+", compact)
    return [p.strip() for p in parts if p.strip()]


def bullets_from_body(body: str, max_bullets: int = 4) -> list[str]:
    sentences = split_sentences(body)
    if not sentences:
        return []
    bullets: list[str] = []
    current = ""
    for sentence in sentences:
        if len(current) + len(sentence) < 160:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                bullets.append(current)
            current = sentence
        if len(bullets) >= max_bullets:
            break
    if current and len(bullets) < max_bullets:
        bullets.append(current)
    return bullets


def is_noise_fragment(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return True
    if re.fullmatch(r"[-*_\s]{3,}", cleaned):
        return True
    if re.fullmatch(r"\d{6,8}\s+.{1,40}", cleaned):
        return True
    if re.fullmatch(r"[가-힣A-Za-z0-9 .:_-]{1,30}\s*(을|를)?\s*읽습니다\. ?", cleaned):
        return True
    return len(cleaned) < 40


def split_fragments(text: str, sermon_id: str) -> list[dict[str, Any]]:
    """Deterministic fallback splitter using headings/paragraphs and sentence boundaries."""
    normalized = text.strip()
    sections = re.split(r"\n(?=#{1,3}\s+)|\n\s*---\s*\n", normalized)
    fragments: list[dict[str, Any]] = []
    for section in sections:
        lines = [ln.strip() for ln in section.splitlines() if ln.strip()]
        if not lines:
            continue
        has_heading = bool(re.match(r"^#{1,3}\s+", lines[0]))
        heading = re.sub(r"^#{1,3}\s*", "", lines[0]).strip() if has_heading else ""
        body_lines = lines[1:] if has_heading else lines
        body = "\n".join(body_lines).strip()
        if is_noise_fragment(body):
            continue
        if len(body) < 80 and len(sections) > 1:
            continue
        title_seed = heading or (split_sentences(body)[0][:30] if split_sentences(body) else f"{sermon_id} 조각")
        title = sanitize_title(title_seed, "설교 조각")
        bullets = bullets_from_body(body)
        fragments.append({"title": title, "kind": "section" if has_heading else "paragraph", "bullets": bullets or [title]})
    if not fragments:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
        for idx, paragraph in enumerate(paragraphs[:8], 1):
            if is_noise_fragment(paragraph):
                continue
            title_seed = split_sentences(paragraph)[0][:30] if split_sentences(paragraph) else f"{sermon_id} 조각 {idx:02d}"
            fragments.append({"title": sanitize_title(title_seed), "kind": "paragraph", "bullets": bullets_from_body(paragraph) or [paragraph]})
    if not fragments:
        meaningful = re.sub(r"\s+", " ", normalized).strip()
        if meaningful:
            fragments.append({"title": sanitize_title(f"{sermon_id} 핵심 요약"), "kind": "fallback", "bullets": bullets_from_body(meaningful, max_bullets=5) or [meaningful[:200]]})
    return fragments[:20]


def load_injection(path: str | None, notes: list[str] | None = None) -> dict[str, Any]:
    """Load LLM analysis JSON keyed by source path or file name.

    경로가 폴더면 그 안의 `*.json` 을 파일명 순으로 병합한다 — 대량 import 를
    청크(몇 편씩)로 나눠 분석한 결과를 그대로 받기 위해서다. 같은 소스 키가
    겹치면 나중 파일이 이기고, notes 에 그 사실을 남긴다.
    """
    if not path:
        return {}
    target = Path(path).expanduser()
    files = sorted(target.glob("*.json")) if target.is_dir() else [target]
    merged: dict[str, Any] = {}
    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"injection JSON must be an object keyed by source path or name: {file}")
        for key, value in data.items():
            if key in merged and notes is not None:
                notes.append(f"분석 JSON 중복 키 '{key}' — {file.name} 값을 사용")
            merged[key] = value
    return merged


def split_chunks(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """한 파일에 조각과 분류를 함께 담은 청크 → (조각, 분류) 두 사전.

    {"원고.hwp": {"fragments": [...], "word": {...}}} — 묶음마다 파일 하나만 쓰게 해서 도구 호출을 줄인다
    (부를 때마다 앞 대화를 다시 읽어 토큰이 는다). 옛 형식({"원고.hwp": [...조각...]})도 그대로 받는다.
    """
    fragments: dict[str, Any] = {}
    word: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, list):
            fragments[key] = value
        elif isinstance(value, dict):
            if "fragments" in value:
                fragments[key] = value.get("fragments") or []
            if isinstance(value.get("word"), dict):
                word[key] = value["word"]
    return fragments, word


def lookup_injection(data: dict[str, Any], source: Path) -> Any:
    return data.get(str(source)) or data.get(source.name)


def validate_tags(tags: list[Any], warnings: list[str], where: str) -> list[str]:
    out = []
    for tag in tags:
        cleaned = sanitize_title(str(tag), "")
        if not cleaned:
            continue
        if " " in cleaned:
            fixed = cleaned.replace(" ", "")
            warnings.append(f"{where}: 태그 띄어쓰기 자동 결합 '{cleaned}' → '{fixed}'")
            cleaned = fixed
        out.append(cleaned)
    return list(dict.fromkeys(out))


def validate_allowed(values: list[Any], allowed: list[str], warnings: list[str], where: str, allow_unknown: bool = False) -> list[str]:
    """Filter values against the allow-list, comparing canonically.

    Values the pastor copied out of their own vault arrive NFD-decomposed (macOS)
    or with a stray U+FE0F on the emoji prefix, so a raw string comparison would
    reject every one of them. compare_key() normalizes both sides, and the value
    that gets stored is the allow-list's own spelling — never the LLM's.
    """
    lookup = {compare_key(item): str(item) for item in (allowed or [])}
    # 표지(📩·🏷️·🔖·📝)를 빼먹은 값도 허용 목록의 글자 그대로 되돌린다 — 대시보드와 같은 링크가 되게.
    # 표지를 떼면 둘 이상이 겹치는 값은 되돌리지 않는다(어느 쪽인지 모른다).
    by_value: dict[str, list[str]] = {}
    for item in (allowed or []):
        by_value.setdefault(value_key(item), []).append(str(item))
    out = []
    for value in values:
        raw = str(value).strip()
        if not raw:
            continue
        if lookup:
            hit = lookup.get(compare_key(raw))
            if hit is None:
                same = by_value.get(value_key(raw)) or []
                hit = same[0] if len(same) == 1 else None
            if hit is None and not allow_unknown:
                warnings.append(f"{where}: 허용 목록 밖 값 제외 '{raw}'")
                continue
            raw = hit if hit is not None else raw
        out.append(raw)
    return list(dict.fromkeys(out))


def decorate_values(values: Iterable[Any], wrap: bool) -> list[str]:
    """Optionally wrap classification values in [[...]] at write time.

    Allow-lists store bare values; wikilink syntax is a presentation choice so
    that comparisons stay clean and the pastor's graph still links up.
    """
    out = []
    for value in values:
        text = str(value).strip()
        if not text:
            continue
        out.append(text if text.startswith("[[") else f"[[{text}]]")
    return out if wrap else [str(v).strip() for v in values if str(v).strip()]


def sanitize_llm_fragments(raw: Any, config: dict[str, Any], warnings: list[str]) -> list[dict[str, Any]]:
    cls = config["classification"]
    allowed_doctrine = cls.get("doctrine_values", [])
    allow_unknown = bool(cls.get("allow_unknown_doctrine"))
    fragments: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        raise ValueError("fragments entry must be a list")
    for idx, item in enumerate(raw, 1):
        title = sanitize_title(str(item.get("title", "")), "")
        if not title:
            warnings.append(f"조각 {idx}: 제목 없음 — 제외")
            continue
        bullets = [str(b).strip() for b in item.get("bullets", []) if str(b).strip()]
        if not bullets:
            warnings.append(f"조각 '{title}': 글머리 없음 — 제외")
            continue
        fragment: dict[str, Any] = {
            "title": title,
            "kind": str(item.get("kind", "argument")),
            "bullets": bullets,
        }
        if cls.get("use_word"):
            fragment["doctrine"] = validate_allowed(as_list(item.get("doctrine")), allowed_doctrine, warnings, f"조각 '{title}' doctrine", allow_unknown)
            # 조각마다 World·Outcome 을 따로 줄 수 있다(자료 조각은 내용에 맞는 World 를 고른다).
            # 비우면 fragment_word() 가 조각용 기본값·메인 노트 값으로 채운다.
            if item.get("world"):
                fragment["world"] = validate_allowed(as_list(item.get("world")), cls.get("world_values", []), warnings, f"조각 '{title}' world")
            if item.get("outcome"):
                fragment["outcome"] = validate_allowed(as_list(item.get("outcome")), cls.get("outcome_values", []), warnings, f"조각 '{title}' outcome")
        fragment["tags"] = validate_tags(as_list(item.get("tags")), warnings, f"조각 '{title}'")
        fragments.append(fragment)
    return fragments


def as_list(value: Any) -> list[Any]:
    """LLM 이 한 값만 줄 때 문자열로 주는 일이 있다 — 목록으로 맞춘다."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def fragment_word(fragment: dict[str, Any], word: dict[str, list[str]] | None, config: dict[str, Any],
                  mode: str = "sermon") -> dict[str, list[str]]:
    """조각 하나의 WORD 를 메인 노트와 같은 틀(W·O·R·D·tags)로 완성한다.

    W  설교 조각 = 조각용 값(classification.fragment_world) / 자료 조각 = materials.fragment_world /
       강의 조각 = lectures.fragment_world, 없으면 조각이 고른 값, 그것도 없으면 메인 노트 값 — 늘 하나
    O  조각이 고른 값, 없으면 메인 노트 값을 물려받는다
    R  메인 노트 값을 물려받는다(설교 = 완료 성격, 자료 = 입력 성격, 강의 = 완료·작업)
    D  조각 내용 기준 0~3개(허용 목록 안) · tags 3~8개
    """
    cls = config["classification"]
    word = word or {}
    if mode in ("material", "lecture"):
        fixed_world = str((config.get(section_of(mode)) or {}).get("fragment_world") or "").strip()
    else:
        fixed_world = str(cls.get("fragment_world") or "").strip()
    world = [fixed_world] if fixed_world else (list(fragment.get("world") or []) or list(word.get("world") or []))
    outcome = list(fragment.get("outcome") or []) or list(word.get("outcome") or [])
    return {
        "world": world[:1],
        "outcome": outcome[:1],
        "route": list(word.get("route") or [])[:1],
        "doctrine": list(fragment.get("doctrine") or [])[:3],
        "tags": list(fragment.get("tags") or []),
    }


VERSE_LINK = re.compile(r"\[\[([가-힣]{1,4}\d{1,3}_\d{1,3})\]\]")


def fragment_bible_links(bullets: Iterable[Any]) -> list[str]:
    """조각 글머리 속 성경구절 링크 — 조각 속성에도 같은 줄로 남겨 성경구절 플러그인·검색에 잡히게."""
    seen: dict[str, None] = {}
    for bullet in bullets:
        for m in VERSE_LINK.finditer(str(bullet)):
            seen.setdefault(f"[[{m.group(1)}]]", None)
    return list(seen)


def sanitize_word(raw: Any, config: dict[str, Any], warnings: list[str], sermon_kind: str = "") -> dict[str, list[str]]:
    cls = config["classification"]
    if not isinstance(raw, dict):
        raise ValueError("word entry must be an object")
    allow_unknown = bool(cls.get("allow_unknown_doctrine"))
    out = {
        "world": validate_allowed(raw.get("world", []), cls.get("world_values", []), warnings, "world"),
        "outcome": validate_allowed(raw.get("outcome", []), cls.get("outcome_values", []), warnings, "outcome"),
        "route": validate_allowed(raw.get("route", []), cls.get("route_values", []), warnings, "route"),
        "doctrine": validate_allowed(raw.get("doctrine", []), cls.get("doctrine_values", []), warnings, "doctrine", allow_unknown),
    }
    if sermon_kind:
        # 설교 구분에 짝지어 둔 World 값이 있으면 그 값이 먼저다 — 목사님이 온보딩에서 확인한 대응이다.
        # 분류 목록은 대시보드 전체(설교 밖 영역 포함)라서, 모델 제안이 설교 아닌 영역으로 새지 않게 한다.
        mapped = str(((config.get("sermon_kinds") or {}).get("world_by_kind") or {}).get(sermon_kind, "")).strip()
        if mapped:
            mapped_values = validate_allowed([mapped], cls.get("world_values", []), warnings,
                                             f"world({sermon_kind} 기본값)")
            if mapped_values:
                rest = [w for w in out["world"] if compare_key(w) not in {compare_key(m) for m in mapped_values}]
                out["world"] = mapped_values if cls.get("single_world") else mapped_values + rest
    out["tags"] = validate_tags(raw.get("tags", []), warnings, "tags")
    return out


def main_folder_for(vault: Path, config: dict[str, Any], sermon_kind: str) -> Path:
    """구분별 폴더가 지정돼 있으면 그 폴더, 없으면 기본 설교 폴더."""
    routed = str(((config.get("sermon_kinds") or {}).get("folder_by_kind") or {}).get(sermon_kind, "")).strip()
    folder = routed or config["output"]["main_sermon_folder"]
    return vault / ensure_relative_folder(folder)


def apply_pattern(pattern: str, values: dict[str, str]) -> str:
    """Render a note name from the pattern.

    Empty placeholders collapse instead of leaving "260101__제목.md" or the old
    "untitled" filler, so a sermon with no date or no main passage still gets a
    name the pastor recognizes.
    """
    safe_values = {k: sanitize_title(v, "") for k, v in values.items()}
    try:
        name = pattern.format(**safe_values)
    except KeyError as exc:
        raise ValueError(f"unknown naming placeholder: {exc}") from exc
    return sanitize_title(collapse_separators(name.removesuffix(".md"))) + ".md"


def render_main_note(meta: dict[str, Any], text: str, fragments: list[dict[str, Any]], word: dict[str, list[str]] | None,
                     config: dict[str, Any], mode: str = "sermon") -> str:
    now = datetime.now().isoformat(timespec="minutes")
    ok_bible_links = list(dict.fromkeys(r["link"] for r in meta["bible_refs"] if r.get("status") == "ok"))
    bible_key = config["bible"].get("frontmatter_key", "성경구절")
    cls = config["classification"]
    wrap = bool(cls.get("wrap_values_in_wikilink"))
    fields: dict[str, object] = {"created": now, "modified": now}
    if cls.get("use_word"):
        word = word or {}
        fields["world"] = decorate_values(word.get("world", []), wrap)
        fields["outcome"] = decorate_values(word.get("outcome", []), wrap)
        route_values = decorate_values(word.get("route", []), wrap)
        # route holds a single value; emitting a list fails the vault's own check.
        fields["route"] = (route_values[0] if route_values else "") if cls.get("route_scalar") else route_values
        fields["doctrine"] = decorate_values(word.get("doctrine", []), wrap)
    if word and word.get("tags"):
        fields["tags"] = word["tags"]
    kinds = config.get("sermon_kinds") or {}
    kind_key = str(kinds.get("frontmatter_key") or "").strip()
    if kind_key and meta.get("sermon_kind") and mode == "sermon":
        # 구분을 속성으로 남기면 폴더를 나누지 않아도 검색·Dataview 로 갈라 볼 수 있다.
        fields[kind_key] = meta["sermon_kind"]
    if bible_enabled(config):
        fields[bible_key] = ok_bible_links
    # Provenance fields come after the classification block so the fields the
    # pastor's guideline orders (created → … → 성경구절) stay in that order.
    # 원본 경로는 노트에 남기지 않는다 — 사용자명이 든 절대경로가 볼트에 박히고,
    # 같은 원고의 추적은 manifest 의 sermon_id 가 담당한다 (2026-08-13 제품 결정).
    if mode in ("material", "lecture"):
        fields.update({"title": meta["title"], "date": meta.get("date", "")})
    else:
        fields.update({
            "sermon_id": meta["sermon_id"],
            "title": meta["title"],
            "date": meta.get("date", ""),
            "main_passage": meta.get("main_passage", ""),
        })
    body = [format_frontmatter(fields), f"# {meta['title']}", ""]
    for fragment in fragments:
        body.append(f"## [[{fragment['basename']}]]")
        body.extend(f"- {bullet}" for bullet in fragment.get("bullets", []))
        body.append("")
    ambiguous = [r for r in meta["bible_refs"] if r.get("status") != "ok"]
    if ambiguous:
        body.append("## 확인 필요한 성경구절")
        body.extend(f"- {r.get('raw')} — {r.get('note', r.get('status'))}" for r in ambiguous)
        body.append("")
    body.extend(["---", "", marker_of(mode), "", text.rstrip(), ""])
    return "\n".join(body)


def render_fragment_note(fragment: dict[str, Any], main_basename: str, config: dict[str, Any],
                         mode: str = "sermon", word: dict[str, list[str]] | None = None) -> str:
    """조각 노트. fragment_word = full 이면 메인 노트와 같은 틀(W·O·R·D·tags·성경구절)."""
    now = datetime.now().isoformat(timespec="minutes")
    cls = config["classification"]
    wrap = bool(cls.get("wrap_values_in_wikilink"))
    fields: dict[str, object] = {"created": now, "modified": now}
    if cls.get("use_word") and cls.get("fragment_word", "full") == "full":
        fw = fragment_word(fragment, word, config, mode)
        fields["world"] = decorate_values(fw["world"], wrap)
        fields["outcome"] = decorate_values(fw["outcome"], wrap)
        route_values = decorate_values(fw["route"], wrap)
        fields["route"] = (route_values[0] if route_values else "") if cls.get("route_scalar") else route_values
        fields["doctrine"] = decorate_values(fw["doctrine"], wrap)
        fields["tags"] = fw["tags"]
    elif cls.get("use_word"):
        # 옛 방식(light): 조각용 World·D·tags 만.
        fragment_world = str(cls.get("fragment_world") or "").strip()
        if fragment_world:
            fields["world"] = decorate_values([fragment_world], wrap)
        if fragment.get("doctrine"):
            fields["doctrine"] = decorate_values(fragment["doctrine"], wrap)
        if fragment.get("tags"):
            fields["tags"] = fragment["tags"]
    elif fragment.get("tags"):
        fields["tags"] = fragment["tags"]
    if bible_enabled(config) and cls.get("fragment_word", "full") == "full":
        fields[config["bible"].get("frontmatter_key", "성경구절")] = fragment_bible_links(fragment.get("bullets", []))
    content = [format_frontmatter(fields)]
    content.extend(f"- {bullet}" for bullet in fragment.get("bullets", []))
    content.extend(["", f"{backlink_label(mode)}: [[{main_basename}]]", ""])
    return "\n".join(content)


def bullet_key(text: Any) -> str:
    return compare_key(re.sub(r"\s+", " ", str(text)).strip())


def plan_merge(path: Path, new_bullets: list[str], main_basename: str, mode: str = "sermon") -> dict[str, Any]:
    """Plan an append-only merge into an existing fragment note.

    The pastor's frontmatter is reused byte-for-byte — including `modified` — so
    a merge adds bullets and nothing else. Classification the LLM proposed for
    this fragment is dropped on purpose; changing values the pastor already set
    is the backfill mode's job, not import's.
    """
    text = path.read_text(encoding="utf-8", errors="ignore")
    frontmatter, existing, trailer = parse_bullets(text)
    seen = {bullet_key(b) for b in existing}
    added: list[str] = []
    duplicate = 0
    for bullet in new_bullets:
        key = bullet_key(bullet)
        if not key:
            continue
        if key in seen:
            duplicate += 1
            continue
        seen.add(key)
        added.append(str(bullet).strip())

    backlink = f"{backlink_label(mode)}: [[{main_basename}]]"
    return {
        "frontmatter": frontmatter,
        "existing": existing,
        "trailer": trailer,
        "added": added,
        "duplicate": duplicate,
        "backlink_present": backlink in text,
        "backlink": backlink,
    }


def render_merged_fragment(merge: dict[str, Any], main_basename: str) -> str:
    """Rebuild the fragment with new bullets appended to the bullet block.

    Appending at end-of-file would put bullets after the backlink line, so the
    note is reassembled as frontmatter / bullets / trailer.
    """
    parts: list[str] = []
    if merge["frontmatter"]:
        parts.append(merge["frontmatter"].rstrip("\n"))
    parts.append("")
    parts.extend(f"- {bullet}" for bullet in merge["existing"])
    parts.extend(f"- {bullet}" for bullet in merge["added"])

    trailer = merge["trailer"].strip("\n")
    backlink = merge.get("backlink") or f"원본 설교: [[{main_basename}]]"
    if not merge["backlink_present"]:
        trailer = f"{trailer}\n{backlink}" if trailer else backlink
    if trailer:
        parts.extend(["", trailer])
    return "\n".join(parts) + "\n"


def load_prior_imports(log_folder: Path, mode: str = "sermon") -> tuple[set[str], set[str]]:
    """이전 manifest 들에서 이미 편입된 원고의 경로·sermon_id 를 모은다 (resume 용).

    신형 manifest 는 `sources` 배열(source·sermon_id·action)을 갖는다. 충돌로
    건너뛴 원고(`skip_conflict`)는 편입된 것이 아니므로 다음 실행에서 다시 보인다.
    구형 manifest 에는 summary.fragment_modes 의 키가 소스 경로라 그것으로 대신한다
    (구형은 충돌이 있으면 아예 쓰지 못했으므로 전부 편입된 원고다).
    강의 정리 기록(kind = lecture)은 강의 정리끼리만 본다 — 전에 자료 정리로 넣은 강의안도
    강의 노트로 다시 정리할 수 있게(설교·자료 정리끼리는 지금처럼 서로의 기록을 본다).
    """
    paths: set[str] = set()
    ids: set[str] = set()
    if not log_folder.exists():
        return paths, ids
    for manifest_path in sorted(log_folder.glob("import-manifest-*.json")):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(manifest, dict) or (manifest.get("kind") == "lecture") != (mode == "lecture"):
            continue
        rows = manifest.get("sources")
        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict) or row.get("action") == "skip_conflict":
                    continue
                if str(row.get("source") or ""):
                    paths.add(str(row["source"]))
                if str(row.get("sermon_id") or ""):
                    ids.add(str(row["sermon_id"]))
            continue
        modes = (manifest.get("summary") or {}).get("fragment_modes") or {}
        paths.update(str(source) for source in modes)
    return paths, ids


def build_plan(input_path: Path, config: dict[str, Any], llm_fragments: dict[str, Any] | None = None, llm_word: dict[str, Any] | None = None,
               resume: bool = False, use_cache: bool = True, mode: str = "sermon") -> dict[str, Any]:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    vault = Path(config["vault"]["path"]).expanduser()
    if not vault.exists():
        raise FileNotFoundError(f"vault not found: {vault}")
    section = section_of(mode)
    # 자료·강의 정리의 설정 칸(materials / lectures) — 폴더·이름 틀·기본 분류가 여기 있다.
    materials = (config.get(section) or {}) if mode in ("material", "lecture") else {}
    if mode in ("material", "lecture"):
        if not str(materials.get("main_folder") or "").strip() or not str(materials.get("fragment_folder") or "").strip():
            raise ValueError(f"{MODE_LABEL[mode]} 폴더({section}.main_folder · fragment_folder)가 설정에 없습니다 — "
                             "첫 설정을 먼저 해 주세요")
        fragment_folder = vault / ensure_relative_folder(materials["fragment_folder"])
    else:
        # 구분별 폴더는 파일마다 달라질 수 있어 아래 루프에서 정한다.
        fragment_folder = vault / ensure_relative_folder(config["output"]["fragment_folder"])
    log_folder = vault / ensure_relative_folder(config["output"]["log_folder"])
    # collision_policy 는 메인 노트 전용, fragment_collision_policy 는 조각 전용.
    collision_policy = config["naming"].get("collision_policy", "ask")
    fragment_policy = config["naming"].get("fragment_collision_policy", "skip")
    if fragment_policy == "merge" and "{title}" not in config["naming"].get("fragment_note_pattern", ""):
        # 파일명이 제목과 같지 않으면 같은 조각을 다시 찾을 수 없어 병합이 성립하지 않는다.
        fragment_policy = "skip"
    files, excluded = walk_inputs(input_path, config, section)
    main_pattern = (str(materials.get("main_note_pattern") or "{title}.md") if mode in ("material", "lecture")
                    else config["naming"]["main_note_pattern"])
    # 자료 = 설정의 Route 로 고정(새로 들여온 자료). 강의 = 설정의 Route 는 기본값 — 편마다 분석이 고른 값이 먼저다
    # (이미 한 강의 = 완료 · 준비 중인 강의안 = 작업이 한 폴더에 섞인다). 강의 Outcome 은 설정 값이 있으면 고정.
    fixed_material_route = str(materials.get("route") or "").strip() if mode == "material" else ""
    default_lecture_route = str(materials.get("route") or "").strip() if mode == "lecture" else ""
    fixed_lecture_outcome = str(materials.get("outcome") or "").strip() if mode == "lecture" else ""
    llm_fragments = llm_fragments or {}
    llm_word = llm_word or {}
    used_fragment_names: set[str] = set()
    used_main_names: set[str] = set()
    items = []
    failures = []
    resumed: list[dict[str, Any]] = []
    prior_paths: set[str] = set()
    prior_ids: set[str] = set()
    if resume:
        prior_paths, prior_ids = load_prior_imports(log_folder, mode)
    for source in files:
        if resume and str(source) in prior_paths:
            # 경로가 일치하면 추출(변환)도 하기 전에 건너뛴다.
            resumed.append({"source": str(source), "match": "path"})
            continue
        try:
            warnings: list[str] = []
            extracted = extract_cached(source) if use_cache else extract_text(source)
            text = str(extracted["text"])
            meta = (material_meta(source, text, config, section) if mode in ("material", "lecture")
                    else extract_meta(source, text, config))
            if resume and str(meta.get("sermon_id") or "") in prior_ids:
                # 파일이 옮겨지거나 이름이 바뀌어도 같은 원고(sermon_id)면 잡는다.
                resumed.append({"source": str(source), "match": "sermon_id",
                                "sermon_id": str(meta["sermon_id"])})
                continue
            warnings.extend(str(w) for w in (extracted.get("warnings") or []))
            sermon_kind = str(meta.get("sermon_kind") or "")
            main_name = apply_pattern(main_pattern, note_name_values(meta))
            main_name = unique_name(main_name.removesuffix(".md"), used_main_names)
            if mode in ("material", "lecture"):
                main_path = vault / ensure_relative_folder(materials["main_folder"]) / main_name
            else:
                main_path = main_folder_for(vault, config, sermon_kind) / main_name
                if config.get("sermon_kinds", {}).get("enabled") and not sermon_kind:
                    warnings.append(f"설교 구분을 알 수 없습니다 — 기본 폴더에 넣습니다: {source.name}")

            raw_fragments = lookup_injection(llm_fragments, source)
            if raw_fragments is not None:
                fragments = sanitize_llm_fragments(raw_fragments, config, warnings)
                fragment_mode = "llm"
            else:
                fragments = split_fragments(text, meta["sermon_id"])
                fragment_mode = "deterministic"
                if llm_fragments:
                    warnings.append("LLM 조각 없음 — 결정론 분해로 fallback")

            word = None
            if config["classification"].get("use_word"):
                raw_word = lookup_injection(llm_word, source)
                if raw_word is not None:
                    word = sanitize_word(raw_word, config, warnings, sermon_kind)
                else:
                    warnings.append("WORD 제안 없음 — 분류 frontmatter를 비워 둠")
                if fixed_material_route:
                    # 자료는 설정에서 정한 「입력」 성격 값으로 — 목사님이 온보딩에서 확인한 값이다.
                    word = word or {"world": [], "outcome": [], "route": [], "doctrine": [], "tags": []}
                    word["route"] = validate_allowed([fixed_material_route],
                                                     config["classification"].get("route_values", []),
                                                     warnings, "route(자료 기본값)")
                if default_lecture_route or fixed_lecture_outcome:
                    word = word or {"world": [], "outcome": [], "route": [], "doctrine": [], "tags": []}
                    if default_lecture_route and not word.get("route"):
                        # 강의 Route 는 기본값 — 이 편의 분석 값(허용 목록 안)이 없을 때만 설정 값을 쓴다.
                        word["route"] = validate_allowed([default_lecture_route],
                                                         config["classification"].get("route_values", []),
                                                         warnings, "route(강의 기본값)")
                    if fixed_lecture_outcome:
                        # 강의 Outcome 은 설정 값으로 고정 — 목록에 없는 값이면 알리고 분석 값을 둔다.
                        fixed = validate_allowed([fixed_lecture_outcome],
                                                 config["classification"].get("outcome_values", []),
                                                 warnings, "outcome(강의 설정값)")
                        if fixed:
                            word["outcome"] = fixed

            main_basename = main_name.removesuffix(".md")
            main_action = "create"
            if main_path.exists():
                main_action = "skip" if collision_policy == "skip" else "conflict"

            fragment_outputs = []
            for idx, fragment in enumerate(fragments, 1):
                pattern_values = {
                    "sermon_id": meta["sermon_id"],
                    "title": fragment["title"],
                    "index": f"{idx:02d}",
                    "date": meta.get("date", ""),
                    "yymmdd": meta.get("yymmdd", ""),
                    "target": meta.get("target", ""),
                    "kind": sermon_kind,
                    "label": str(meta.get("label", "")),
                }
                frag_name = apply_pattern(config["naming"]["fragment_note_pattern"], pattern_values)
                frag_name = unique_name(frag_name.removesuffix(".md"), used_fragment_names)
                frag_path = fragment_folder / frag_name
                basename = frag_name.removesuffix(".md")
                if fragment_mode == "llm":
                    # 스타일 경고만 남긴다 — 제목을 거부하면 그 조각의 설교 내용이 유실된다.
                    warnings.extend(check_title_style(fragment["title"],
                                                      title_kind(fragment["title"], fragment.get("kind", "argument"), mode)))

                exists = frag_path.exists()
                action = "create"
                merge_info = None
                content = render_fragment_note(fragment, main_basename, config, mode, word)
                if exists:
                    if fragment_policy == "merge":
                        merge_info = plan_merge(frag_path, fragment.get("bullets", []), main_basename, mode)
                        if merge_info["added"] or not merge_info["backlink_present"]:
                            action = "merge"
                            content = render_merged_fragment(merge_info, main_basename)
                        else:
                            # 추가할 것이 없으면 파일을 건드리지 않는다 (mtime 보존)
                            action = "skip"
                    elif fragment_policy == "skip":
                        action = "skip"
                    else:
                        action = "conflict"

                entry: dict[str, Any] = {
                    "title": fragment["title"],
                    "kind": fragment.get("kind", "argument"),
                    "path": str(frag_path),
                    "basename": basename,
                    "exists": exists,
                    "action": action,
                    "content": content,
                    "bullets": fragment.get("bullets", []),
                }
                if config["classification"].get("use_word"):
                    # 자동 검토(review_plan.py)가 조각마다 W·O·R·D·tags 를 본다.
                    entry["word"] = fragment_word(fragment, word, config, mode)
                if merge_info is not None:
                    entry["merge"] = {
                        "added": merge_info["added"],
                        "added_bullets": len(merge_info["added"]),
                        "duplicate_bullets": merge_info["duplicate"],
                        "existing_bullets": len(merge_info["existing"]),
                    }
                    if merge_info["added"] and fragment.get("doctrine"):
                        warnings.append(
                            f"조각 '{fragment['title']}': 기존 노트에 병합 — 분류 제안은 "
                            "기존 frontmatter 를 보존하기 위해 적용하지 않았습니다"
                        )
                fragment_outputs.append(entry)
            warnings.extend(f"ambiguous bible ref: {r.get('raw')}" for r in meta["bible_refs"] if r.get("status") != "ok")
            items.append({
                "source": str(source),
                "meta": meta,
                "fragment_mode": fragment_mode,
                "word": word,
                "sermon_kind": sermon_kind,
                "chars": len(text),
                "main": {
                    "path": str(main_path),
                    "basename": main_basename,
                    "exists": main_path.exists(),
                    "action": main_action,
                    "sermon_kind": sermon_kind,
                    "content": render_main_note(meta, text, fragment_outputs, word, config, mode),
                },
                "fragments": fragment_outputs,
                "warnings": warnings,
            })
        except Exception as exc:
            failures.append({"source": str(source), "error": str(exc), "type": type(exc).__name__})
    return {"created": datetime.now().isoformat(timespec="minutes"), "mode": "dry-run", "kind": mode,
            "vault": str(vault), "log_folder": str(log_folder), "items": items, "failures": failures, "resumed": resumed,
            "excluded": excluded}


def summarize_plan(plan: dict[str, Any]) -> dict[str, Any]:
    files = []
    conflicts = []
    merges = []
    skips = []
    warnings = []
    by_kind: dict[str, int] = {}
    classified: list[dict[str, Any]] = []
    for item in plan["items"]:
        main = item["main"]
        main_action = main.get("action", "create")
        word = item.get("word")
        if isinstance(word, dict):
            # 쓰기 전 미리보기에 노트마다 W·O·R·D 를 보여 드린다(자료가 엉뚱한 영역으로 가는 것을 쓰기 전에 잡는다).
            classified.append({"note": main.get("basename") or Path(main["path"]).stem,
                               "world": list(word.get("world") or []),
                               "outcome": list(word.get("outcome") or []),
                               "route": list(word.get("route") or []),
                               "doctrine": list(word.get("doctrine") or [])})
        sermon_kind = str(item.get("sermon_kind") or "")
        by_kind[sermon_kind or "(구분 없음)"] = by_kind.get(sermon_kind or "(구분 없음)", 0) + 1
        files.append({"kind": "main", "path": main["path"], "exists": main["exists"],
                      "action": main_action, "sermon_kind": sermon_kind})
        if main_action == "conflict":
            conflicts.append(main["path"])
        for frag in item["fragments"]:
            action = frag.get("action", "create")
            row: dict[str, Any] = {"kind": "fragment", "path": frag["path"],
                                   "exists": frag["exists"], "action": action}
            if frag.get("merge"):
                row["added_bullets"] = frag["merge"]["added_bullets"]
                row["duplicate_bullets"] = frag["merge"]["duplicate_bullets"]
            files.append(row)
            if action == "conflict":
                conflicts.append(frag["path"])
            elif action == "merge":
                merges.append({"path": frag["path"], "title": frag["title"],
                               "added_bullets": frag["merge"]["added_bullets"],
                               "duplicate_bullets": frag["merge"]["duplicate_bullets"]})
            elif action == "skip":
                skips.append(frag["path"])
        warnings.extend(item.get("warnings", []))
    warnings.extend(plan.get("notes", []))
    return {
        "created": plan["created"],
        "sources": len(plan["items"]),
        "failed_sources": len(plan.get("failures", [])),
        "resumed_sources": len(plan.get("resumed", [])),
        "resumed": plan.get("resumed", []),
        # 이름에 설교가 아닌 표시(input.exclude_words — 주보·광고 …)가 있어 뺀 파일
        "excluded_sources": len(plan.get("excluded", [])),
        "excluded": plan.get("excluded", []),
        "planned_files": len(files),
        "by_sermon_kind": by_kind,
        "fragment_modes": {item["source"]: item.get("fragment_mode", "") for item in plan["items"]},
        "classification": classified,
        "conflicts": conflicts,
        "merges": merges,
        "skips": skips,
        "warnings": warnings,
        "failures": plan.get("failures", []),
        "files": files,
    }


def write_plan(plan: dict[str, Any], config: dict[str, Any], skip_conflicts: bool = False) -> Path:
    if config["safety"].get("overwrite_existing"):
        raise ValueError("overwrite_existing is forbidden")
    summary = summarize_plan(plan)
    if summary["conflicts"] and not skip_conflicts:
        # 기본값은 지금까지처럼 전체 중단. --skip-conflicts 는 dry-run 미리보기에서
        # 충돌 목록을 승인받은 뒤에만 쓴다 — 충돌 설교만 건너뛰고 나머지를 쓴다.
        raise FileExistsError("existing notes block write: " + "; ".join(summary["conflicts"][:10]))

    written: list[str] = []
    skipped: list[str] = []
    merged: list[str] = []
    files_log: list[dict[str, Any]] = []
    sources_log: list[dict[str, Any]] = []

    for item in plan["items"]:
        main_path = Path(item["main"]["path"])
        sermon_kind = str(item.get("sermon_kind") or "")
        source_row = {"source": item.get("source", ""),
                      "sermon_id": str((item.get("meta") or {}).get("sermon_id") or ""),
                      "main": str(main_path)}
        main_action = item["main"].get("action", "create")
        if main_action == "conflict" and skip_conflicts:
            main_action = "skip_conflict"
        if main_action == "create" and main_path.exists():
            # 계획 이후 나타난 노트 — 승인 없이 덮어쓰지 않는다.
            if not skip_conflicts:
                raise FileExistsError(f"existing note appeared before write: {main_path}")
            main_action = "skip_conflict"
        if main_action in ("skip", "skip_conflict"):
            # Skip the whole sermon so no fragment points at an unchanged main note.
            skipped.append(str(main_path))
            skipped.extend(frag["path"] for frag in item["fragments"])
            files_log.append({"path": str(main_path), "kind": "main", "action": main_action,
                              "sermon_kind": sermon_kind})
            sources_log.append({**source_row, "action": main_action})
            continue
        main_path.parent.mkdir(parents=True, exist_ok=True)
        main_path.write_text(item["main"]["content"], encoding="utf-8")
        written.append(str(main_path))
        files_log.append({"path": str(main_path), "kind": "main", "action": "create",
                          "sermon_kind": sermon_kind})
        sources_log.append({**source_row, "action": "create"})

        for frag in item["fragments"]:
            frag_path = Path(frag["path"])
            action = frag.get("action", "create")
            row: dict[str, Any] = {"path": str(frag_path), "kind": "fragment", "action": action}

            if action == "skip":
                skipped.append(str(frag_path))
                files_log.append(row)
                continue

            if action == "conflict":
                if not skip_conflicts:
                    raise FileExistsError(f"existing fragment blocks write: {frag_path}")
                # 메인 노트의 [[링크]]는 이미 있는 동명 조각을 가리키게 된다.
                skipped.append(str(frag_path))
                files_log.append({**row, "action": "skip_conflict"})
                continue

            if action == "merge":
                before = frag_path.read_text(encoding="utf-8", errors="ignore")
                frag_path.write_text(frag["content"], encoding="utf-8")
                after = frag_path.read_text(encoding="utf-8")
                # 병합은 append-only 다. 기존 frontmatter 와 글머리가 결과에 그대로
                # 남아 있지 않으면 되돌린다 — 목사님이 쓴 것을 고치는 경로는 없다.
                old_fm, old_bullets, _ = parse_bullets(before)
                lost = [b for b in old_bullets if b and b not in after]
                if (old_fm and old_fm not in after) or lost:
                    frag_path.write_text(before, encoding="utf-8")
                    raise ValueError(f"merge가 기존 내용을 보존하지 못해 되돌렸습니다: {frag_path}")
                merged.append(str(frag_path))
                info = frag.get("merge", {})
                row["added_bullets"] = info.get("added_bullets", 0)
                row["duplicate_bullets"] = info.get("duplicate_bullets", 0)
                files_log.append(row)
                continue

            if frag_path.exists():
                skipped.append(str(frag_path))
                files_log.append({**row, "action": "skip"})
                continue
            frag_path.parent.mkdir(parents=True, exist_ok=True)
            frag_path.write_text(frag["content"], encoding="utf-8")
            written.append(str(frag_path))
            files_log.append(row)

    log_folder = Path(plan["log_folder"])
    log_folder.mkdir(parents=True, exist_ok=True)
    manifest = {
        "created": datetime.now().isoformat(timespec="minutes"),
        # 정리 갈래(sermon·material·lecture) — 검증(verify_output)이 갈래별 표지(「본 강의 적용:」 …)를 본다.
        "kind": str(plan.get("kind") or "sermon"),
        "written": written,
        "skipped": skipped,
        "merged": merged,
        "files": files_log,
        "sources": sources_log,
        "summary": summary,
    }
    manifest_path = new_manifest_path(log_folder, datetime.now().strftime('%Y%m%d-%H%M%S'))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path


def new_manifest_path(log_folder: Path, stamp: str) -> Path:
    """이번 쓰기의 기록 파일 — 같은 초에 또 쓰면 `-2`·`-3` 을 붙여 앞 기록을 덮지 않는다.

    자료를 하나씩 차례로 쓰면 1초 안에 여러 번 쓴다. 이어서 정리(--resume)가 이 기록들로
    이미 정리한 원고를 가리므로, 덮이면 정리한 원고가 「안 한 것」으로 보인다(2026-12-02 써 보기).
    """
    path = log_folder / f"import-manifest-{stamp}.json"
    serial = 2
    while path.exists():
        path = log_folder / f"import-manifest-{stamp}-{serial}.json"
        serial += 1
    return path


def form_preview(plan: dict[str, Any], fragments: int = 2, original_chars: int = 400) -> dict[str, Any]:
    """「한 틀」 확인용 — 첫 원고의 메인 노트와 조각 몇 개를 실제로 만들어질 모양 그대로.

    원문 보존 영역은 앞부분만 보인다(토큰 절약) — 그 아래는 원고 그대로라 볼 것이 없다.
    """
    marker = marker_of(str(plan.get("kind") or "sermon"))
    for item in plan.get("items") or []:
        main = str(item["main"]["content"])
        head, sep, tail = main.partition(marker)
        if sep and len(tail) > original_chars:
            tail = tail[:original_chars].rstrip() + "\n… (원문은 그대로 이어집니다)\n"
        frags = item.get("fragments") or []
        return {
            "source": Path(str(item["source"])).name,
            "main_path": item["main"]["path"],
            "main": head + sep + tail,
            "fragments": [{"path": f["path"], "content": f["content"]} for f in frags[:fragments]],
            "more_fragments": max(0, len(frags) - fragments),
        }
    return {}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="sermon/material/lecture file or folder")
    parser.add_argument("--mode", choices=list(MODES), default="sermon",
                        help="sermon = 설교 정리, material = 자료 정리(materials.* 폴더·형식), "
                             "lecture = 강의 정리(lectures.* 폴더·형식·기본 분류)")
    parser.add_argument("--show-form", action="store_true",
                        help="첫 원고의 메인 노트·조각 2개를 실제 모양 그대로 함께 낸다(한 틀 확인)")
    parser.add_argument("--review", action="store_true",
                        help="쓰기 전 자동 검토(조각 품질·조각마다 WORD 완비)를 함께 낸다")
    parser.add_argument("--accept-review", action="store_true",
                        help="검토의 '고칠 것'이 남아 있어도 쓴다 — 목록을 보여 드리고 그대로 진행하라고 하셨을 때만")
    parser.add_argument("--config", help="config JSON path")
    parser.add_argument("--fragments", help="LLM 조각 분해 결과 JSON — 파일 또는 청크 JSON 폴더 (source 경로/파일명 → 조각 목록)")
    parser.add_argument("--word", help="LLM WORD 분류 제안 JSON — 파일 또는 청크 JSON 폴더 (source 경로/파일명 → 분류 객체)")
    parser.add_argument("--chunks", help="조각+분류를 한 파일에 담은 청크 JSON — 파일 또는 폴더 "
                                         "(source → {\"fragments\": [...], \"word\": {...}}) · 묶음마다 파일 하나")
    parser.add_argument("--write", action="store_true", help="write files; default is dry-run only")
    parser.add_argument("--approve", default="", help="must be WRITE for --write")
    parser.add_argument("--full", action="store_true", help="include generated content in dry-run JSON")
    parser.add_argument("--resume", action="store_true", help="이전 manifest에 기록된 원고는 건너뛴다 (경로 또는 sermon_id 일치)")
    parser.add_argument("--skip-conflicts", action="store_true", help="충돌 노트만 건너뛰고 나머지를 쓴다 — dry-run에서 충돌 목록 승인 후에만")
    parser.add_argument("--no-cache", action="store_true", help="추출 캐시를 쓰지 않고 매번 다시 변환한다")
    args = parser.parse_args(argv[1:])

    config = load_config(args.config)
    notes: list[str] = []
    llm_fragments = load_injection(args.fragments, notes)
    llm_word = load_injection(args.word, notes)
    if args.chunks:
        chunk_fragments, chunk_word = split_chunks(load_injection(args.chunks, notes))
        llm_fragments.update(chunk_fragments)
        llm_word.update(chunk_word)
    try:
        plan = build_plan(Path(args.input).expanduser(), config, llm_fragments, llm_word,
                          resume=args.resume, use_cache=not args.no_cache, mode=args.mode)
    except (ValueError, FileNotFoundError) as exc:
        # 설정이 덜 됐을 때(자료 폴더 없음·볼트 없음) — 파이썬 오류 대신 읽을 수 있는 안내로.
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    plan["notes"] = notes
    summary = summarize_plan(plan)
    from review_plan import review
    if args.write:
        if args.approve != "WRITE":
            print(json.dumps({"status": "blocked", "reason": "--write requires --approve WRITE", "summary": summary}, ensure_ascii=False, indent=2))
            return 2
        checked = review(plan, config)
        if checked["errors"] and not args.accept_review:
            # 「다시 승인」 고리 — 고칠 것이 남은 채로는 쓰지 않는다.
            print(json.dumps({"status": "blocked_review", "reason": "자동 검토에서 고칠 것이 남았습니다",
                              "review": checked, "summary": summary}, ensure_ascii=False, indent=2))
            return 3
        try:
            manifest = write_plan(plan, config, skip_conflicts=args.skip_conflicts)
        except FileExistsError as exc:
            print(json.dumps({"status": "blocked", "reason": str(exc), "summary": summary}, ensure_ascii=False, indent=2))
            return 1
        print(json.dumps({"status": "written", "manifest": str(manifest), "summary": summary,
                          "review": {k: checked[k] for k in ("status", "errors", "warnings")}},
                         ensure_ascii=False, indent=2))
        return 0
    out: dict[str, Any] = plan if args.full else {"status": "dry-run", "summary": summary}
    if args.show_form:
        out["form_preview"] = form_preview(plan)
    if args.review:
        out["review"] = review(plan, config)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
