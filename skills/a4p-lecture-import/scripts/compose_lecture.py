#!/usr/bin/env python3
"""새 강의안 짜기 — 쌓인 강의 조각(원하면 설교·자료 조각도)을 엮어 강의안 초안 노트 1장을 만든다.

    python3 scripts/compose_lecture.py search  --config "{config}" --query "낱말 …" [--scope lecture|all] [--limit 40]
    python3 scripts/compose_lecture.py preview --config "{config}" --plan "{work}/compose-plan.json"
    python3 scripts/compose_lecture.py write   --config "{config}" --plan "{work}/compose-plan.json" --write --approve WRITE

search   조각 후보를 짧게 낸다(제목·분류·글머리 글자 수·원본 링크·점수). 조각 본문은 내보내지 않는다.
         조각 폴더(강의 — scope all 이면 설교·자료 조각 폴더도)만 읽는다. 볼트의 다른 폴더는 읽지 않는다.
preview  모델이 쓴 계획 JSON 을 검사하고, 만들어질 노트를 본문 그대로 보여 준다. 아무것도 쓰지 않는다.
write    preview 와 같은 검사를 다시 하고, 승인(--approve WRITE)이 있을 때만 초안 노트 1장을 쓴다.
         같은 이름의 노트가 있으면 쓰지 않고 멈춘다(conflict). 쓴 뒤 [[링크]]가 볼트의 실제 파일로
         모두 이어지는지 검증해 함께 낸다.

계획 JSON(모델이 쓴다):
  {"topic": "주제", "audience": "대상", "minutes": 40, "emphasis": "(선택)",
   "intro_minutes": 2, "outro_minutes": 2,
   "units": [{"heading": "단원 제목", "minutes": 10,
              "fragments": [{"title": "조각 제목 그대로", "note": "(선택) 한 줄"}]}],
   "gaps": ["조각이 없어 새로 준비할 곳"],
   "word": {"world": ["1~2개"], "doctrine": ["0~6개"], "tags": ["3~8개"]}}

설정: lectures.{fragment_folder, main_folder, draft_folder, outcome} · 설교 조각 = output.fragment_folder ·
      자료 조각 = materials.fragment_folder. 엔진이 lectures 를 모르는 판이면 빈 칸으로 다룬다.
frontmatter 는 YAML 표준 파서로 읽지 않는다(정규식). 원본·기존 노트는 고치지 않는다.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import argparse
import json
import math
import os
import re
import sys
from typing import Any, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_notes import as_list, decorate_values, validate_allowed, validate_tags  # noqa: E402
from config_loader import load_config  # noqa: E402
from list_fragments import similarity  # noqa: E402
from note_utils import (  # noqa: E402
    FORBIDDEN_FILENAME_CHARS,
    collapse_separators,
    compare_key,
    ensure_relative_folder,
    format_frontmatter,
    nfc,
    sanitize_title,
    strip_wikilink,
    value_key,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

SCOPES = ("lecture", "sermon", "material")
FOLDER_KEYS = {
    "lecture": "lectures.fragment_folder",
    "sermon": "output.fragment_folder",
    "material": "materials.fragment_folder",
}

VS16 = chr(0xFE0F)                    # 이모지 꼴 고르개 — 비교할 때만 뗀다
BOM = chr(0xFEFF)
GAP_HEADING = "### " + chr(0x26A0) + VS16 + " 빈틈 — 조각이 없어 새로 준비할 곳"
SOURCE_HEADING = "### " + chr(0x1F4CE) + " 출처"

MAX_READ = 200_000          # 조각 한 장에서 읽는 글자 수 상한(아주 긴 노트가 섞여도 느려지지 않게)
VAULT_SCAN_CAP = 300_000    # 링크 확인 때 볼트 전체 이름을 훑는 상한
NAME_TOPIC_MAX = 60         # 파일 이름에 넣는 주제·대상 글자 수 상한(윈도우 경로 길이)
NAME_AUDIENCE_MAX = 30
LIMIT_MAX = 200

FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
BULLET_RE = re.compile(r"^\s*[-*+]\s+(.*\S)\s*$")
SOURCE_RE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*)?원본\s*(?:강의|자료|설교)(?:\*\*)?\s*[:：]\s*(?P<rest>.+)$")
WIKILINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")
# 찾는 낱말 끝의 조사 — 「습관을」로 찾아도 「습관」이 든 조각이 걸리게(긴 것부터 뗀다)
JOSA = tuple(sorted(("에서는", "으로는", "에게서", "에서", "에게", "으로", "까지", "부터", "처럼", "보다", "이란",
                     "은", "는", "이", "가", "을", "를", "의", "에", "로", "와", "과", "도", "만", "란"),
                    key=len, reverse=True))
WEIGHTS = {"title": 5.0, "tags": 3.0, "doctrine": 2.0, "world": 1.5, "bullets": 1.0}


class SetupError(Exception):
    """설정이 덜 됐다 — 첫 설정으로 돌려보낸다(needs_setup)."""


class Report:
    """막는 것(issues — code·message·fix)과 알릴 것(warnings)."""

    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = []
        self.warnings: list[str] = []

    def issue(self, code: str, message: str, fix: str = "", **extra: Any) -> None:
        item: dict[str, Any] = {"code": code, "message": message}
        if fix:
            item["fix"] = fix
        item.update(extra)
        self.issues.append(item)

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


# ── 설정 ─────────────────────────────────────────────────────────────

def text_of(value: Any) -> str:
    return str(value or "").strip()


def lectures_of(config: dict[str, Any]) -> dict[str, Any]:
    block = config.get("lectures")
    if block is None:
        return {}  # 엔진이 아직 lectures 를 모르는 판 — 빈 칸으로
    if not isinstance(block, dict):
        raise SetupError("설정의 lectures 칸이 올바르지 않습니다 — 강의 정리 첫 설정을 다시 해 주세요")
    return block


def vault_of(config: dict[str, Any]) -> Path:
    raw = text_of((config.get("vault") or {}).get("path"))
    if not raw:
        raise SetupError("볼트 경로(vault.path)가 설정에 없습니다 — 첫 설정을 먼저 해 주세요")
    vault = Path(raw).expanduser()
    if not vault.is_dir():
        raise SetupError(f"볼트 폴더를 찾지 못했습니다: {vault}")
    return vault


def folder_path(vault: Path, rel: str, key: str) -> Path:
    try:
        return vault / ensure_relative_folder(rel)
    except ValueError as exc:
        raise SetupError(f"{key} 는 볼트 안 폴더여야 합니다: {rel}") from exc


def fragment_folders(config: dict[str, Any]) -> dict[str, str]:
    return {
        "lecture": text_of(lectures_of(config).get("fragment_folder")),
        "sermon": text_of((config.get("output") or {}).get("fragment_folder")),
        "material": text_of((config.get("materials") or {}).get("fragment_folder")),
    }


def require_lecture_folder(folders: dict[str, str]) -> None:
    if not folders["lecture"]:
        raise SetupError("강의 조각 폴더(lectures.fragment_folder)가 설정에 없습니다 — 강의 정리 첫 설정을 먼저 해 주세요")


def draft_folder(config: dict[str, Any]) -> tuple[str, str]:
    """(볼트 기준 폴더, 설정 키) — 초안 폴더, 비면 강의 노트 폴더."""
    lec = lectures_of(config)
    for key in ("draft_folder", "main_folder"):
        rel = text_of(lec.get(key))
        if rel:
            return rel, f"lectures.{key}"
    raise SetupError("강의안 초안을 둘 폴더(lectures.draft_folder — 비면 lectures.main_folder)가 설정에 없습니다 — "
                     "강의 정리 첫 설정을 먼저 해 주세요")


def seed_folders(vault: Path, config: dict[str, Any]) -> list[Path]:
    """링크 확인 때 먼저 볼 노트 폴더(강의·자료·설교 노트, 초안) — 못 찾으면 그때 볼트 전체 이름을 본다."""
    lec = lectures_of(config)
    kinds = (config.get("sermon_kinds") or {}).get("folder_by_kind") or {}
    rels = [lec.get("main_folder"), lec.get("draft_folder"), (config.get("materials") or {}).get("main_folder"),
            (config.get("output") or {}).get("main_sermon_folder"), *(kinds.values() if isinstance(kinds, dict) else [])]
    out: list[Path] = []
    for rel in rels:
        rel = text_of(rel)
        if not rel:
            continue
        try:
            path = vault / ensure_relative_folder(rel)
        except ValueError:
            continue
        if path.is_dir() and path not in out:
            out.append(path)
    return out


# ── 노트 읽기(정규식) ─────────────────────────────────────────────────

def iter_notes(folder: Path) -> Iterator[Path]:
    """폴더 안 .md — 점으로 시작하는 폴더·파일(.obsidian · .trash …)은 건너뛴다."""
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if not name.startswith(".") and name.lower().endswith(".md"):
                yield Path(root) / name


def read_text(path: Path, limit: int | None = MAX_READ) -> str:
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read(limit) if limit else fh.read()
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith(BOM):
        text = text[1:]
    return nfc(text)


def unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        inner = text[1:-1]
        return inner.replace('\\"', '"').replace("\\\\", "\\") if text[0] == '"' else inner.replace("''", "'")
    return text


def split_inline(text: str) -> list[str]:
    """`[a, "b, c", d]` 의 안쪽 — 따옴표 안의 쉼표에서는 나누지 않는다."""
    items: list[str] = []
    buf: list[str] = []
    quote = ""
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
        elif ch in "\"'" and not "".join(buf).strip():
            quote = ch
            buf.append(ch)
        elif ch == ",":
            items.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    items.append("".join(buf))
    return [unquote(item) for item in items if item.strip()]


def parse_note(text: str) -> tuple[dict[str, list[str]], str]:
    """(앞머리 키 → 값 목록, 본문). 스칼라·줄 목록·`[a, b]` 목록을 모두 목록으로 준다."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    fields: dict[str, list[str]] = {}
    current: str | None = None
    for line in m.group(1).split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s*-\s*(.*)$", line)
        if item and current is not None:
            value = unquote(item.group(1))
            if value:
                fields[current].append(value)
            continue
        if line[:1] in (" ", "\t"):
            continue  # 들여쓴 다른 줄(여러 줄 글 등)
        kv = re.match(r"^([^:]+):\s*(.*)$", line)
        if not kv:
            current = None
            continue
        key = kv.group(1).strip().lower()
        value = kv.group(2).strip()
        if not value:
            fields[key] = []
            current = key
        elif value.startswith("[") and value.endswith("]") and not value.startswith("[["):
            fields[key] = split_inline(value[1:-1])
            current = None
        else:
            fields[key] = [unquote(value)]
            current = None
    return fields, text[m.end():]


