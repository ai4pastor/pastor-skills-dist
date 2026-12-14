#!/usr/bin/env python3
"""Shared config contract for pastor-sermon-import.

Single source of truth:
- format: JSON
- default home: ~/.pastor-sermon-import/  (override: PASTOR_SERMON_IMPORT_HOME)
- default path: <home>/config.json
- optional vault-local path: <vault>/.vault-sermon-import/config.json

Paths are resolved through home()/config_path()/work_dir() rather than module
constants so that an isolated test environment can redirect them with one
environment variable. With the variable unset the behaviour is unchanged.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath
import json
import os
import re
from typing import Any


def escapes_vault(folder: str) -> bool:
    """볼트 밖을 가리킬 수 있는 폴더 값인가 — 맥·윈도우 두 규칙으로 모두 본다.

    윈도우 파이썬은 `/foo`·`\\foo` 를 '절대경로가 아니다'로 판정하지만, 볼트 경로에 붙이면 `C:\\foo` 가 되어
    볼트 밖에 쓰게 된다(2026-12-02 윈도우 실기에서 확인). 그래서 뿌리(/·\\)·드라이브(C:)·`..` 가 있으면 막는다.
    """
    text = str(folder or "")
    for flavor in (PurePosixPath, PureWindowsPath):
        p = flavor(text)
        if p.anchor or ".." in p.parts:
            return True
    return False

HOME_ENV_VAR = "PASTOR_SERMON_IMPORT_HOME"
DEFAULT_HOME = "~/.pastor-sermon-import"

REQUIRED_TOP_LEVEL = {"vault", "input", "output", "naming", "classification", "bible", "safety"}
# 이름에 날짜가 없는 원고·자료의 날짜 — "" 날짜 없이 / file 파일 날짜 / text 원고 앞부분에 적힌 날짜
DATE_FALLBACKS = {"", "file", "text"}
# 자료 노트 제목 — filename 파일 이름 / text 문서 첫 줄(제목줄)
TITLE_SOURCES = {"filename", "text"}
# 자료 정리가 기본으로 읽는 형식. 강의 정리는 여기에 키노트(key)를 더한다.
MATERIAL_FILE_TYPES = ["hwp", "hwpx", "docx", "pdf", "md", "txt", "pptx", "xlsx", "csv",
                       "odt", "epub", "html", "htm", "rtf", "doc", "pages"]
LECTURE_FILE_TYPES = MATERIAL_FILE_TYPES + ["key"]


def home() -> Path:
    """Base directory for config and work files."""
    return Path(os.environ.get(HOME_ENV_VAR) or DEFAULT_HOME).expanduser()


def work_dir() -> Path:
    """Directory for LLM hand-off files (fragments.json, word.json)."""
    return home() / "work"


def pylibs_dir() -> Path:
    """Isolated install target for the optional converters (pypdf, pyhwp, …).

    Kept under home() so the pastor's system Python stays untouched and an
    isolated test environment redirects it with the same one variable.
    """
    return home() / "tools" / "pylibs"


def default_config() -> dict[str, Any]:
    """The contract. Allow-lists stay empty here on purpose.

    A preset (data/word_preset.a4p.json) may fill classification.*_values, but
    only after the pastor picks it during onboarding. Shipping anyone's personal
    taxonomy as a default is what the empty lists guard against, and
    tests/pastor-sermon-import/ asserts they stay empty.
    """
    return {
        "version": 3,
        "vault": {"path": ""},
        # exclude_words: 이름에 이 낱말이 든 파일은 설교로 정리하지 않는다(주보·광고·회의록 …).
        # 온보딩 STEP 3 에서 원고 폴더에 실제로 있던 낱말만 채운다 — 기본값은 비워 둔다.
        "input": {"sermon_sources": [], "file_types": ["docx", "md", "txt", "pdf", "hwpx", "hwp", "pages"],
                  "exclude_words": []},
        "output": {"main_sermon_folder": "", "fragment_folder": "", "log_folder": ".vault-sermon-import/logs"},
        # 자료 정리(a4p-material-import) — 설교가 아닌 외부 자료(강의안·책·PDF·회의록 …).
        # 볼트·분류는 위 설정을 함께 쓰고, 넣을 폴더와 형식만 따로 둔다. 폴더는 온보딩에서만 채운다.
        "materials": {
            "sources": [],
            "file_types": list(MATERIAL_FILE_TYPES),
            "main_folder": "",
            "fragment_folder": "",
            "main_note_pattern": "{title}.md",
            # 자료 노트 제목 — filename: 파일 이름(앞뒤 날짜는 떼어 날짜로) / text: 문서 첫 줄(제목줄).
            "title_source": "filename",
            # 이름에 날짜가 없는 자료의 {yymmdd} — "": 비움 / file: 파일 날짜 / text: 문서 안 날짜.
            "date_fallback": "",
            # 자료 조각의 World — 비우면 조각 내용에 맞는 값을 허용 목록에서 고른다.
            "fragment_world": "",
            # 자료의 Route — 비우면 허용 목록에서 「입력」 성격 값을 권한다(새로 들여온 자료).
            "route": "",
        },
        # 강의 정리(a4p-lecture-import) — 내가 한 강의안(키노트·파워포인트·한글·워드·PDF·녹취록 …).
        # 볼트·분류는 위 설정을 함께 쓰고, 넣을 폴더·형식·이름 틀·기본 분류만 따로 둔다. 값은 온보딩에서만 채운다.
        "lectures": {
            "sources": [],
            "file_types": list(LECTURE_FILE_TYPES),
            "main_folder": "",
            "fragment_folder": "",
            "main_note_pattern": "{title}.md",
            # 강의 노트 제목·날짜 — 자료 정리와 같은 뜻(filename/text · ""/file/text).
            "title_source": "filename",
            "date_fallback": "",
            # 강의 조각의 World — 비우면 조각 내용에 맞는 값을 허용 목록에서 고른다.
            "fragment_world": "",
            # 강의 노트의 기본 Route — 편마다 분석이 고른 값(word.route)이 먼저다(이미 한 강의 = 완료 · 준비 중 = 작업).
            "route": "",
            # 강의 노트의 Outcome — 정해 두면 이 값으로 고정, 비우면 분석이 고른 값.
            "outcome": "",
            # 새 강의안 초안을 둘 폴더(새 강의안 짜기).
            "draft_folder": "",
        },
        # 설교 구분(주일대예배·수요기도회·새벽기도회 …). 값은 온보딩에서만 채운다 —
        # 목회 현장마다 예배 이름이 달라 기본값을 심으면 남의 볼트에서 곧바로 어긋난다.
        "sermon_kinds": {
            "enabled": False,
            "values": [],
            "marker_to_kind": {},
            "frontmatter_key": "설교구분",
            "folder_by_kind": {},
            "world_by_kind": {},
            # 구분마다 노트 이름에 쓸 표시 글자 — 이름 자리 {label}. 예: 주일대예배 → 대.
            # 원고 표시가 제각각(대·대예배·주일설교)이어도 노트 이름은 이 글자 하나로 맞춘다.
            # 비어 있는 구분은 구분 이름 그대로 쓴다.
            "label_by_kind": {},
            # 이름·폴더에 구분 단서가 없는 원고를 이 구분으로 본다(예: 주일 설교만 모아 둔 폴더). 비우면 구분 없음.
            "default_kind": "",
        },
        "naming": {
            "main_note_pattern": "{date}_{title}_{main_passage}.md",
            # 조각 파일명은 제목 그대로 — 설교ID가 붙으면 같은 생각이 설교마다
            # 다른 파일로 갈라져 "기존 제목 재사용"(중복 방지·병합)이 성립하지 않는다.
            "fragment_note_pattern": "{title}.md",
            "date_from_filename": True,
            "target_from_folder": True,
            "collision_policy": "ask",
            "fragment_collision_policy": "skip",
            "target_markers": [],
            "folder_to_target": {},
            "folder_number_prefix_strip": True,
            # 파일 이름에 날짜가 없는 원고 — "": 날짜 없이 / file: 파일 날짜(마지막 저장한 날) /
            # text: 원고 앞부분에 적힌 날짜. 온보딩 STEP 2 에서 고른다.
            "date_fallback": "",
        },
        "classification": {
            "use_word": False,
            "world_values": [],
            "outcome_values": [],
            "route_values": [],
            "doctrine_values": [],
            "allow_unknown_doctrine": False,
            "route_scalar": False,
            "single_world": False,
            "require_value_prefix": {},
            "wrap_values_in_wikilink": False,
            "fragment_world": "",
            "preset": "",
            # 분류의 기준 노트(볼트 안 경로) — 목사님의 WORD 속성값 대시보드. 허용 목록은 이 노트의 값
            # 전체를 글자 그대로(표지까지) 옮긴 것이다(parse_word_source.py --fill-config).
            "source_note": "",
            # D축의 뜻 — 목사님·크리스천 분류표는 Doctrine(신학·신앙), 일반·학생·연구자 분류표는
            # Discipline(주제·학습·연구). 분류표의 「D — Doctrine/Discipline」 줄에서 읽는다.
            # 속성 이름(doctrine)과 허용 목록 키(doctrine_values)는 둘 다 그대로 쓴다.
            "d_axis": "Doctrine",
            "d_label": "",
            # 조각 노트의 분류 — full: 조각마다 W·O·R·D·tags 를 모두 붙인다(메인 노트와 같은 틀).
            # light: 옛 방식(조각용 World·D·tags 만).
            "fragment_word": "full",
        },
        "bible": {
            # 성경구절 링크 — D축이 Discipline 인 분류표면 온보딩에서 끈다(일반 문서의 오인식 방지).
            "enabled": True,
            "link_style": "[[{normalized}]]",
            "range_policy": "expand_each_verse",
            "max_range_expand": 50,
            "note_folder": "",
            "book_aliases": {},
            "frontmatter_key": "성경구절",
        },
        "safety": {
            "dry_run_first": True,
            "overwrite_existing": False,
            "require_approval_before_write": True,
            "preserve_original_files": True,
        },
    }


def config_path(vault_path: str | None = None) -> Path:
    if vault_path:
        candidate = Path(vault_path).expanduser() / ".vault-sermon-import" / "config.json"
        if candidate.exists():
            return candidate
    return home() / "config.json"


def merge_defaults(user: dict[str, Any], defaults: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fill missing keys from the defaults, recursively.

    This is what lets a config written by an older version load unchanged: new
    keys arrive with their defaults instead of raising KeyError, so no migration
    step is needed when the contract grows.
    """
    out = dict(default_config() if defaults is None else defaults)
    for key, value in (user or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge_defaults(value, out[key])
        else:
            out[key] = value
    return out


# 예전 판의 기본 형식 목록 — 설정이 이 목록 그대로면 목사님이 고른 적이 없는 것이므로, 새로 읽게 된 형식을
# 읽을 때 더한다(설정 파일은 고치지 않는다). 목록을 직접 바꾼 설정은 그대로 두고, 정리할 때
# scan_inputs 의 ask_undeclared 로 한 번 여쭙는다. (1.8.7 — Apple Pages)
LEGACY_FILE_TYPES = {
    "input": [{"docx", "md", "txt", "pdf", "hwpx", "hwp"}],
    "materials": [{"hwp", "hwpx", "docx", "pdf", "md", "txt", "pptx", "xlsx", "csv",
                   "odt", "epub", "html", "htm", "rtf", "doc"}],
}


def upgrade_file_types(config: dict[str, Any]) -> dict[str, Any]:
    """예전 기본 형식 목록 그대로인 설정에 새 기본 형식을 더한다(메모리에서만)."""
    defaults = default_config()
    for section, legacy_sets in LEGACY_FILE_TYPES.items():
        block = config.get(section)
        if not isinstance(block, dict) or not isinstance(block.get("file_types"), list):
            continue
        current = [str(t).lower().lstrip(".") for t in block["file_types"]]
        if set(current) in legacy_sets:
            block["file_types"] = current + [t for t in defaults[section]["file_types"] if t not in current]
    return config


def load_config(path: str | Path | None = None, vault_path: str | None = None) -> dict[str, Any]:
    p = Path(path).expanduser() if path else config_path(vault_path)
    data = upgrade_file_types(merge_defaults(json.loads(p.read_text(encoding="utf-8"))))
    validate_config(data)
    return data


def save_config(config: dict[str, Any], path: str | Path | None = None) -> Path:
    validate_config(config)
    p = Path(path).expanduser() if path else config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def validate_sermon_kinds(kinds: Any) -> None:
    """Check the sermon-kind block.

    The block is optional so a config written before it existed still loads
    (merge_defaults fills it in on the load path). Mapping keys are required to
    be declared kinds: a typo in folder_by_kind would otherwise route sermons to
    the default folder silently, which the pastor only notices much later.
    """
    if kinds is None:
        return
    if not isinstance(kinds, dict):
        raise ValueError("sermon_kinds must be an object")
    values = kinds.get("values", [])
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
        raise ValueError("sermon_kinds.values must be a list of strings")
    if not isinstance(kinds.get("frontmatter_key", ""), str):
        raise ValueError("sermon_kinds.frontmatter_key must be a string")
    declared = {v.strip() for v in values if v.strip()}
    if kinds.get("enabled") and not declared:
        raise ValueError("sermon_kinds.enabled is true but sermon_kinds.values is empty")
    for key in ("marker_to_kind", "folder_by_kind", "world_by_kind", "label_by_kind"):
        mapping = kinds.get(key, {})
        if not isinstance(mapping, dict):
            raise ValueError(f"sermon_kinds.{key} must be an object")
        # marker_to_kind maps marker → kind; the other two map kind → value.
        referenced = list(mapping.values()) if key == "marker_to_kind" else list(mapping)
        unknown = sorted({str(v).strip() for v in referenced if str(v).strip()} - declared)
        if unknown:
            raise ValueError(f"sermon_kinds.{key} refers to undeclared kinds: {', '.join(unknown)}")
    for kind, folder in (kinds.get("folder_by_kind") or {}).items():
        if escapes_vault(str(folder)):
            raise ValueError(f"sermon_kinds.folder_by_kind['{kind}'] must be a vault-relative folder: {folder}")
    default_kind = kinds.get("default_kind", "")
    if not isinstance(default_kind, str):
        raise ValueError("sermon_kinds.default_kind must be a string")
    if default_kind.strip() and default_kind.strip() not in declared:
        raise ValueError(f"sermon_kinds.default_kind refers to an undeclared kind: {default_kind}")
    for kind, label in (kinds.get("label_by_kind") or {}).items():
        # 표시 글자는 노트 이름에 들어간다 — 이름 자리 구분자(_)나 경로 문자가 섞이면 이름 꼴이 깨진다.
        if not isinstance(label, str) or re.search(r"[_/\\:]", label):
            raise ValueError(f"sermon_kinds.label_by_kind['{kind}'] must be a short text without _ / \\ : — {label!r}")


def _validate_import_block(block: Any, name: str, folders: tuple[str, ...], texts: tuple[str, ...] = ()) -> None:
    """자료·강의 정리 묶음의 공통 검사 — 목록 칸 · 볼트 안 폴더 · 제목·날짜 방식 · 글자 칸."""
    if block is None:
        return
    if not isinstance(block, dict):
        raise ValueError(f"{name} must be an object")
    for key in ("sources", "file_types"):
        if not isinstance(block.get(key, []), list):
            raise ValueError(f"{name}.{key} must be a list")
    for key in folders:
        folder = str(block.get(key) or "")
        if folder and escapes_vault(folder):
            raise ValueError(f"{name}.{key} must be a vault-relative folder: {folder}")
    if block.get("title_source", "filename") not in TITLE_SOURCES:
        raise ValueError(f"{name}.title_source must be one of {sorted(TITLE_SOURCES)}")
    if block.get("date_fallback", "") not in DATE_FALLBACKS:
        raise ValueError(f"{name}.date_fallback must be one of {sorted(DATE_FALLBACKS)}")
    for key in texts:
        value = block.get(key)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{name}.{key} must be a string")


def validate_materials(materials: Any) -> None:
    """자료 정리 묶음 — 없으면 통과(옛 설정은 merge_defaults 가 채운다)."""
    _validate_import_block(materials, "materials", ("main_folder", "fragment_folder"))


def validate_lectures(lectures: Any) -> None:
    """강의 정리 묶음 — 없으면 통과(옛 설정은 merge_defaults 가 채운다). 자료 정리와 같은 검사 + 초안 폴더."""
    _validate_import_block(lectures, "lectures", ("main_folder", "fragment_folder", "draft_folder"),
                           ("main_note_pattern", "fragment_world", "route", "outcome"))


def validate_config(config: dict[str, Any]) -> None:
    missing = REQUIRED_TOP_LEVEL - set(config)
    if missing:
        raise ValueError(f"config missing top-level keys: {', '.join(sorted(missing))}")
    if config["safety"].get("overwrite_existing") is True:
        raise ValueError("unsafe config: safety.overwrite_existing must be false by default")
    if config["safety"].get("preserve_original_files") is not True:
        raise ValueError("unsafe config: safety.preserve_original_files must be true")
    # These two used to be declarative only. Enforcing them keeps the config from
    # promising a safety property the pastor does not actually get.
    if config["safety"].get("dry_run_first", True) is not True:
        raise ValueError("unsafe config: safety.dry_run_first must be true")
    if config["safety"].get("require_approval_before_write", True) is not True:
        raise ValueError("unsafe config: safety.require_approval_before_write must be true")
    if not isinstance(config["input"].get("sermon_sources"), list):
        raise ValueError("input.sermon_sources must be a list")
    exclude = config["input"].get("exclude_words", [])
    if not isinstance(exclude, list) or any(not isinstance(w, str) for w in exclude):
        raise ValueError("input.exclude_words must be a list of strings")

    naming = config["naming"]
    if naming.get("collision_policy", "ask") not in {"ask", "skip"}:
        raise ValueError("naming.collision_policy must be 'ask' or 'skip'")
    if naming.get("fragment_collision_policy", "skip") not in {"ask", "skip", "merge"}:
        raise ValueError("naming.fragment_collision_policy must be 'ask', 'skip', or 'merge'")
    if not isinstance(naming.get("target_markers", []), list):
        raise ValueError("naming.target_markers must be a list")
    if not isinstance(naming.get("folder_to_target", {}), dict):
        raise ValueError("naming.folder_to_target must be an object")
    if naming.get("date_fallback", "") not in DATE_FALLBACKS:
        raise ValueError(f"naming.date_fallback must be one of {sorted(DATE_FALLBACKS)}")
    validate_sermon_kinds(config.get("sermon_kinds"))

    if not isinstance(config["classification"].get("require_value_prefix", {}), dict):
        raise ValueError("classification.require_value_prefix must be an object")
    if config["classification"].get("d_axis", "Doctrine") not in {"Doctrine", "Discipline"}:
        raise ValueError("classification.d_axis must be 'Doctrine' or 'Discipline'")
    if config["classification"].get("fragment_word", "full") not in {"full", "light"}:
        raise ValueError("classification.fragment_word must be 'full' or 'light'")
    if not isinstance(config["classification"].get("source_note", ""), str):
        raise ValueError("classification.source_note must be a string")
    validate_materials(config.get("materials"))
    validate_lectures(config.get("lectures"))
    if config["classification"].get("use_word"):
        for key in ("world_values", "outcome_values", "route_values", "doctrine_values"):
            if not isinstance(config["classification"].get(key), list):
                raise ValueError(f"classification.{key} must be a list")
    allowed_placeholders = {"{normalized}", "{book}", "{chapter}", "{verse}"}
    style = config["bible"].get("link_style", "")
    if "{normalized}" not in style:
        # Other placeholders may be supported later, but normalized is the safe MVP contract.
        raise ValueError("bible.link_style must include {normalized}")
    unknown_placeholders = set("{" + name + "}" for name in re.findall(r"\{([^{}]+)\}", style)) - allowed_placeholders
    if unknown_placeholders:
        raise ValueError(f"unsupported bible.link_style placeholders: {', '.join(sorted(unknown_placeholders))}")


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
    except (AttributeError, ValueError):
        pass
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    paths = [a for a in sys.argv[1:] if not a.startswith("--")]
    cfg = load_config(paths[0]) if paths else default_config()
    if "--word-list" in flags:
        # 분류할 때 볼 허용 목록을 짧게 — 대시보드가 있으면 묶음(대분류·D 절)째, 없으면 설정 목록 그대로.
        # 값은 표지 없이 적어도 노트를 만드는 스크립트가 대시보드 글자로 되돌려 저장한다.
        text = ""
        cls = cfg.get("classification") or {}
        note = Path(str((cfg.get("vault") or {}).get("path") or "")).expanduser() / str(cls.get("source_note") or "")
        if cls.get("source_note") and note.is_file():
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                from parse_word_source import compact_lists  # 설교·자료 정리 스킬에만 있는 파일
                text = compact_lists(note, cls)
            except ImportError:
                text = ""
        if not text:
            def bare(values):
                return " · ".join(re.sub(r"^[^\w]+", "", str(v).replace("\ufe0f", "")).strip() for v in values)
            text = "\n".join([
                f"World(1개): {bare(cls.get('world_values') or [])}",
                f"Outcome(1개): {bare(cls.get('outcome_values') or [])}",
                f"Route(1개): {bare(cls.get('route_values') or [])}",
                f"D({cls.get('d_axis', 'Doctrine')} — {cls.get('d_label') or ''}, 3~6개 또는 빈 배열): "
                f"{bare(cls.get('doctrine_values') or [])}",
                "(값은 이 목록의 글자 그대로 — 앞 표지 📩·🏷️·📝·🔖 는 적지 않아도 저장할 때 붙는다)",
            ])
        print(text)
    elif "--brief" in flags:
        # 설정 확인용 — 허용 목록은 개수만(목록 전체는 --word-list). 대화에 남는 출력이 짧을수록 토큰이 적다.
        brief = json.loads(json.dumps(cfg))
        for key in ("world_values", "outcome_values", "route_values", "doctrine_values"):
            values = (brief.get("classification") or {}).get(key)
            if isinstance(values, list):
                brief["classification"][key] = f"{len(values)}개 (목록은 --word-list)"
        print(json.dumps(brief, ensure_ascii=False, indent=1))
    else:
        print(json.dumps(cfg, ensure_ascii=False, indent=2))
