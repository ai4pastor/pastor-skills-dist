#!/usr/bin/env python3
"""쓰기 전 자동 검토 — 조각 품질과 조각마다의 WORD 완비를 스크립트로 본다(토큰 0).

build_notes.py 가 `--review` 로 부르고, `--write` 때도 다시 부른다.
    error   반드시 고칠 것 — 빠진 분류 축, 💡 표지 짝 어긋남(설교 「본 설교 적용:」 · 자료 「본 자료 적용:」 ·
            강의 「본 강의 적용:」), 틀에 맞지 않는 제목(💡 · 강의의 🛠️ 「도구·실습 이름 - 핵심」) …
            오류가 남아 있으면 쓰기를 막는다(목사님이 보고 그대로 진행하라고 하시면 --accept-review).
    warn    판단할 것 — 근거가 약해 보이는 분류값, 일반어 태그, 조각 수가 원고 길이와 맞지 않음 …

검토는 '모양'과 '근거 낱말'만 본다. 뜻이 맞는지는 걸린 조각만 Claude 가 다시 읽어 판단한다 —
전체를 다시 분석하지 않으니 토큰이 들지 않는다.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from note_utils import (  # noqa: E402
    PRACTICE_MARK,
    check_title_style,
    compare_key,
    is_practice_title,
    practice_title_ok,
    title_kind,
)

GENERIC_TAGS = {"노트", "정리", "설교", "말씀", "자료", "메모", "내용", "강의", "기타", "요약", "본문", "생각",
                "note", "memo"}
# 💡 조각 끝 글머리 짝 — 갈래마다 다르다. 🛠️ 실습·도구(강의 갈래)는 짝이 없다.
APPLY_PREFIX = {"sermon": "본 설교 적용:", "material": "본 자료 적용:", "lecture": "본 강의 적용:"}
ALL_APPLY_PREFIXES = tuple(APPLY_PREFIX.values())
MODE_NOUN = {"sermon": "설교", "material": "자료", "lecture": "강의"}
# 완결 서술문 끝맺음 — 조각 글머리는 개조식(~임·~함·~없음)이어야 한다.
SENTENCE_END = re.compile(r"(?:습니다|입니다|이다|한다|된다|있다|없다|였다|했다|하다)\.?$")
TITLE_BAD_CHARS = set(':?/\\*<>|"#^[]')


def strip_prefix(value: str) -> str:
    """[[🔖칭의]] / 🔖칭의 / 📩 206 설교 조각 → 비교용 낱말."""
    text = re.sub(r"^\[\[|\]\]$", "", str(value).strip())
    text = re.sub(r"^[^\w가-힣]+", "", text)  # 앞의 이모지·기호
    return re.sub(r"^\d{3}\s+", "", text).strip()


def grounded(term: str, haystack: str) -> bool:
    """분류값 낱말이 조각 글에 근거가 있는가 — 전체 낱말 또는 앞 두 글자가 나오면 근거로 본다."""
    term = term.replace(" ", "")
    if not term:
        return True
    hay = haystack.replace(" ", "")
    return term in hay or (len(term) >= 2 and term[:2] in hay)


def similar(a: str, b: str) -> bool:
    ka, kb = compare_key(a), compare_key(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    short, long_ = sorted((ka, kb), key=len)
    return len(short) >= 6 and short in long_


def bullet_overlap(a: list[str], b: list[str]) -> float:
    ka = {compare_key(x) for x in a if compare_key(x)}
    kb = {compare_key(x) for x in b if compare_key(x)}
    if not ka or not kb:
        return 0.0
    return len(ka & kb) / min(len(ka), len(kb))


def issue(level: str, where: str, rule: str, message: str, fix: str = "") -> dict[str, str]:
    out = {"level": level, "where": where, "rule": rule, "message": message}
    if fix:
        out["fix"] = fix
    return out


def review_fragment(frag: dict[str, Any], mode: str, config: dict[str, Any], main_word: dict[str, list[str]] | None
                    ) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    title = str(frag.get("title", ""))
    where = f"조각 「{title}」"
    kind = str(frag.get("kind") or "argument")
    bullets = [str(b) for b in frag.get("bullets") or []]
    body = " ".join([title, *bullets])
    apply_prefix = APPLY_PREFIX.get(mode, APPLY_PREFIX["sermon"])

    # ── 제목 ──
    if set(title) & TITLE_BAD_CHARS:
        found.append(issue("error", where, "title-chars", "파일 이름에 쓸 수 없는 글자가 있습니다",
                           "콜론·물음표·대괄호 등을 빼고 제목을 다시 씁니다"))
    is_illustration = title.startswith("💡") or kind == "illustration"
    # 🛠️ 실습·도구 — 강의 갈래에만 있는 종류(설교·자료 갈래에서는 지금까지처럼 주장 조각으로 본다).
    is_practice = (mode == "lecture" and not title.startswith("💡")
                   and (is_practice_title(title) or kind == "practice"))
    if is_practice:
        is_illustration = False
    if title.startswith("💡") and not title.startswith("💡 "):
        found.append(issue("error", where, "illustration-space", "💡 뒤에 띄어쓰기가 없습니다", "「💡 이름 - 핵심」 꼴로"))
    if is_illustration and not re.match(r"^💡 .+ - .+$", title):
        found.append(issue("error", where, "illustration-title", "예화·사례 조각 제목이 「💡 이름 - 핵심」 꼴이 아닙니다",
                           "예: 💡 지도 없는 등산객 - 방향 감각만으로는 정상에 못 간다"))
    if is_practice and not practice_title_ok(title):
        found.append(issue("error", where, "practice-title",
                           f"실습·도구 조각 제목이 「{PRACTICE_MARK} 도구·실습 이름 - 핵심」 꼴이 아닙니다",
                           f"예: {PRACTICE_MARK} Readwise - 하이라이트를 한곳에 모은다 (표지 뒤 띄어쓰기와 「 - 」)"))
    style = title_kind(title, kind, mode)
    if is_illustration:
        style = "illustration"
    for message in check_title_style(title, style):
        if (is_illustration or is_practice) and "권장 길이" not in message:
            continue  # 💡·🛠️ 꼴은 위에서 오류로 이미 본다
        found.append(issue("warn", where, "title-style", message))

    # ── 💡 표지 짝 ──  (🛠️ 실습·도구는 짝이 없다 — 「본 … 적용:」 줄을 쓰지 않는다)
    last = bullets[-1].strip() if bullets else ""
    apply_lines = [b for b in bullets if b.strip().startswith(ALL_APPLY_PREFIXES)]
    if is_illustration and not last.startswith(apply_prefix):
        found.append(issue("error", where, "illustration-apply",
                           f"💡 조각의 마지막 글머리가 「{apply_prefix} …」가 아닙니다",
                           f"이야기가 이 {MODE_NOUN.get(mode, '설교')}의 어디에 쓰였는지 한 줄로 끝맺습니다"))
    if not is_illustration and apply_lines:
        found.append(issue("error", where, "proposition-apply",
                           f"💡가 아닌 조각에 「{apply_prefix}」 줄이 있습니다",
                           "예화라면 제목을 💡로, 아니면 적용을 「→ …」 글머리로 바꿉니다"))

    # ── 글머리 ──
    # 인용(quote) 조각은 원문 한 줄 + 출처라 글머리 하나로도 온전하다(조각 규칙 문서의 정의 — 1.9.0 시연에서 쓰기가 막혔다).
    min_bullets = 1 if kind == "quote" else 2
    if len(bullets) < min_bullets:
        found.append(issue("error", where, "bullets-few", f"글머리가 {len(bullets)}개뿐입니다",
                           "원문 인용 한 줄을 글머리로 적습니다" if kind == "quote"
                           else "본문 근거를 2~5개 글머리로 압축합니다"))
    elif len(bullets) > 7:
        found.append(issue("warn", where, "bullets-many", f"글머리가 {len(bullets)}개입니다 — 조각을 나눌지 봅니다"))
    sentences = [b for b in bullets if SENTENCE_END.search(b.strip().rstrip("*")) and not b.strip().startswith("[[")]
    if bullets and len(sentences) / len(bullets) > 0.34:
        found.append(issue("warn", where, "not-bulleted", "글머리 여럿이 완결 서술문(~이다·~합니다)입니다",
                           "개조식(~임·~함·~없음)으로 압축합니다"))
    long_lines = [b for b in bullets if len(b) > 100 and not b.strip().startswith("[[")]
    if long_lines:
        found.append(issue("warn", where, "bullet-long", f"100자 넘는 글머리 {len(long_lines)}개 — 줄 수보다 밀도"))

    # ── WORD ──
    word = frag.get("word")
    if config["classification"].get("use_word") and isinstance(word, dict):
        route_needed = bool(config["classification"].get("route_values"))
        for axis, label in (("world", "W(World)"), ("outcome", "O(Outcome)"), ("route", "R(Route)")):
            if axis == "route" and not route_needed:
                continue
            if not word.get(axis):
                found.append(issue("error", where, f"word-{axis}", f"{label} 값이 비었습니다",
                                   "허용 목록에서 하나 고르거나 설정의 기본값을 확인합니다"))
        tags = [str(t) for t in word.get("tags") or []]
        if not tags:
            found.append(issue("error", where, "tags-none", "태그가 없습니다", "공백 없는 한국어 태그 3~8개"))
        elif not 3 <= len(tags) <= 8:
            found.append(issue("warn", where, "tags-count", f"태그가 {len(tags)}개입니다 — 3~8개"))
        generic = [t for t in tags if t in GENERIC_TAGS]
        if generic:
            found.append(issue("warn", where, "tags-generic", f"너무 일반적인 태그: {', '.join(generic)}",
                               "이 조각만의 낱말로 바꿉니다"))
        if len({compare_key(t) for t in tags}) < len(tags):
            found.append(issue("warn", where, "tags-dup", "같은 태그가 두 번 있습니다"))
        d_terms = [strip_prefix(d) for d in word.get("doctrine") or []]
        overlap = [t for t in tags if compare_key(t) in {compare_key(d) for d in d_terms}]
        if overlap:
            found.append(issue("warn", where, "tags-equal-d", f"태그가 D 값과 같습니다: {', '.join(overlap)}",
                               "태그는 D 와 다른 각도의 낱말로"))
        weak = [d for d in d_terms if not grounded(d, body)]
        if weak:
            found.append(issue("warn", where, "d-ungrounded", f"본문에서 근거를 찾기 어려운 D 값: {', '.join(weak)}",
                               "조각이 그 주제를 실제로 다루면 그대로 둡니다(낱말이 글에 그대로 없어도 됩니다) — "
                               "다루지 않을 때만 뺍니다"))
        main_d = {compare_key(strip_prefix(d)) for d in (main_word or {}).get("doctrine") or []}
        frag_d = {compare_key(d) for d in d_terms}
        if len(main_d) >= 3 and frag_d and frag_d == main_d:
            found.append(issue("warn", where, "d-copied", "메인 노트의 D 를 그대로 베낀 것으로 보입니다",
                               "이 조각이 실제로 다루는 주제 1~3개만 남깁니다"))
        if (config["classification"].get("d_axis", "Doctrine") == "Doctrine" and kind == "doctrine"
                and not d_terms):
            found.append(issue("warn", where, "d-missing", "교리 설명 조각인데 D 값이 없습니다"))
    return found


def review_item(item: dict[str, Any], mode: str, config: dict[str, Any]) -> dict[str, Any]:
    fragments = item.get("fragments") or []
    name = Path(str(item.get("source", ""))).name
    found: list[dict[str, str]] = []
    chars = int(item.get("chars") or 0)
    n = len(fragments)
    if item.get("fragment_mode") == "deterministic":
        found.append(issue("error", name, "no-analysis", "조각 분석 결과가 없어 기계적으로 나눴습니다",
                           "이 원고를 분석해 청크 JSON 에 넣고 미리보기를 다시 돌립니다"))
    if chars and n:
        if chars > 3000 and n < max(3, chars // 3000):
            found.append(issue("warn", name, "fragments-few", f"원고 {chars:,}자에 조각 {n}개 — 너무 적을 수 있습니다",
                               "논지·해석·예화·적용 단위가 더 있는지 봅니다(한 조각에 욱여넣지 않기)"))
        if n > max(4, chars // 300):
            found.append(issue("warn", name, "fragments-many", f"원고 {chars:,}자에 조각 {n}개 — 너무 잘게 나뉘었을 수 있습니다",
                               "50% 넘게 겹치는 조각은 합칩니다"))
    if mode == "sermon" and n >= 3 and not any(str(f.get("title", "")).startswith("💡") for f in fragments):
        found.append(issue("warn", name, "no-illustration",
                           "💡 예화 조각이 하나도 없습니다 — 원고의 이야기·비유·사례를 다시 훑어봅니다",
                           "이야기를 빼면 남는 것이 거의 없는 단락이면 💡 조각"))
    for i, a in enumerate(fragments):
        for b in fragments[i + 1:]:
            if similar(str(a.get("title", "")), str(b.get("title", ""))) or \
                    bullet_overlap(a.get("bullets") or [], b.get("bullets") or []) >= 0.5:
                found.append(issue("warn", name, "fragments-dup",
                                   f"「{a.get('title')}」와 「{b.get('title')}」가 많이 겹칩니다", "합칠지 봅니다"))

    main_word = item.get("word")
    if config["classification"].get("use_word"):
        if not isinstance(main_word, dict):
            found.append(issue("error", name, "main-word", "메인 노트 분류(WORD) 제안이 없습니다",
                               "분석 결과를 word 청크 JSON 에 넣습니다"))
        else:
            for axis, label in (("world", "W"), ("outcome", "O"), ("route", "R")):
                if axis == "route" and not config["classification"].get("route_values"):
                    continue
                if not main_word.get(axis):
                    found.append(issue("error", name, f"main-{axis}", f"메인 노트의 {label} 값이 비었습니다"))
            d_count = len(main_word.get("doctrine") or [])
            if mode == "sermon" and config["classification"].get("d_axis", "Doctrine") == "Doctrine" and d_count < 3:
                found.append(issue("warn", name, "main-d-few", f"메인 노트 D 가 {d_count}개 — 설교는 보통 3~6개"))
            if d_count > 6:
                found.append(issue("warn", name, "main-d-many", f"메인 노트 D 가 {d_count}개 — 6개 이하로"))
            if mode in ("material", "lecture") and 0 < d_count < 3:
                # 분류 규칙: 자료·강의 노트 D 는 관련 주제가 있으면 3~6개, 없으면 빈 배열(12-07 수강생 시험 — 2개가 그냥 지나갔다).
                noun = MODE_NOUN[mode]
                found.append(issue("warn", name, "main-d-between",
                                   f"{noun} 노트 D 가 {d_count}개 — 관련 주제가 있으면 3~6개, 없으면 0개",
                                   f"{noun} 전체 흐름에 맞는 값을 분류표에서 더 고르거나, 관련 주제가 아니면 비웁니다"))
            tags = main_word.get("tags") or []
            if not 3 <= len(tags) <= 8:
                found.append(issue("warn", name, "main-tags", f"메인 노트 태그 {len(tags)}개 — 3~8개"))

    for frag in fragments:
        if frag.get("action") in ("skip", "merge"):
            continue  # 이미 있는 조각 — 이번에 쓰지 않거나 글머리만 더한다
        found.extend(review_fragment(frag, mode, config, main_word if isinstance(main_word, dict) else None))
    return {"source": name, "fragments": n, "chars": chars, "issues": found}


def review(plan: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    mode = str(plan.get("kind") or "sermon")
    items = [review_item(item, mode, config) for item in plan.get("items") or []]
    errors = sum(1 for it in items for i in it["issues"] if i["level"] == "error")
    warns = sum(1 for it in items for i in it["issues"] if i["level"] == "warn")
    lines = []
    for it in items:
        e = sum(1 for i in it["issues"] if i["level"] == "error")
        w = sum(1 for i in it["issues"] if i["level"] == "warn")
        lines.append(f"{it['source']}: 조각 {it['fragments']}개 · 고칠 것 {e} · 살펴볼 것 {w}")
    return {
        "status": "pass" if errors == 0 and warns == 0 else ("needs_fix" if errors else "check"),
        "errors": errors,
        "warnings": warns,
        "lines": lines,
        "items": [it for it in items if it["issues"]],
    }