def link_target(inner: str) -> str:
    """`이름|별칭` · `이름#소제목` · `이름.md` → 이름."""
    target = inner.split("|", 1)[0].split("#", 1)[0].strip()
    if target.lower().endswith(".md"):
        target = target[:-3]
    return nfc(target).strip()


def clean_value(value: str) -> str:
    return nfc(strip_wikilink(unquote(value))).strip()


def fragment_record(scope: str, path: Path) -> dict[str, Any]:
    """조각 한 장 — 출력용 칸 + 찾기에만 쓰는 글머리(_bullets)."""
    fields, body = parse_note(read_text(path))
    bullets: list[str] = []
    sources: list[str] = []
    seen_sources: set[str] = set()
    for line in body.split("\n"):
        src = SOURCE_RE.match(line)
        if src:
            for inner in WIKILINK_RE.findall(src.group("rest")):
                target = link_target(inner)
                key = title_key(target)
                if target and key not in seen_sources:
                    seen_sources.add(key)
                    sources.append(target)
            continue
        bullet = BULLET_RE.match(line)
        if bullet:
            bullets.append(bullet.group(1).strip())
    tags: list[str] = []
    for raw in fields.get("tags", []) + fields.get("tag", []):
        for piece in re.split(r"[,\s]+", clean_value(raw)):
            piece = piece.lstrip("#").strip()
            if piece and piece not in tags:
                tags.append(piece)
    return {
        "title": nfc(path.stem),
        "scope": scope,
        "tags": tags,
        "doctrine": [v for v in (clean_value(x) for x in fields.get("doctrine", [])) if v],
        "world": [v for v in (clean_value(x) for x in fields.get("world", [])) if v],
        "bullets_chars": sum(len(b) for b in bullets),
        "sources": sources,
        "_bullets": bullets,
    }


