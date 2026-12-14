#!/usr/bin/env python3
"""Verify pastor-sermon-import output manifest.

Checks:
- written/merged files exist, no duplicates in manifest
- all written paths stay inside the configured vault
- file names avoid Obsidian-forbidden characters
- main note fragment wikilinks resolve to written/existing fragment notes
- WORD(world/outcome/route/doctrine) values stay within config allowlists
- route is a scalar when classification.route_scalar is on
- a sermon note carries exactly one world when classification.single_world is on
- classification values keep their emoji prefix (classification.require_value_prefix)
- the sermon-kind property is a declared value and matches the planned kind
- tags contain no whitespace
- 💡 fragments end with the branch's apply line (강의 기록이면 「본 강의 적용:」), 🛠️·other fragments carry none
- configured Bible link style is respected
- Bible links without a note are reported as warnings (bible.note_folder)

frontmatter는 YAML 파서 대신 정규식으로 읽는다 — 표준 파서는 "[[...]]" 값을 훼손할 수 있다.

병합(merged)된 조각의 frontmatter 위반은 issue 가 아니라 warning 이다. 그 값은
이번 import 가 만든 것이 아니라 목사님 볼트의 기존 상태이고, 그것을 고치는 것은
보충(backfill) 작업의 일이다.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import json
import re
import sys

from config_loader import load_config
from note_utils import FORBIDDEN_FILENAME_CHARS, compare_key, nfc, parse_bullets, strip_vs, strip_wikilink

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

WIKILINK_RE = re.compile(r"^## \[\[(?P<name>[^\]]+)\]\]", re.MULTILINE)
FRONTMATTER_RE = re.compile(r"\A---\n(?P<body>.*?)\n---(?:\n|\Z)", re.DOTALL)
MAIN_NOTE_MARKER = "# 원본 설교문"
# 설교 메인 노트는 「# 원본 설교문」, 자료 메인 노트는 「# 원문」, 강의 노트는 「# 강의안 원문」 아래에 원고를 그대로 보존한다.
MAIN_MARKER_RE = re.compile(r"^# (?:원본 설교문|원문|강의안 원문)\s*$", re.MULTILINE)
APPLY_PREFIXES = ("본 설교 적용:", "본 자료 적용:", "본 강의 적용:")
# 갈래마다 💡 조각 끝 글머리 짝. 기록(manifest)에 갈래가 적혀 있으면 강의는 「본 강의 적용:」만 받는다.
APPLY_BY_KIND = {"lecture": "본 강의 적용:"}


def split_generated(text: str) -> tuple[str, bool]:
    """(스크립트가 만든 앞부분, 메인 노트인가). 보존 영역 제목 앞까지만 검사한다."""
    m = MAIN_MARKER_RE.search(text)
    return (text[:m.start()], True) if m else (text, False)


def bad_filename(path: Path) -> list[str]:
    return [ch for ch in path.name if ch in FORBIDDEN_FILENAME_CHARS]


def parse_frontmatter(text: str) -> dict[str, dict]:
    """정규식 frontmatter 리더. 키마다 {"scalar": bool, "values": [...]} 를 준다.

    스칼라와 리스트를 구분해야 route 검사가 성립한다. 스칼라를 리스트로 감싸
    돌려주면 `route: "[[📝완료]]"` 와 `route:\\n  - "[[📝완료]]"` 가 구별되지 않는다.
    """
    m = FRONTMATTER_RE.match(text)
    fields: dict[str, dict] = {}
    if not m:
        return fields
    current: str | None = None
    for line in m.group("body").splitlines():
        if not line.strip():
            continue
        if not line.startswith((" ", "\t")):
            kv = re.match(r"^(?P<key>[^:]+):\s*(?P<value>.*)$", line)
            if not kv:
                current = None
                continue
            key = kv.group("key").strip()
            value = kv.group("value").strip()
            if value == "[]":
                fields[key] = {"scalar": False, "values": []}
                current = None
            elif value:
                fields[key] = {"scalar": True, "values": [value.strip('"')]}
                current = None
            else:
                fields[key] = {"scalar": False, "values": []}
                current = key
        elif current:
            item = re.match(r"^\s+-\s+(?P<value>.*)$", line)
            if item:
                fields[current]["values"].append(item.group("value").strip().strip('"'))
    return fields


def parse_frontmatter_lists(text: str) -> dict[str, list[str]]:
    """하위 호환 wrapper — 값만 필요할 때."""
    return {key: entry["values"] for key, entry in parse_frontmatter(text).items()}


def allowlists_for(config: dict) -> dict[str, list[str]]:
    cls = config["classification"]
    lists = {
        "world": list(cls.get("world_values", [])),
        "outcome": list(cls.get("outcome_values", [])),
        "route": list(cls.get("route_values", [])),
        "doctrine": list(cls.get("doctrine_values", [])),
    }
    # 조각 world 는 config 에서 직접 지정하므로 world_values 에 없어도 허용값이다.
    for fixed in (cls.get("fragment_world"), (config.get("materials") or {}).get("fragment_world"),
                  (config.get("lectures") or {}).get("fragment_world")):
        fixed = str(fixed or "").strip()
        if fixed and lists["world"]:
            lists["world"].append(fixed)
    return lists


def check_fragment_form(path: Path, fields: dict[str, dict], text: str, config: dict, sink: list[str],
                        kind: str = "") -> None:
    """조각 노트가 메인 노트와 같은 틀인가 — 조각마다 W·O·R·tags, 💡 제목 ⇔ 「본 … 적용:」 짝.

    kind 는 기록(manifest)의 정리 갈래 — 강의(lecture)면 💡 짝은 「본 강의 적용:」만 받는다.
    🛠️ 실습·도구 조각(강의)은 💡 가 아니므로 「본 … 적용:」 줄이 없어야 한다.
    """
    cls = config["classification"]
    _, bullets, _ = parse_bullets(text)
    last = bullets[-1].strip() if bullets else ""
    # 조각 파일명 형식에 접두어가 붙은 옛 설정도 있다(`{sermon_id}_{index}_{title}`) — 이름 어디든 💡 를 본다.
    is_illustration = "💡" in path.stem
    expected = APPLY_BY_KIND.get(kind)
    if is_illustration and expected and not last.startswith(expected):
        sink.append(f"💡 조각의 마지막 글머리가 「{expected}」이 아닙니다: {path}")
    elif is_illustration and not last.startswith(APPLY_PREFIXES):
        sink.append(f"💡 조각의 마지막 글머리가 「본 설교 적용:」(자료는 「본 자료 적용:」 · 강의는 「본 강의 적용:」)이 아닙니다: {path}")
    if not is_illustration and any(b.strip().startswith(APPLY_PREFIXES) for b in bullets):
        sink.append(f"💡가 아닌 조각에 「본 … 적용:」 줄이 있습니다(적용은 → 로): {path}")
    if not cls.get("use_word") or cls.get("fragment_word", "full") != "full":
        return
    needed = ["world", "outcome", "tags"] + (["route"] if cls.get("route_values") else [])
    for key in needed:
        if not fields.get(key, {}).get("values"):
            sink.append(f"조각에 {key} 값이 없습니다(조각도 W·O·R·D·tags 를 모두 가져야 함): {path}")
    if len(fields.get("world", {}).get("values", [])) > 1:
        sink.append(f"조각의 world 가 {len(fields['world']['values'])}개입니다 (1개여야 함): {path}")


def check_classification(path: Path, fields: dict[str, dict], config: dict, sink: list[str]) -> None:
    cls = config["classification"]
    if not cls.get("use_word"):
        return
    allow_unknown = bool(cls.get("allow_unknown_doctrine"))
    for key, allowed in allowlists_for(config).items():
        if key not in fields or not allowed:
            continue
        if key == "doctrine" and allow_unknown:
            continue
        # build_notes 와 같은 정규화. 안 그러면 build 는 통과하고 verify 만 실패한다.
        lookup = {compare_key(item) for item in allowed}
        for value in fields[key]["values"]:
            if compare_key(value) not in lookup:
                sink.append(f"{key} 허용 목록 밖 값 '{value}': {path}")


def check_word_shape(path: Path, fields: dict[str, dict], config: dict, is_main: bool, sink: list[str]) -> None:
    cls = config["classification"]
    if not cls.get("use_word"):
        return
    if cls.get("route_scalar") and "route" in fields and not fields["route"]["scalar"]:
        sink.append(f"route 가 리스트입니다 (스칼라여야 함): {path}")
    if cls.get("single_world") and is_main and "world" in fields:
        count = len(fields["world"]["values"])
        if count != 1:
            sink.append(f"설교 노트의 world 가 {count}개입니다 (1개여야 함): {path}")
    for key, prefixes in (cls.get("require_value_prefix") or {}).items():
        if key not in fields or not prefixes:
            continue
        for value in fields[key]["values"]:
            bare = strip_vs(strip_wikilink(value))
            if not any(bare.startswith(strip_vs(str(p))) for p in prefixes):
                sink.append(f"{key} 값에 접두어({', '.join(prefixes)})가 없습니다 '{value}': {path}")


def check_tags(path: Path, fields: dict[str, dict], sink: list[str]) -> None:
    for tag in fields.get("tags", {}).get("values", []):
        if re.search(r"\s", tag):
            sink.append(f"태그에 띄어쓰기 '{tag}': {path}")


def check_sermon_kind(path: Path, fields: dict[str, dict], config: dict, is_main: bool,
                      expected: str, sink: list[str]) -> None:
    """설교 구분 속성이 선언된 값인지, 계획한 값과 같은지.

    선언 밖 값이 한 번 들어가면 목사님 볼트에 새 분류가 조용히 생긴다 — 분류값을
    허용 목록으로 묶는 것과 같은 이유로 막는다.
    """
    kinds = config.get("sermon_kinds") or {}
    key = str(kinds.get("frontmatter_key") or "").strip()
    if not key or not is_main:
        return
    declared = {compare_key(str(v)) for v in (kinds.get("values") or []) if str(v).strip()}
    for value in fields.get(key, {}).get("values", []):
        if declared and compare_key(value) not in declared:
            sink.append(f"{key} 값 '{value}' 이 sermon_kinds.values 에 없습니다: {path}")
        if expected and compare_key(value) != compare_key(expected):
            sink.append(f"{key} 값이 계획({expected})과 다릅니다 '{value}': {path}")


WORD_AXES = ("world", "outcome", "route", "doctrine")


def word_links_report(entries: list[dict], config: dict) -> tuple[dict, list[str]]:
    """새로 쓴 노트의 분류 링크가 대시보드·값 노트와 이어지는가(막지는 않는다 — 알려 드린다).

    분류값은 허용 목록(= 대시보드 값 전체, 글자 그대로)에서만 고르므로 대시보드와 같은 링크가 된다.
    값 노트(📩 203 대예배 설교.md 처럼 값 이름의 노트)가 볼트에 있으면 그 노트로 바로 이어진다.
    """
    cls = config["classification"]
    if not cls.get("use_word"):
        return {}, []
    values: set[str] = set()
    for entry in entries:
        if entry["action"] != "create" or not entry["path"].exists():
            continue
        fields = parse_frontmatter(entry["path"].read_text(encoding="utf-8", errors="ignore"))
        for axis in WORD_AXES:
            for value in fields.get(axis, {}).get("values", []):
                target = nfc(strip_wikilink(value))
                if target:
                    values.add(target)
    if not values:
        return {}, []
    vault = Path(config["vault"]["path"]).expanduser()
    warnings: list[str] = []
    dashboard: set[str] | None = None
    source_note = str(cls.get("source_note") or "").strip()
    if source_note:
        note = vault / source_note
        if note.exists():
            text = nfc(note.read_text(encoding="utf-8", errors="ignore"))
            dashboard = {nfc(m.group(1)).strip() for m in re.finditer(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]", text)}
        else:
            warnings.append(f"분류표 노트를 찾지 못했습니다(옮기거나 이름을 바꾸셨나요?): {source_note}")
    stems: set[str] = set()
    for i, path in enumerate(vault.rglob("*.md")):
        if i > 50_000:
            break
        stems.add(nfc(path.stem))
    resolved = sorted(v for v in values if v in stems)
    report: dict = {"values": len(values), "value_notes": len(resolved)}
    parts = [f"분류 링크 {len(values)}개"]
    if dashboard is not None:
        outside = sorted(v for v in values if v not in dashboard)
        report["in_dashboard"] = len(values) - len(outside)
        parts.append("모두 대시보드 값과 같음" if not outside else f"대시보드에 없는 값 {len(outside)}개")
        if outside:
            warnings.append("대시보드에 없는 분류 링크(대시보드와 이어지지 않음): " + ", ".join(outside[:8]))
    parts.append(f"값 노트로 이어지는 링크 {len(resolved)}개")
    report["summary"] = " · ".join(parts)
    return report, warnings


def manifest_entries(manifest: dict) -> list[dict]:
    """검사 대상 파일 목록. files[] 가 있으면 그것으로 종류를 판정한다."""
    rows = manifest.get("files") or []
    if rows:
        return [{"path": Path(r["path"]), "kind": r.get("kind"), "action": r.get("action", "create"),
                 "sermon_kind": r.get("sermon_kind", "")}
                for r in rows if r.get("action") in {"create", "merge"}]
    entries = [{"path": Path(p), "kind": None, "action": "create", "sermon_kind": ""}
               for p in manifest.get("written", [])]
    entries += [{"path": Path(p), "kind": None, "action": "merge", "sermon_kind": ""}
                for p in manifest.get("merged", [])]
    return entries


def verify_manifest(manifest_path: Path, config_path: str | None = None) -> dict[str, object]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    config = load_config(config_path) if config_path else None
    vault = Path(config["vault"]["path"]).expanduser().resolve() if config else None
    fragment_folders: list[Path] = []
    # 정리 갈래 — 쓰기 기록(manifest)에 적혀 있다(옛 기록에는 없다 → 갈래별 짝 검사를 하지 않는다).
    kind = str(manifest.get("kind") or "")
    if config:
        base = Path(config["vault"]["path"]).expanduser()
        for folder in (config["output"].get("fragment_folder"), (config.get("materials") or {}).get("fragment_folder"),
                       (config.get("lectures") or {}).get("fragment_folder")):
            if str(folder or "").strip():
                fragment_folders.append(base / str(folder))

    issues: list[str] = []
    warnings: list[str] = []

    seen: set[str] = set()
    for raw_path in list(manifest.get("written", [])) + list(manifest.get("merged", [])):
        if raw_path in seen:
            issues.append(f"duplicate path in manifest: {raw_path}")
        seen.add(raw_path)

    entries = manifest_entries(manifest)
    for entry in entries:
        path = entry["path"]
        if vault and not path.resolve().is_relative_to(vault):
            issues.append(f"vault 밖 경로가 생성됨: {path}")
        if not path.exists():
            issues.append(f"missing file: {path}")
            continue
        bad = bad_filename(path)
        if bad:
            issues.append(f"forbidden filename chars {bad}: {path}")

    present = [e for e in entries if e["path"].exists() and e["path"].suffix == ".md"]
    for entry in present:
        if entry["kind"] is None:
            text = entry["path"].read_text(encoding="utf-8", errors="ignore")
            entry["kind"] = "main" if split_generated(text)[1] else "fragment"

    main_files = [e["path"] for e in present if e["kind"] == "main"]
    fragment_stems = {e["path"].stem for e in present if e["kind"] == "fragment"}
    all_stems = {e["path"].stem for e in present}

    for main in main_files:
        text = main.read_text(encoding="utf-8")
        # "# 원본 설교문"(자료는 "# 원문", 강의는 "# 강의안 원문") 이후는 원고를 그대로 보존한 영역이다. 원고에
        # 원래 있던 [[링크]]는 import가 만든 것이 아니므로 검사하지 않는다 —
        # 여기서 이슈를 내면 모델이 원본 본문을 "고치려" 들게 된다 (원본 보존 위반).
        generated = split_generated(text)[0]
        for match in WIKILINK_RE.finditer(generated):
            name = match.group("name")
            if name in fragment_stems or name in all_stems:
                continue
            candidates = [folder / f"{name}.md" for folder in fragment_folders] or [main.parent.parent / f"{name}.md"]
            if not any(c.exists() for c in candidates):
                issues.append(f"fragment wikilink does not resolve: {main} -> [[{name}]]")

    if config:
        style = config["bible"]["link_style"]
        if "{normalized}" not in style:
            issues.append("invalid config link_style")

        for entry in present:
            note_text = entry["path"].read_text(encoding="utf-8", errors="ignore")
            fields = parse_frontmatter(note_text)
            # 병합된 조각의 frontmatter 는 목사님이 예전에 쓴 것이다 — 경고로만 남긴다.
            sink = warnings if entry["action"] == "merge" else issues
            prefix = "(기존 노트) " if entry["action"] == "merge" else ""
            local: list[str] = []
            check_classification(entry["path"], fields, config, local)
            check_word_shape(entry["path"], fields, config, entry["kind"] == "main", local)
            check_tags(entry["path"], fields, local)
            check_sermon_kind(entry["path"], fields, config, entry["kind"] == "main",
                              str(entry.get("sermon_kind") or ""), local)
            if entry["kind"] == "fragment" and entry["action"] == "create":
                check_fragment_form(entry["path"], fields, note_text, config, local, kind)
            sink.extend(prefix + msg for msg in local)

        note_folder = str(config["bible"].get("note_folder") or "").strip()
        if note_folder:
            folder = Path(config["vault"]["path"]).expanduser() / note_folder
            if folder.exists():
                existing = {compare_key(p.stem) for p in folder.rglob("*.md")}
                bible_key = config["bible"].get("frontmatter_key", "성경구절")
                unresolved: set[str] = set()
                for main in main_files:
                    fields = parse_frontmatter(main.read_text(encoding="utf-8", errors="ignore"))
                    for link in fields.get(bible_key, {}).get("values", []):
                        key = compare_key(link)
                        if key and key not in existing:
                            unresolved.add(key)
                if unresolved:
                    sample = ", ".join(sorted(unresolved)[:8])
                    warnings.append(
                        f"성경구절 노트가 없는 링크 {len(unresolved)}개 — "
                        f"옵시디언에서 빨간 링크로 보입니다: {sample}"
                    )
            else:
                warnings.append(f"bible.note_folder 경로가 없습니다: {folder}")

    word_links: dict = {}
    if config:
        word_links, link_warnings = word_links_report(present, config)
        warnings.extend(link_warnings)

    return {
        "status": "ok" if not issues else "blocked",
        "manifest": str(manifest_path),
        "files_checked": len(entries),
        "merged_files": len(manifest.get("merged", [])),
        "issues": issues,
        "warnings": warnings,
        **({"word_links": word_links} if word_links else {}),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest")
    parser.add_argument("--config")
    args = parser.parse_args(argv[1:])
    result = verify_manifest(Path(args.manifest).expanduser(), args.config)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
