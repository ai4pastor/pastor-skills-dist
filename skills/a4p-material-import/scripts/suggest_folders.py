#!/usr/bin/env python3
"""목사님 볼트를 훑어 폴더·분류 노트 후보를 찾아 준다.

    python3 scripts/suggest_folders.py "{볼트 경로}" [--limit 8]
    python3 scripts/suggest_folders.py "{볼트 경로}" --mode lecture [--lecture-base "{폴더}"]   # 강의 노트·조각 폴더

베이직 스킬은 목사님께 빈칸을 타이핑하게 하지 않는다. 볼트를 먼저 읽고
"이 폴더가 맞습니까?" 로 물어보기 위한 재료를 만든다.

읽기 전용이다. 성경 구절 노트가 수만 개인 볼트를 고려해 깊이와 개수를 제한한다.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import json
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))

from find_word_template import search as search_word_template  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

MAX_DEPTH = 3
SKIP_DIRS = {".obsidian", ".trash", ".git", "node_modules", ".vault-sermon-import", "__pycache__"}

SERMON_WORDS = ["설교", "sermon", "말씀", "주일", "예배", "강해"]
FRAGMENT_WORDS = ["조각", "fragment", "메모", "note", "노트", "영감", "묵상조각"]
BIBLE_WORDS = ["성경", "bible", "구절", "verse"]
# 자료 정리(a4p-material-import)용 — 설교가 아닌 외부 자료를 두는 폴더
MATERIAL_WORDS = ["자료", "참고", "reference", "resource", "리소스", "강의", "독서", "책", "논문", "클리핑",
                  "clipping", "문서", "수집", "아카이브", "archive", "인박스", "inbox"]
# 강의 정리(a4p-lecture-import, --mode lecture)용 — 내가 한 강의 노트·강의 조각을 두는 폴더
LECTURE_WORDS = ["강의", "lecture", "세미나", "seminar", "교안", "특강", "수업", "강좌", "커리큘럼", "curriculum",
                 "교육", "education", "워크숍", "workshop", "course"]
# 조각 폴더로 보는 낱말(「노트」는 강의 노트 폴더와 겹쳐 뺀다)
LECTURE_FRAGMENT_MARKS = ["조각", "fragment"]
LECTURE_MAIN_NAME = "강의 노트"
LECTURE_FRAGMENT_NAME = "강의 조각"
WORD_NOTE_WORDS = ["word", "분류", "속성", "taxonomy", "체계", "가이드라인", "인덱스"]

# 분류 노트 판별용 접두어 (parse_word_source.py 와 같은 계약)
AXIS_PREFIXES = {"world": "📩", "world_major": "📖", "outcome": "🏷", "route": "📝", "doctrine": "🔖"}


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def strip_number_prefix(name: str) -> str:
    return re.sub(r"^\d+[.\-]?\s*", "", name)


def score_folder(rel: Path, words: list[str]) -> int:
    """폴더 경로에 키워드가 얼마나 들어있는지."""
    text = nfc(str(rel)).lower()
    score = 0
    for word in words:
        if word.lower() in text:
            score += 3
    # 마지막 구성요소에 있으면 가중
    leaf = nfc(rel.name).lower()
    for word in words:
        if word.lower() in leaf:
            score += 2
    return score


def walk_folders(vault: Path) -> list[tuple[Path, int]]:
    """(상대경로, 그 폴더의 직속 .md 개수). 깊이 제한."""
    out: list[tuple[Path, int]] = []
    for path in vault.rglob("*"):
        if not path.is_dir():
            continue
        rel = path.relative_to(vault)
        if len(rel.parts) > MAX_DEPTH:
            continue
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts):
            continue
        try:
            md_count = sum(1 for p in path.iterdir() if p.is_file() and p.suffix == ".md")
        except OSError:
            continue
        out.append((rel, md_count))
    return out


def candidates(folders: list[tuple[Path, int]], words: list[str], limit: int,
               avoid: list[str] | None = None) -> list[dict]:
    """키워드 점수 순 후보.

    avoid 는 다른 용도의 폴더를 1순위에서 밀어낸다. "설교조각" 은 '설교' 를 품고
    있어 설교 폴더 1순위로 올라오는데, 스킬은 1순위를 권하므로 그대로 두면 메인
    노트를 조각 폴더에 넣자고 제안하게 된다.
    """
    scored = []
    for rel, md_count in folders:
        score = score_folder(rel, words)
        if score <= 0:
            continue
        if avoid:
            leaf = nfc(rel.name).lower()
            if any(word.lower() in leaf for word in avoid):
                score -= 4
        scored.append({"path": str(rel), "score": score, "notes": md_count,
                       "leaf": strip_number_prefix(rel.name)})
    scored.sort(key=lambda r: (-r["score"], -r["notes"], r["path"]))
    return scored[:limit]


def find_word_notes(vault: Path, folders: list[tuple[Path, int]], limit: int) -> list[dict]:
    """분류 정리 노트 후보. 파일명 키워드 → 그다음 접두어 밀도."""
    hits: list[dict] = []
    seen: set[Path] = set()

    def inspect(path: Path) -> dict | None:
        try:
            if path.stat().st_size > 200_000:
                return None
            text = nfc(path.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            return None
        matched = {}
        for axis, prefix in AXIS_PREFIXES.items():
            count = len(re.findall(rf"\[\[{re.escape(prefix)}", text))
            if count:
                matched[axis] = count
        if len(matched) < 2:
            return None
        return {"path": str(path.relative_to(vault)), "matched_axes": matched,
                "total": sum(matched.values())}

    # 1) 파일명에 분류 키워드가 있는 노트
    for rel, _ in folders:
        folder = vault / rel
        try:
            entries = [p for p in folder.iterdir() if p.is_file() and p.suffix == ".md"]
        except OSError:
            continue
        for path in entries:
            name = nfc(path.stem).lower()
            if any(word in name for word in WORD_NOTE_WORDS):
                if path in seen:
                    continue
                seen.add(path)
                info = inspect(path)
                if info:
                    info["why"] = "파일명에 분류 관련 단어"
                    hits.append(info)

    # 2) 못 찾으면 설정·인덱스 성격 폴더만 훑는다
    if not hits:
        for rel, _ in folders:
            if not any(w in nfc(str(rel)).lower() for w in ["setting", "설정", "meta", "index", "인덱스", "가이드"]):
                continue
            folder = vault / rel
            try:
                entries = [p for p in folder.iterdir() if p.is_file() and p.suffix == ".md"][:60]
            except OSError:
                continue
            for path in entries:
                if path in seen:
                    continue
                seen.add(path)
                info = inspect(path)
                if info:
                    info["why"] = "설정·인덱스 폴더에서 분류 접두어 발견"
                    hits.append(info)

    hits.sort(key=lambda r: -r["total"])
    return hits[:limit]


def number_prefix(name: str) -> int | None:
    m = re.match(r"^(\d+)[.\-]?\s", nfc(name))
    return int(m.group(1)) if m else None


def number_scheme(base_number: int | None) -> tuple[int, int]:
    """(번호 간격, 범위) — 백 단위 폴더(200.) 아래는 10씩(210·220), 십 단위(20.) 아래는 1씩(21·22). 그 밖은 (0, 0) = 번호 없이."""
    if base_number is not None and base_number >= 100 and base_number % 100 == 0:
        return 10, 100
    if base_number is not None and base_number >= 10 and base_number % 10 == 0:
        return 1, 10
    return 0, 0


def new_child_folder(vault: Path, base_path: Path, name: str, taken: set[int]) -> tuple[str, str]:
    """base 아래 새 폴더 — (볼트 안 경로, 까닭). 번호 체계가 있으면 있는 번호 **뒤에** 붙인다(사이를 채우지 않는다).

    taken = 이번에 같은 base 에 이미 정한 번호(둘 이상 만들 때) — 정한 번호를 더한다. 번호가 다 찼으면 번호 없이.
    """
    base_number = number_prefix(base_path.name)
    step, span = number_scheme(base_number)
    if step and base_number is not None:
        used = set(taken)
        if (vault / base_path).is_dir():
            for child in (vault / base_path).iterdir():
                if child.is_dir():
                    n = number_prefix(child.name)
                    if n is not None:
                        used.add(n)
        siblings = [n for n in used if base_number < n < base_number + span]
        number = (max(siblings) if siblings else base_number) + step
        if number < base_number + span:
            taken.add(number)
            return str(base_path / f"{number}. {name}"), f"「{base_path.name}」 번호 체계에 맞춘 새 폴더"
    return str(base_path / name), "새 폴더"


def kind_folders(vault: Path, folders: list[tuple[Path, int]], sermon_candidates: list[dict],
                 kinds: list[str], base: str = "") -> dict:
    """설교 구분마다 넣을 폴더 — 볼트에 이미 있으면 그 폴더, 없으면 볼트 번호 체계에 맞춘 새 이름.

    예: 「200. 설교」 아래 210·220 이 있으면 새 구분은 230, 「20. 설교」 아래 21·22 면 23,
    번호 체계가 없으면 「설교/새벽기도회」.
    """
    from guess_naming import kind_for  # 설교 구분 사전 — 설교 정리 스킬에만 있는 파일이라 여기서 불러온다

    if not base:
        top = sermon_candidates[0]["path"] if sermon_candidates else ""
        if top and kind_for(strip_number_prefix(Path(top).name)):
            top = str(Path(top).parent) if str(Path(top).parent) != "." else ""
        base = top
    base_path = Path(base) if base else Path("설교")
    existing: dict[str, str] = {}
    for rel, _count in folders:
        if len(rel.parts) > MAX_DEPTH:
            continue
        hit = kind_for(strip_number_prefix(nfc(rel.name)))
        if hit and hit not in existing and (not base or str(rel).startswith(str(base_path))):
            existing[hit] = str(rel)
    out = []
    taken: set[int] = set()
    for kind in kinds:
        if kind in existing:
            out.append({"kind": kind, "path": existing[kind], "exists": True, "why": "볼트에 이미 있는 폴더"})
            continue
        # 새 폴더는 있는 번호 **뒤에** 붙인다(사이를 채우지 않는다) — new_child_folder.
        path, why = new_child_folder(vault, base_path, kind, taken)
        out.append({"kind": kind, "path": path, "exists": False, "why": why})
    return {"base": str(base_path), "base_exists": (vault / base_path).is_dir(), "folders": out}


def leaf_key(name: str) -> str:
    """폴더 이름 비교용 — 앞 번호·띄어쓰기를 떼고 소문자로(「31. 강의 노트」 → 「강의노트」)."""
    return re.sub(r"\s+", "", strip_number_prefix(nfc(name))).lower()


def lecture_note_folders(folders: list[tuple[Path, int]], limit: int) -> list[dict]:
    """강의 노트를 둘 만한 폴더 — 강의·세미나·교육 … 낱말. 조각 폴더·설교 폴더는 뒤로 민다."""
    return candidates(folders, LECTURE_WORDS, limit, avoid=LECTURE_FRAGMENT_MARKS + ["설교", "sermon"])


def lecture_folders(vault: Path, folders: list[tuple[Path, int]], limit: int, base: str = "") -> dict:
    """강의 정리(--mode lecture) — 강의 노트·강의 조각 폴더 후보와, 새로 만들 때의 이름.

    lecture_folders           강의 노트를 둘 만한 폴더(강의·세미나·교육 … 낱말 — 조각·설교 폴더는 뒤로)
    lecture_fragment_folders  강의 조각 폴더(강의 낱말과 조각 낱말이 함께 든 폴더)
    lecture_new               새로 만들 때 — main(강의 노트) · fragment(강의 조각). 볼트에 이미 있으면 exists: true.
                              새 이름은 구분별 폴더와 같은 규칙(있는 번호 뒤에 붙이기). 강의 노트는 강의 영역 폴더
                              (1순위 후보 경로에서 강의 낱말이 든 가장 위 폴더 · 또는 base) 아래, 강의 조각은 볼트의
                              조각 폴더(「…조각」) 옆 — 조각 폴더가 없거나 base 를 주면 강의 노트와 같은 곳.
    """
    main = lecture_note_folders(folders, limit)
    fragments = []
    for rel, md_count in folders:
        leaf = nfc(rel.name).lower()
        text = nfc(str(rel)).lower()
        if any(m in leaf for m in LECTURE_FRAGMENT_MARKS) and any(w.lower() in text for w in LECTURE_WORDS):
            fragments.append({"path": str(rel), "score": score_folder(rel, LECTURE_WORDS + LECTURE_FRAGMENT_MARKS),
                              "notes": md_count, "leaf": strip_number_prefix(rel.name)})
    fragments.sort(key=lambda r: (-r["score"], -r["notes"], r["path"]))

    # 이미 있는 「강의 노트」·「강의 조각」 폴더(앞 번호·띄어쓰기 무시) — 얕은 것이 먼저다.
    found: dict[str, str] = {}
    for rel, _ in sorted(folders, key=lambda f: (len(f[0].parts), str(f[0]))):
        key = leaf_key(rel.name)
        if key in {leaf_key(LECTURE_MAIN_NAME), leaf_key(LECTURE_FRAGMENT_NAME)}:
            found.setdefault(key, str(rel))
    if base:
        main_base = Path(base)
    else:
        top = next((c["path"] for c in main
                    if not any(m in nfc(Path(c["path"]).name).lower() for m in LECTURE_FRAGMENT_MARKS)
                    and leaf_key(Path(c["path"]).name) != leaf_key(LECTURE_MAIN_NAME)), "")
        # 1순위 폴더 경로에서 강의 낱말이 든 가장 위 폴더(「30. 강의/31. 세미나 자료」 → 「30. 강의」) — 새 폴더는 강의 영역 바로 아래에.
        parts = Path(top).parts if top else ()
        depth = next((i for i in range(len(parts))
                      if any(w.lower() in nfc(parts[i]).lower() for w in LECTURE_WORDS)), len(parts) - 1)
        main_base = Path(*parts[:depth + 1]) if parts else Path("")
    # 강의 조각은 볼트의 조각 폴더 옆에 — 조각들을 한곳에 모아 두는 볼트가 많다(예: 「10. 노트/14. 설교조각」).
    frag_folder = next((rel for rel, _ in sorted(folders, key=lambda f: (-score_folder(f[0], LECTURE_FRAGMENT_MARKS),
                                                                         str(f[0])))
                        if any(m in nfc(rel.name).lower() for m in LECTURE_FRAGMENT_MARKS)), None)
    frag_base = frag_folder.parent if frag_folder is not None and not base else main_base

    taken: set[int] = set()
    shown_base = "" if str(main_base) in ("", ".") else str(main_base)  # 볼트 맨 위면 빈 문자열
    new: dict[str, object] = {"base": shown_base, "base_exists": (vault / main_base).is_dir()}
    for role, name, where in (("main", LECTURE_MAIN_NAME, main_base), ("fragment", LECTURE_FRAGMENT_NAME, frag_base)):
        hit = found.get(leaf_key(name))
        if hit:
            new[role] = {"path": hit, "exists": True, "why": "볼트에 이미 있는 폴더"}
            continue
        path, why = new_child_folder(vault, where, name, taken if where == main_base else set())
        if role == "fragment" and frag_folder is not None and where == frag_folder.parent:
            why = f"조각 폴더 「{frag_folder.name}」 옆 · {why}"
        new[role] = {"path": path, "exists": False, "why": why}
    return {"lecture_folders": main, "lecture_fragment_folders": fragments[:limit], "lecture_new": new}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("vault")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--kinds", default="", help="설교 구분(쉼표로) — 구분마다 넣을 폴더를 제안한다")
    parser.add_argument("--base", default="", help="구분별 폴더를 둘 설교 폴더(볼트 안 경로). 비우면 설교 폴더 1순위")
    parser.add_argument("--mode", choices=["sermon", "material", "lecture"], default="sermon",
                        help="lecture = 강의 조각 폴더 후보(lecture_fragment_folders)와 새로 만들 이름(lecture_new)을 "
                             "함께 낸다. sermon·material 은 지금 출력 그대로(강의 노트 폴더 후보 lecture_folders 는 늘 나온다)")
    parser.add_argument("--lecture-base", default="",
                        help="(--mode lecture) 강의 노트·강의 조각을 새로 만들 폴더(볼트 안 경로). 비우면 강의 폴더 1순위")
    args = parser.parse_args(argv[1:])

    vault = Path(args.vault).expanduser()
    if not vault.is_dir():
        print(json.dumps({"error": f"볼트 폴더를 찾을 수 없습니다: {vault}"}, ensure_ascii=False))
        return 1

    folders = walk_folders(vault)
    # 분류 정본은 템플릿 폴더·900번대 세팅 폴더에 있을 확률이 가장 높다. 그쪽을
    # 먼저 보고(옵시디언 설정을 직접 읽는다), 없을 때만 폴더 이름으로 훑는다.
    template_scan = search_word_template(vault, args.limit)
    word_notes = list(template_scan.get("word_sources") or [])
    if not word_notes:
        word_notes = find_word_notes(vault, folders, args.limit)

    result = {
        "vault": str(vault),
        "folder_count": len(folders),
        "sermon_folders": candidates(folders, SERMON_WORDS, args.limit, avoid=FRAGMENT_WORDS),
        "fragment_folders": candidates(folders, FRAGMENT_WORDS, args.limit),
        "bible_folders": candidates(folders, BIBLE_WORDS, args.limit),
        "material_folders": candidates(folders, MATERIAL_WORDS, args.limit, avoid=SERMON_WORDS),
        # 강의 정리(a4p-lecture-import)용 강의 노트 폴더 후보 — 조각 폴더 후보·새 이름은 --mode lecture 에서
        "lecture_folders": lecture_note_folders(folders, args.limit),
        "word_notes": word_notes,
        "sermon_templates": template_scan.get("sermon_templates") or [],
        "obsidian_settings": template_scan.get("obsidian_settings") or {},
    }
    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]
    if kinds:
        result["kind_folders"] = kind_folders(vault, folders, result["sermon_folders"], kinds, args.base)
    if args.mode == "lecture":
        result.update(lecture_folders(vault, folders, args.limit, args.lecture_base))
        if not result["lecture_folders"]:
            result["note_lecture"] = "강의 관련 폴더를 찾지 못했습니다 — lecture_new 의 새 폴더를 권합니다."
    if not result["sermon_folders"]:
        result["note_sermon"] = "설교 관련 폴더를 찾지 못했습니다. 새로 만들 폴더 이름을 여쭤보세요."
    if not result["fragment_folders"]:
        result["note_fragment"] = "조각 관련 폴더를 찾지 못했습니다. 새로 만들 폴더 이름을 여쭤보세요."
    if not result["word_notes"]:
        result["note_word"] = "분류 정리 노트를 찾지 못했습니다. 강의 표준 프리셋을 쓸지 여쭤보세요."
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