def scan_fragment_files(vault: Path, config: dict[str, Any],
                        scopes: tuple[str, ...]) -> tuple[list[tuple[str, Path]], list[dict[str, Any]]]:
    """(조각 파일 [(scope, 경로)], 폴더 현황). 같은 폴더를 두 갈래가 함께 쓰면 앞 갈래(강의)로 한 번만."""
    folders = fragment_folders(config)
    seen: set[str] = set()
    files: list[tuple[str, Path]] = []
    infos: list[dict[str, Any]] = []
    for scope in scopes:
        rel = folders[scope]
        if not rel:
            continue
        try:
            root = folder_path(vault, rel, FOLDER_KEYS[scope])
        except SetupError as exc:
            if scope == "lecture":
                raise
            # 설교·자료 조각 폴더 설정이 잘못돼도 강의 초안은 막지 않는다 — 그 갈래만 건너뛰고 알린다.
            infos.append({"scope": scope, "folder": rel, "exists": False, "notes": 0, "error": str(exc)})
            continue
        info: dict[str, Any] = {"scope": scope, "folder": rel, "exists": root.is_dir(), "notes": 0}
        if root.is_dir():
            for path in iter_notes(root):
                key = os.path.normcase(os.path.abspath(str(path)))
                if key in seen:
                    continue
                seen.add(key)
                files.append((scope, path))
                info["notes"] += 1
        infos.append(info)
    return files, infos


# ── 찾기 ─────────────────────────────────────────────────────────────

def keys_of(text: str) -> tuple[str, str]:
    """(띄어 쓴 열쇠, 붙여 쓴 열쇠) — NFC · 이모지·표지·문장부호 빼고 · 소문자."""
    t = nfc(str(text)).replace("_", " ")
    t = re.sub(r"[^\w\s]", " ", t)
    spaced = re.sub(r"\s+", " ", t).strip().lower()
    return spaced, spaced.replace(" ", "")


def query_terms(query: str) -> list[str]:
    return list(dict.fromkeys(keys_of(query)[0].split()))


def variants(term: str) -> list[tuple[str, float]]:
    out = [(term, 1.0)]
    if re.search(r"[가-힣]$", term):
        for josa in JOSA:
            if term.endswith(josa) and len(term) - len(josa) >= 2:
                out.append((term[: -len(josa)], 0.7))
                break
    return out


def hit(pair: tuple[str, str], term: str) -> bool:
    spaced, packed = pair
    return term in spaced.split() if len(term) < 2 else term in packed


def count_hits(pair: tuple[str, str], term: str) -> int:
    spaced, packed = pair
    return spaced.split().count(term) if len(term) < 2 else packed.count(term)


def prepare(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": keys_of(record["title"]),
        "tags": [keys_of(t) for t in record["tags"]],
        "doctrine": [keys_of(v) for v in record["doctrine"]],
        "world": [keys_of(v) for v in record["world"]],
        "bullets": keys_of(" \n ".join(record["_bullets"])),
    }


def score_record(prepared: dict[str, Any], terms: list[str]) -> float:
    """제목(가장 크게) · 태그 · D · World · 글머리 순으로 점수 — 낱말을 많이 맞출수록 높다."""
    total = 0.0
    matched = 0
    for term in terms:
        best = 0.0
        for variant, weight in variants(term):
            s = 0.0
            if hit(prepared["title"], variant):
                s += WEIGHTS["title"]
            tag_hits = [t for t in prepared["tags"] if hit(t, variant)]
            if tag_hits:
                s += WEIGHTS["tags"] + (1.0 if any(t[1] == variant for t in tag_hits) else 0.0)
            if any(hit(v, variant) for v in prepared["doctrine"]):
                s += WEIGHTS["doctrine"]
            if any(hit(v, variant) for v in prepared["world"]):
                s += WEIGHTS["world"]
            n = count_hits(prepared["bullets"], variant)
            if n:
                s += WEIGHTS["bullets"] + 0.5 * min(n - 1, 2)
            best = max(best, s * weight)
        if best > 0:
            matched += 1
            total += best
    if not total:
        return 0.0
    if len(terms) > 1 and "".join(terms) in prepared["title"][1]:
        total += 3.0  # 낱말들이 제목에 이어서 나온다
    return round(total * (0.5 + 0.5 * matched / len(terms)), 2)


def other_scopes(vault: Path, folders: dict[str, str]) -> list[str]:
    """강의 조각 말고 더 찾아볼 수 있는 갈래(설정돼 있고 폴더가 있으며 강의 조각 폴더와 다른 것)."""
    lecture_root = os.path.normcase(os.path.abspath(str(vault / folders["lecture"])))
    out: list[str] = []
    for scope in ("sermon", "material"):
        rel = folders[scope]
        if not rel:
            continue
        try:
            root = vault / ensure_relative_folder(rel)
        except ValueError:
            continue
        if root.is_dir() and os.path.normcase(os.path.abspath(str(root))) != lecture_root:
            out.append(scope)
    return out


def cmd_search(args: argparse.Namespace, config: dict[str, Any]) -> tuple[dict[str, Any], int]:
    vault = vault_of(config)
    folders = fragment_folders(config)
    require_lecture_folder(folders)
    terms = query_terms(args.query)
    if not terms:
        return {"status": "error", "error": "찾을 낱말이 없습니다 — --query 에 낱말을 적어 주세요(이모지·기호만으로는 찾지 않습니다)"}, 2
    scopes = SCOPES if args.scope == "all" else ("lecture",)
    files, infos = scan_fragment_files(vault, config, scopes)
    results: list[dict[str, Any]] = []
    for scope, path in files:
        try:
            record = fragment_record(scope, path)
        except OSError:
            continue
        score = score_record(prepare(record), terms)
        if score <= 0:
            continue
        record.pop("_bullets", None)
        record["score"] = score
        results.append(record)
    order = {scope: i for i, scope in enumerate(SCOPES)}
    results.sort(key=lambda r: (-r["score"], order[r["scope"]], r["title"]))
    limit = max(1, min(int(args.limit), LIMIT_MAX))
    out: dict[str, Any] = {
        "status": "ok",
        "query": terms,
        "scope": args.scope,
        "folders": infos,
        "scanned": len(files),
        "matched": len(results),
        "shown": min(len(results), limit),
    }
    if args.scope == "lecture":
        out["other_scopes"] = other_scopes(vault, folders)
    lecture_info = next((i for i in infos if i["scope"] == "lecture"), None)
    if lecture_info and not lecture_info["exists"]:
        out["note"] = "강의 조각 폴더가 아직 없습니다 — 강의를 먼저 정리하면 조각이 쌓입니다"
    elif not results:
        out["note"] = "맞는 조각이 없습니다 — 비슷한 말·더 넓은 말로 다시 찾아 보세요"
    out["results"] = results[:limit]
    return out, 0


# ── 계획 검사 ─────────────────────────────────────────────────────────

def title_key(text: str) -> str:
    """조각 제목 비교 열쇠 — NFC · 이모지 고르개 없이 · [[ ]]·별칭·소제목·.md 떼고 · 띄어쓰기 하나로."""
    t = nfc(str(text)).replace(VS16, "").strip()
    if t.startswith("[[") and t.endswith("]]"):
        t = t[2:-2]
    t = t.split("|", 1)[0].split("#", 1)[0].strip()
    if t.lower().endswith(".md"):
        t = t[:-3]
    t = t.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"\s+", " ", t).strip().casefold()


def bare_key(key: str) -> str:
    """제목 앞 표지(💡·🛠️ …)를 뗀 열쇠."""
    return re.sub(r"^[^\w]+", "", key).strip()


class FragmentIndex:
    """조각 이름표 — 제목이 볼트에 있는지(내용은 읽지 않는다)."""

    def __init__(self, files: list[tuple[str, Path]]) -> None:
        self.exact: dict[str, list[tuple[str, Path]]] = {}
        self.bare: dict[str, list[tuple[str, Path]]] = {}
        for scope, path in files:
            key = title_key(path.stem)
            self.exact.setdefault(key, []).append((scope, path))
            self.bare.setdefault(bare_key(key), []).append((scope, path))

    def find(self, title: str) -> tuple[list[tuple[str, Path]], str]:
        key = title_key(title)
        if key in self.exact:
            return self.exact[key], "exact"
        hits = self.bare.get(bare_key(key)) or []
        if hits and len({title_key(p.stem) for _, p in hits}) == 1:
            return hits, "bare"
        return [], ""

    def suggest(self, title: str, top: int = 3) -> list[str]:
        scored = sorted(((similarity(title, nfc(entries[0][1].stem)), nfc(entries[0][1].stem))
                         for entries in self.exact.values()), key=lambda pair: pair[0], reverse=True)
        return [stem for score, stem in scored[:top] if score >= 0.4]


def as_minutes(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None  # JSON 의 NaN·Infinity 는 분이 아니다
    if isinstance(value, str):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:분)?\s*", value)
        if m:
            return float(m.group(1))
    return None


def num(value: float) -> int | float:
    return int(value) if float(value).is_integer() else round(value, 2)


def fmt_min(value: float) -> str:
    return str(num(value))


def one_line(value: Any) -> str:
    return re.sub(r"\s+", " ", nfc(str(value if value is not None else ""))).strip()


def heading_text(value: Any) -> str:
    """제목·대상 — 한 줄로, [[ ]] 는 빼서 링크가 생기지 않게."""
    return one_line(value).replace("[[", "").replace("]]", "").strip()


def gap_text(value: Any) -> str:
    if isinstance(value, dict):
        value = " — ".join(one_line(v) for v in value.values() if one_line(v))
    return one_line(value).lstrip("-*•· ").strip()


def check_plan(plan: dict[str, Any], index: FragmentIndex, report: Report) -> dict[str, Any]:
    topic = heading_text(plan.get("topic"))
    audience = heading_text(plan.get("audience"))
    if not topic:
        report.issue("topic_missing", "주제(topic)가 비어 있습니다", "브리프의 주제를 그대로 적으세요")
    if not audience:
        report.issue("audience_missing", "대상(audience)이 비어 있습니다", "브리프의 대상을 적으세요(예: 교회 교사)")
    minutes = as_minutes(plan.get("minutes"))
    if minutes is None or minutes <= 0:
        report.issue("minutes_invalid", "길이(minutes)가 분 단위 숫자가 아닙니다", "예: \"minutes\": 40")
        minutes = None
    edges: dict[str, float] = {}
    for key, label in (("intro_minutes", "도입"), ("outro_minutes", "마무리")):
        raw_value = plan.get(key)
        value = 0.0 if raw_value is None else as_minutes(raw_value)  # 없거나 null 이면 그 부분 없음(0분)
        if value is None or value < 0:
            report.issue(f"{key}_invalid", f"{label} 시간({key})이 분 단위 숫자가 아닙니다", f"예: \"{key}\": 2")
            value = 0.0
        edges[key] = value

    units_raw = plan.get("units")
    if not isinstance(units_raw, list) or not units_raw:
        report.issue("units_missing", "단원(units)이 없습니다", "단원을 1개 이상 적으세요(한 단원 10~15분)")
        units_raw = []
    units: list[dict[str, Any]] = []
    used: dict[str, list[int]] = {}
    used_title: dict[str, str] = {}
    for number, unit in enumerate(units_raw, 1):
        if not isinstance(unit, dict):
            report.issue("unit_shape", f"단원 {number}이 {{heading, minutes, fragments}} 꼴이 아닙니다",
                         "단원마다 heading·minutes·fragments 를 적으세요")
            continue
        heading = heading_text(unit.get("heading"))
        # 번호·시간은 스크립트가 붙인다 — 「1. 제목 (~10분)」처럼 적어 와도 두 번 찍히지 않게 뗀다.
        heading = re.sub(r"^\d+\s*[.)]\s*", "", heading)
        heading = re.sub(r"\s*\(\s*~?\s*\d+(?:\.\d+)?\s*분\s*\)$", "", heading).strip()
        if not heading:
            report.issue("unit_heading_missing", f"단원 {number}의 제목(heading)이 비어 있습니다",
                         "그 단원이 말하려는 것을 한 줄로 적으세요")
        unit_minutes = as_minutes(unit.get("minutes"))
        if unit_minutes is None or unit_minutes <= 0:
            report.issue("unit_minutes_invalid", f"단원 {number}({heading})의 시간(minutes)이 분 단위 숫자가 아닙니다",
                         "예: \"minutes\": 10")
            unit_minutes = 0.0
        elif unit_minutes > 20:
            report.warn(f"단원 {number}({heading})이 {fmt_min(unit_minutes)}분입니다 — 한 단원은 10~15분이 듣기 쉽습니다(나누기를 권합니다)")
        frags_raw = unit.get("fragments")
        if frags_raw is None:
            frags_raw = []
        if not isinstance(frags_raw, list):
            report.issue("fragments_shape", f"단원 {number}의 fragments 가 목록이 아닙니다",
                         "fragments 는 [{\"title\": \"조각 제목\"}] 꼴로 적으세요")
            frags_raw = []
        if not frags_raw:
            report.warn(f"단원 {number}({heading})에 조각이 없습니다 — 새로 준비할 곳이면 gaps 에도 적으세요")
        fragments: list[dict[str, Any]] = []
        for item in frags_raw:
            if isinstance(item, str):
                item = {"title": item}
            if not isinstance(item, dict):
                report.issue("fragment_shape", f"단원 {number}의 조각 하나가 {{title, note}} 꼴이 아닙니다",
                             "조각은 {\"title\": \"조각 제목\", \"note\": \"(선택)\"} 꼴로 적으세요")
                continue
            raw_title = one_line(item.get("title"))
            if not raw_title:
                report.issue("fragment_title_missing", f"단원 {number}에 제목이 빈 조각이 있습니다",
                             "search 결과의 title 을 글자 그대로 적으세요")
                continue
            hits, how = index.find(raw_title)
            if not hits:
                report.issue("missing_fragment", f"없는 조각 제목: '{raw_title}' (단원 {number})",
                             "search 결과의 title 을 글자 그대로 쓰세요 — 없는 조각을 지어내지 말고, 모자라면 gaps 로",
                             suggest=index.suggest(raw_title))
                continue
            scope, path = hits[0]
            stem = nfc(path.stem)
            if len(hits) > 1:
                report.warn(f"같은 이름의 조각이 여러 폴더에 있습니다: '{stem}' — 링크는 옵시디언이 고르는 한 곳으로 이어집니다")
            if how == "bare":
                report.warn(f"조각 제목 앞 표지를 맞췄습니다: '{raw_title}' → '{stem}'")
            key = title_key(stem)
            used.setdefault(key, []).append(number)
            used_title.setdefault(key, stem)
            fragments.append({"title": stem, "scope": scope, "path": path, "note": one_line(item.get("note"))})
        units.append({"heading": heading, "minutes": unit_minutes, "fragments": fragments})

    for key, numbers in used.items():
        if len(numbers) > 1:
            where = "·".join(str(n) for n in numbers)
            report.issue("duplicate_fragment", f"한 조각을 두 번 썼습니다: '{used_title[key]}' (단원 {where})",
                         "한 조각은 한 번만 — 한 곳에서 빼세요")

    body = sum(u["minutes"] for u in units)
    total = edges["intro_minutes"] + body + edges["outro_minutes"]
    if minutes is not None and abs(total - minutes) > 0.01:
        report.issue("minutes_mismatch",
                     f"시간 합계가 {fmt_min(total)}분(도입 {fmt_min(edges['intro_minutes'])} + 단원 {fmt_min(body)} + "
                     f"마무리 {fmt_min(edges['outro_minutes'])})인데 길이는 {fmt_min(minutes)}분입니다",
                     f"단원 시간을 고쳐 합계를 {fmt_min(minutes)}분으로 맞추세요")

    gaps_raw = plan.get("gaps")
    if gaps_raw is None:
        gaps_raw = []
    if isinstance(gaps_raw, (str, dict)):
        gaps_raw = [gaps_raw]
    if not isinstance(gaps_raw, list):
        report.issue("gaps_shape", "gaps 가 문장 목록이 아닙니다", "gaps 는 [\"새로 준비할 곳 — 까닭\"] 꼴로 적으세요")
        gaps_raw = []
    gaps = [g for g in (gap_text(x) for x in gaps_raw) if g]

    return {
        "topic": topic,
        "audience": audience,
        "minutes": minutes,
        "emphasis": one_line(plan.get("emphasis")),
        "intro": edges["intro_minutes"],
        "outro": edges["outro_minutes"],
        "body": body,
        "total": total,
        "units": units,
        "gaps": gaps,
    }


def pick_value(values: list[Any], word: str) -> str:
    """허용 목록에서 낱말이 든 값 — 표지를 뗀 값이 그 낱말과 같은 것이 먼저."""
    for value in values:
        if value_key(value) == word:
            return str(value)
    for value in values:
        if word in value_key(value):
            return str(value)
    return ""


def resolve_word(plan: dict[str, Any], config: dict[str, Any], report: Report) -> dict[str, list[str]]:
    """초안의 W·O·R·D·tags — 모든 값은 허용 목록 안에서만(표지까지 분류표 글자 그대로 되돌린다)."""
    cls = config.get("classification") or {}
    raw = plan.get("word")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        report.issue("word_shape", "word 가 {world, doctrine, tags} 꼴이 아닙니다", "word 를 객체로 적으세요")
        raw = {}
    word: dict[str, list[str]] = {"world": [], "outcome": [], "route": [], "doctrine": [], "tags": []}
    tag_notes: list[str] = []
    tags_raw = raw.get("tags")
    if isinstance(tags_raw, str):
        tags_raw = re.split(r"[,\s]+", tags_raw)  # "기록, 습관" 처럼 한 줄로 준 태그
    word["tags"] = validate_tags(as_list(tags_raw), tag_notes, "tags")
    for note in tag_notes:
        report.warn(note)
    use_word = bool(cls.get("use_word"))
    count = len(word["tags"])
    if not 3 <= count <= 8:
        message = f"태그가 {count}개입니다 — 띄어쓰기 없는 한 단어 3~8개"
        if use_word:
            report.issue("tags_count", message, "word.tags 를 3~8개로 맞추세요")
        elif count:
            report.warn(message)
    if not use_word:
        return word

    if not (cls.get("world_values") or cls.get("outcome_values") or cls.get("route_values")):
        report.warn("분류표 허용 목록이 비어 있어 분류값을 확인하지 못했습니다 — 첫 설정의 분류표를 확인해 주세요")
    allow_unknown = bool(cls.get("allow_unknown_doctrine"))
    for axis, key, low, high in (("world", "world_values", 1, 2), ("doctrine", "doctrine_values", 0, 6)):
        values: list[str] = []
        rejected = False
        for value in as_list(raw.get(axis)):
            text = one_line(value)
            if not text:
                continue
            kept = validate_allowed([text], list(cls.get(key) or []), [], axis, allow_unknown and axis == "doctrine")
            if not kept:
                rejected = True
                report.issue("word_not_allowed", f"{axis} 값 '{text}' 이 분류표 허용 목록에 없습니다",
                             "config_loader.py --word-list 의 글자 그대로 고르세요(목록에 없는 값은 만들지 않습니다)")
                continue
            values.extend(v for v in kept if v not in values)
        if not rejected and not low <= len(values) <= high:
            report.issue(f"{axis}_count", f"{axis} 가 {len(values)}개입니다 — {low}~{high}개",
                         f"word.{axis} 를 {low}~{high}개로 맞추세요")
        word[axis] = values

    outcome_values = list(cls.get("outcome_values") or [])
    fixed = one_line(lectures_of(config).get("outcome"))
    if fixed:
        kept = validate_allowed([fixed], outcome_values, [], "outcome")
        if kept:
            word["outcome"] = kept[:1]
        else:
            report.issue("outcome_not_allowed", f"설정의 강의 Outcome(lectures.outcome) '{fixed}' 이 분류표에 없습니다",
                         "강의 정리 첫 설정에서 강의 Outcome 을 분류표 값으로 다시 고르세요")
    else:
        picked = pick_value(outcome_values, "강의")
        fallback = [one_line(v) for v in as_list(raw.get("outcome")) if one_line(v)]
        if picked:
            word["outcome"] = [picked]
        elif fallback:
            kept = validate_allowed(fallback[:1], outcome_values, [], "outcome")
            if kept:
                word["outcome"] = kept[:1]
            else:
                report.issue("word_not_allowed", f"outcome 값 '{fallback[0]}' 이 분류표 허용 목록에 없습니다",
                             "config_loader.py --word-list 의 Outcome 가운데 가장 가까운 값 1개를 글자 그대로 고르세요")
        else:
            report.warn("분류표 Outcome 에 「강의」가 든 값이 없어 outcome 을 비웠습니다 — "
                        "가장 가까운 값 1개를 계획의 word.outcome 에 적으면 그 값을 씁니다")
    picked = pick_value(list(cls.get("route_values") or []), "작업")
    if picked:
        word["route"] = [picked]
    else:
        report.warn("분류표 Route 에 「작업」이 든 값이 없어 route 를 비웠습니다")
    return word


# ── 링크 확인 ─────────────────────────────────────────────────────────

class LinkResolver:
    """[[이름]]이 볼트의 실제 파일로 이어지는가 — 조각·노트 폴더 이름을 먼저, 못 찾으면 볼트 전체 이름을 한 번."""

    def __init__(self, vault: Path, index: FragmentIndex, seeds: list[Path]) -> None:
        self.vault = vault
        self.notes: set[str] = set(index.exact)
        self.files: set[str] = set()
        self.full = False
        for folder in seeds:
            for path in iter_notes(folder):
                self.notes.add(title_key(path.stem))

    @staticmethod
    def file_key(target: str) -> str:
        return nfc(target).replace(VS16, "").strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()

    def resolves(self, target: str) -> bool:
        key, name = title_key(target), self.file_key(target)
        if key in self.notes or name in self.files:
            return True
        if not self.full:
            self.full = True
            self._scan_all()
            return key in self.notes or name in self.files
        return False

    def _scan_all(self) -> None:
        count = 0
        for root, dirs, files in os.walk(self.vault):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if name.startswith("."):
                    continue
                count += 1
                if name.lower().endswith(".md"):
                    self.notes.add(title_key(name[:-3]))
                else:
                    self.files.add(self.file_key(name))
            if count > VAULT_SCAN_CAP:
                break


def body_links(text: str) -> list[str]:
    _, body = parse_note(text)
    out: list[str] = []
    for inner in WIKILINK_RE.findall(body):
        target = link_target(inner)
        if target and target not in out:
            out.append(target)
    return out


def check_links(text: str, resolver: LinkResolver) -> dict[str, Any]:
    links = body_links(text)
    broken = [t for t in links if not resolver.resolves(t)]
    return {"links": len(links), "resolved": len(links) - len(broken), "broken": broken}


def collect_sources(units: list[dict[str, Any]]) -> list[str]:
    """쓴 조각들의 원본 링크(원본 강의·자료·설교) — 조각 순서대로, 중복 없이."""
    out: list[str] = []
    seen: set[str] = set()
    for unit in units:
        for frag in unit["fragments"]:
            try:
                record = fragment_record(frag["scope"], frag["path"])
            except OSError:
                continue
            for source in record["sources"]:
                key = title_key(source)
                if key not in seen:
                    seen.add(key)
                    out.append(source)
    return out


# ── 노트 만들기 ───────────────────────────────────────────────────────

def frontmatter_fields(word: dict[str, list[str]], config: dict[str, Any], now: datetime) -> dict[str, object]:
    """build_notes.render_main_note 와 같은 꼴(created → modified → W·O·R·D → tags)."""
    cls = config.get("classification") or {}
    stamp = now.isoformat(timespec="minutes")
    fields: dict[str, object] = {"created": stamp, "modified": stamp}
    if cls.get("use_word"):
        wrap = bool(cls.get("wrap_values_in_wikilink"))
        fields["world"] = decorate_values(word["world"], wrap)
        fields["outcome"] = decorate_values(word["outcome"], wrap)
        route_values = decorate_values(word["route"], wrap)
        fields["route"] = (route_values[0] if route_values else "") if cls.get("route_scalar") else route_values
        fields["doctrine"] = decorate_values(word["doctrine"], wrap)
    if word.get("tags"):
        fields["tags"] = word["tags"]
    return fields


def draft_filename(topic: str, audience: str, minutes: float, now: datetime) -> str:
    """{yymmdd}_{topic}_{audience} {minutes}분.md — 옵시디언 금지 문자는 띄어쓰기로 바꾼다."""
    t = sanitize_title(topic, "")[:NAME_TOPIC_MAX].strip()
    a = sanitize_title(audience, "")[:NAME_AUDIENCE_MAX].strip()
    base = f"{now.strftime('%y%m%d')}_{t}_{a} {fmt_min(minutes)}분"
    base = "".join(ch for ch in base if ord(ch) >= 32)
    return sanitize_title(collapse_separators(base)) + ".md"


def render_note(pv: dict[str, Any], word: dict[str, list[str]], sources: list[tuple[str, bool]],
                config: dict[str, Any], now: datetime) -> str:
    lines: list[str] = [format_frontmatter(frontmatter_fields(word, config, now)),
                        f"# {pv['topic']} ({pv['audience']}, {fmt_min(pv['minutes'])}분)", "",
                        f"> 강의 조각으로 짠 초안 — {now.date().isoformat()}"]
    if pv["emphasis"]:
        lines.append(f"> 강조점: {pv['emphasis']}")
    lines.append("")
    if pv["intro"] > 0:
        lines.extend([f"## 도입 (~{fmt_min(pv['intro'])}분)", ""])
    for number, unit in enumerate(pv["units"], 1):
        lines.append(f"## {number}. {unit['heading']} (~{fmt_min(unit['minutes'])}분)")
        if unit["fragments"]:
            for frag in unit["fragments"]:
                lines.append(f"- [[{frag['title']}]]" + (f" — {frag['note']}" if frag["note"] else ""))
        else:
            lines.append("- (조각 없음 — 아래 빈틈 참고)")
        lines.append("")
    if pv["outro"] > 0:
        lines.extend([f"## 마무리 (~{fmt_min(pv['outro'])}분)", ""])
    lines.extend(["---", "", GAP_HEADING])
    lines.extend([f"- {gap}" for gap in pv["gaps"]] or ["- 없음"])
    lines.extend(["", SOURCE_HEADING])
    lines.extend([(f"- [[{name}]]" if ok else f"- {name} (볼트에서 찾지 못함)") for name, ok in sources] or ["- 없음"])
    return "\n".join(lines) + "\n"


def find_conflict(folder: Path, filename: str) -> Path | None:
    """같은 이름의 노트 — 맥의 NFD 이름·대소문자 차이까지 같은 이름으로 본다."""
    target = folder / filename
    if target.exists():
        return target
    if folder.is_dir():
        key = title_key(filename)
        for path in folder.iterdir():
            if path.is_file() and path.suffix.lower() == ".md" and title_key(path.stem) == key:
                return path
    return None


def verify_written(path: Path, expected: str, vault: Path, config: dict[str, Any],
                   resolver: LinkResolver) -> dict[str, Any]:
    """쓴 뒤 검증 — 파일·이름·볼트 안·내용·분류값·태그·[[링크]]."""
    issues: list[str] = []
    if not path.is_file():
        return {"status": "blocked", "links": 0, "resolved": 0, "broken": [], "issues": [f"쓴 파일이 없습니다: {path}"]}
    text = path.read_text(encoding="utf-8")
    if text != expected:
        issues.append("쓴 내용이 미리보기와 다릅니다")
    bad = sorted({ch for ch in path.name if ch in FORBIDDEN_FILENAME_CHARS})
    if bad:
        issues.append(f"파일 이름에 옵시디언 금지 문자 {''.join(bad)}")
    try:
        inside = path.resolve().is_relative_to(vault.resolve())
    except (OSError, ValueError):
        inside = False
    if not inside:
        issues.append(f"볼트 밖에 썼습니다: {path}")
    fields, _ = parse_note(text)
    cls = config.get("classification") or {}
    if cls.get("use_word"):
        for axis, key in (("world", "world_values"), ("outcome", "outcome_values"),
                          ("route", "route_values"), ("doctrine", "doctrine_values")):
            allowed = {compare_key(v) for v in (cls.get(key) or [])}
            if not allowed or (axis == "doctrine" and cls.get("allow_unknown_doctrine")):
                continue
            for value in fields.get(axis, []):
                if value and compare_key(value) not in allowed:
                    issues.append(f"{axis} 허용 목록 밖 값 '{value}'")
    for tag in fields.get("tags", []):
        if re.search(r"\s", tag):
            issues.append(f"태그에 띄어쓰기 '{tag}'")
    links = check_links(text, resolver)
    if links["broken"]:
        issues.append(f"이어지지 않는 링크 {len(links['broken'])}개")
    return {"status": "ok" if not issues else "blocked", **links, "issues": issues}


def load_plan(path: str) -> dict[str, Any]:
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("계획 JSON 은 객체({ … })여야 합니다")
    return data


def cmd_compose(args: argparse.Namespace, config: dict[str, Any], do_write: bool) -> tuple[dict[str, Any], int]:
    if do_write and args.approve != "WRITE":
        return {"status": "blocked", "reason": "쓰기에는 승인(--write --approve WRITE)이 필요합니다 — 미리보기를 보여 드리고 "
                                               "「이대로 저장」을 고르셨을 때만 붙입니다"}, 2
    vault = vault_of(config)
    folders = fragment_folders(config)
    require_lecture_folder(folders)
    draft_rel, draft_key = draft_folder(config)
    draft_dir = folder_path(vault, draft_rel, draft_key)
    try:
        plan = load_plan(args.plan)
    except (OSError, ValueError) as exc:
        return {"status": "error", "error": f"계획 JSON 을 읽지 못했습니다: {exc}"}, 1

    files, _ = scan_fragment_files(vault, config, SCOPES)
    index = FragmentIndex(files)
    report = Report()
    pv = check_plan(plan, index, report)
    word = resolve_word(plan, config, report)
    now = datetime.now()
    filename = draft_filename(pv["topic"], pv["audience"], pv["minutes"], now) \
        if pv["topic"] and pv["audience"] and pv["minutes"] else ""
    target = draft_dir / filename if filename else None
    conflict = find_conflict(draft_dir, filename) if filename else None

    scopes: dict[str, int] = {}
    for unit in pv["units"]:
        for frag in unit["fragments"]:
            scopes[frag["scope"]] = scopes.get(frag["scope"], 0) + 1
    out: dict[str, Any] = {
        "status": "",
        "file": filename,
        "folder": draft_rel,
        "path": str(target) if target else "",
        "folder_exists": draft_dir.is_dir(),
        "conflict": bool(conflict),
    }
    if conflict:
        out["existing"] = str(conflict)
    out["summary"] = {
        "units": len(pv["units"]),
        "fragments": sum(scopes.values()),
        "gaps": len(pv["gaps"]),
        "scopes": scopes,
        "minutes": {"intro": num(pv["intro"]), "body": num(pv["body"]), "outro": num(pv["outro"]),
                    "total": num(pv["total"]), "target": num(pv["minutes"]) if pv["minutes"] else None},
    }
    out["word"] = word

    note = ""
    resolver: LinkResolver | None = None
    if not report.issues:
        resolver = LinkResolver(vault, index, seed_folders(vault, config))
        sources = [(name, resolver.resolves(name)) for name in collect_sources(pv["units"])]
        missing = [name for name, ok in sources if not ok]
        if missing:
            report.warn("원본 노트를 볼트에서 찾지 못해 출처에 글자로만 적었습니다: " + ", ".join(missing[:5]))
        out["summary"]["sources"] = len(sources)
        note = render_note(pv, word, sources, config, now)
        links = check_links(note, resolver)
        for broken in links["broken"]:
            report.issue("broken_link", f"이어지지 않는 링크: [[{broken}]]",
                         "note·gaps·emphasis 의 [[링크]]를 빼거나 볼트에 있는 노트 이름으로 고치세요")
        out["links"] = links

    if report.issues:
        out.update(status="blocked", issues=report.issues, warnings=report.warnings)
        return out, 1
    if conflict:
        out.update(status="conflict", warnings=report.warnings,
                   reason="같은 이름의 노트가 이미 있어 쓰지 않습니다(기존 노트는 덮어쓰지 않습니다) — "
                          "기존 노트를 옮기시거나, 계획의 topic·audience 글자를 바꿔 새 이름으로 저장하세요")
        return out, 1
    if not do_write:
        out.update(status="preview", warnings=report.warnings, note=note)
        return out, 0

    assert target is not None and resolver is not None  # 막힌 것이 없을 때만 여기까지 온다
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        out.update(status="error", error=f"초안 폴더를 만들지 못했습니다: {exc}", warnings=report.warnings)
        return out, 1
    try:
        with open(target, "x", encoding="utf-8") as fh:  # 있으면 실패 — 덮어쓰지 않는다
            fh.write(note)
    except FileExistsError:
        out.update(status="conflict", conflict=True, existing=str(target), warnings=report.warnings,
                   reason="같은 이름의 노트가 이미 있어 쓰지 않습니다(기존 노트는 덮어쓰지 않습니다)")
        return out, 1
    except OSError as exc:
        out.update(status="error", error=f"초안 노트를 쓰지 못했습니다: {exc}", warnings=report.warnings)
        return out, 1
    out.pop("links", None)
    verify = verify_written(target, note, vault, config, resolver)
    out.update(status="written", verify=verify, warnings=report.warnings)
    return out, 0 if verify["status"] == "ok" else 1


# ── 출력 ─────────────────────────────────────────────────────────────

def emit(data: dict[str, Any]) -> None:
    """JSON — 맨 위 칸은 한 줄씩, 객체 목록(results·issues …)은 한 항목에 한 줄(토큰 절약)."""
    lines = ["{"]
    items = list(data.items())
    for i, (key, value) in enumerate(items):
        tail = "," if i < len(items) - 1 else ""
        name = json.dumps(key, ensure_ascii=False)
        if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
            lines.append(f" {name}: [")
            for j, entry in enumerate(value):
                lines.append("  " + json.dumps(entry, ensure_ascii=False) + ("," if j < len(value) - 1 else ""))
            lines.append(" ]" + tail)
        else:
            lines.append(f" {name}: {json.dumps(value, ensure_ascii=False)}{tail}")
    lines.append("}")
    print("\n".join(lines))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="새 강의안 짜기 — 강의 조각 찾기 · 초안 미리보기 · 승인 뒤 쓰기")
    sub = parser.add_subparsers(dest="cmd")
    sub.required = True
    search = sub.add_parser("search", help="조각 후보 찾기(본문은 내보내지 않음)")
    search.add_argument("--config", help="설정 JSON 경로(없으면 기본 위치)")
    search.add_argument("--query", required=True, help="찾을 낱말들 — 띄어쓰기로 나눔")
    search.add_argument("--scope", choices=["lecture", "all"], default="lecture",
                        help="lecture = 강의 조각만 · all = 설교·자료 조각도")
    search.add_argument("--limit", type=int, default=40, help=f"내보낼 후보 수(최대 {LIMIT_MAX})")
    for name, help_text in (("preview", "계획 검사 + 노트 미리보기(쓰지 않음)"),
                            ("write", "계획 검사 뒤 승인이 있을 때만 초안 노트 1장 쓰기 + 검증")):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--config", help="설정 JSON 경로(없으면 기본 위치)")
        cmd.add_argument("--plan", required=True, help="계획 JSON 경로")
        cmd.add_argument("--write", action="store_true", help="쓰기 — --approve WRITE 와 함께")
        cmd.add_argument("--approve", default="", help="WRITE 여야 쓴다")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv[1:])
    try:
        config = load_config(args.config) if args.config else load_config()
    except FileNotFoundError as exc:
        emit({"status": "needs_setup", "error": f"설정 파일이 없습니다 — 첫 설정을 먼저 해 주세요: {exc.filename or exc}"})
        return 2
    except (OSError, ValueError) as exc:
        emit({"status": "error", "error": f"설정을 읽지 못했습니다: {exc}"})
        return 1
    try:
        if args.cmd == "search":
            out, code = cmd_search(args, config)
        else:
            out, code = cmd_compose(args, config, do_write=args.cmd == "write" or args.write)
    except SetupError as exc:
        out, code = {"status": "needs_setup", "error": str(exc)}, 2
    emit(out)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
