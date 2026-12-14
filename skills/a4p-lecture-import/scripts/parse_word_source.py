#!/usr/bin/env python3
"""목사님 볼트의 분류 정리 노트를 읽어 프리셋 스키마 JSON으로 만든다.

    python3 scripts/parse_word_source.py "{노트 경로}"
    python3 scripts/parse_word_source.py "{노트}" --prefix world=🌍 --prefix doctrine=✝
    python3 scripts/parse_word_source.py "{노트}" --generic
    python3 scripts/parse_word_source.py --explain
    python3 scripts/parse_word_source.py "{노트}" --lecture --brief   # 강의 정리 추천(Route 완료 · Outcome 강의 · 조각 World)
    python3 scripts/parse_word_source.py "{대시보드}" --fill-config "{config}"                  # 미리보기
    python3 scripts/parse_word_source.py "{대시보드}" --fill-config "{config}" --approve WRITE  # 설정에 넣기

읽기 전용이다. 목사님 노트를 고치지 않는다(`--fill-config --approve WRITE` 는 스킬 설정 파일만 고친다).

분류의 기준은 목사님 볼트의 WORD 속성값 대시보드다. `--fill-config` 는 대시보드의 값 **전체**를
**글자 그대로**(📩·🏷️·🔖·📝 표지까지) 설정의 허용 목록에 넣는다 — 그래야 노트의 분류 링크가
대시보드·값 노트와 같은 링크가 되어 모두 이어진다. 설교용으로 좁히는 것(`--sermon-only`)은
추천일 뿐 허용 목록을 줄이지 않는다(자료 정리는 같은 목록 전체에서 고른다).

WORD 생성기의 전자동 템플릿(`const ALLOWED_WORLD = [...]`)만 있으면 그 배열을 읽고, 템플릿 코드가
노트에 쓰는 표지를 붙인다. 템플릿에는 OpenAI 키가 들어 있다 — 이 스크립트는 노트 내용을 출력하지 않는다.

파싱 계약 (기본 접두어)
    World 소분류   [[📩 201 청소년부 설교]]
    World 대분류   [[📖 200 설교 & 사역]]
    Outcome        [[🏷️ 설교]]
    Route          [[📝완료]]
    Doctrine       [[🔖칭의]]

축은 헤딩 이름이 아니라 **그 섹션에서 가장 많이 나온 접두어**로 판정한다.
강사 볼트는 `## ✝️ D — Doctrine` 이라고 적지만 목사님마다 제목이 다르므로,
제목에 의존하면 남의 볼트에서 곧바로 깨진다.

인식된 축이 하나뿐이어도 그것만 담아 반환하고 missing_axes 를 함께 준다.
비어 있는 축은 온보딩이 개별 질문으로 메운다.

값 앞에 이모지가 두 번 붙은 값(「🏷️ 📜 설교」 — WORD 생성기 입력칸에 이모지를 함께 적으면 생긴다)은
`double_marker`(개수 · 값 · 안내 note)로 알린다. 값은 바꾸지 않는다 — 값 노트·대시보드 링크가 그 글자 그대로다.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))

from note_utils import compare_key, has_secret, nfc, strip_vs, value_key  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

DEFAULT_PREFIXES = {
    "world": "📩 ",
    "world_major": "📖 ",
    "outcome": "🏷️ ",
    "route": "📝",
    "doctrine": "🔖",
}
AXES = ("world", "outcome", "route", "doctrine")


def prefix_pattern(prefix: str) -> str:
    """접두어 정규식. 이모지 뒤 U+FE0F 를 optional 로 둬서 🏷️ 와 🏷 를 모두 잡는다."""
    return "".join(re.escape(ch) + "️?" for ch in strip_vs(prefix))


def find_values(text: str, prefix: str) -> list[str]:
    pattern = re.compile(rf"\[\[({prefix_pattern(prefix)}[^\]|]+)\]\]")
    seen: dict[str, None] = {}
    for m in pattern.finditer(text):
        seen.setdefault(nfc(m.group(1)).strip(), None)
    return list(seen)


def split_sections(text: str, level: int) -> list[tuple[str, str]]:
    """(헤딩, 본문) 목록. level=2 는 `## `, level=3 은 `### `."""
    marker = "#" * level
    pattern = re.compile(rf"^{marker}\s+(?P<title>.+?)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(text))
    out: list[tuple[str, str]] = []
    for idx, m in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        out.append((m.group("title").strip(), text[m.end():end]))
    return out


def classify_section(body: str, prefixes: dict[str, str]) -> str | None:
    """섹션이 어느 축인지 접두어 출현 수로 판정한다."""
    counts = {axis: len(find_values(body, prefixes[axis])) for axis in AXES}
    best = max(counts, key=lambda a: counts[a])
    return best if counts[best] > 0 else None


def parse_generic(text: str) -> dict:
    """접두어가 전혀 안 맞을 때: 헤딩별 항목만 모아 온보딩이 축을 묻게 한다."""
    groups = []
    for title, body in split_sections(text, 2) or [("(전체)", text)]:
        items: list[str] = []
        for line in body.splitlines():
            m = re.match(r"^\s*[-*]\s+(?P<value>.+?)\s*$", line)
            if not m:
                continue
            value = m.group("value").strip()
            link = re.match(r"^\[\[([^\]|]+)(?:\|[^\]]*)?\]\]$", value)
            items.append(nfc(link.group(1) if link else value).strip())
        if items:
            groups.append({"section": title, "values": items})
    return {"mode": "generic", "groups": groups,
            "note": "접두어 매칭이 0건입니다. 각 묶음이 어느 축(World/Outcome/Route/Doctrine)인지 확인이 필요합니다."}


ALLOWED_ARRAY = re.compile(r"\bconst\s+ALLOWED_(WORLD|OUTCOME|DOCTRINE|ROUTE)\s*=\s*\[(?P<body>.*?)\]\s*;", re.DOTALL)
ARRAY_ITEM = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'")
TEMPLATE_WRITE_PREFIX = re.compile(r"`\[\[([^`$\]]{1,4})\$\{")
ARRAY_AXIS = {"WORLD": "world", "OUTCOME": "outcome", "DOCTRINE": "doctrine", "ROUTE": "route"}


def is_template(text: str) -> bool:
    return bool(ALLOWED_ARRAY.search(text))


def template_prefixes(text: str, prefixes: dict[str, str]) -> dict[str, str]:
    """템플릿 코드가 노트에 쓰는 표지 글자(`[[📩 ${…}]]` 의 「📩 」) — 글자 그대로 써야 값 노트와 이어진다."""
    out = dict(prefixes)
    for m in TEMPLATE_WRITE_PREFIX.finditer(text):
        written = m.group(1)
        for axis in AXES:
            if strip_vs(written).strip() and strip_vs(written).strip() == strip_vs(prefixes[axis]).strip():
                out[axis] = written
    return out


def parse_template(text: str, prefixes: dict[str, str]) -> dict:
    """WORD 생성기 전자동 템플릿의 허용 목록 배열을 읽는다 — 값 앞에 템플릿이 쓰는 표지를 붙인다."""
    text = nfc(text)
    marks = template_prefixes(text, prefixes)
    axes: dict[str, dict] = {}
    for m in ALLOWED_ARRAY.finditer(text):
        axis = ARRAY_AXIS[m.group(1)]
        mark = marks[axis]
        values: dict[str, None] = {}
        for item in ARRAY_ITEM.finditer(m.group("body")):
            raw = nfc(item.group(1) if item.group(1) is not None else item.group(2) or "").strip()
            if not raw:
                continue
            value = raw if strip_vs(raw).startswith(strip_vs(mark).strip()) else f"{mark}{raw}"
            values.setdefault(value, None)
        if values:
            axes[axis] = {"prefix": mark, "heading": f"ALLOWED_{m.group(1)}", "values": list(values)}
    if "route" not in axes:
        route = find_values(text, prefixes["route"])
        if route:
            axes["route"] = {"prefix": prefixes["route"], "heading": "(템플릿 코드)", "values": route}
    if "route" in axes:
        axes["route"]["scalar"] = True
    if "world" in axes:
        axes["world"]["major_prefix"] = prefixes["world_major"]
        axes["world"]["groups"] = [{"major": "", "values": axes["world"]["values"]}]
        axes["world"]["major_values"] = []
    if "doctrine" in axes:
        axes["doctrine"]["groups"] = []
    missing = [a for a in AXES if a not in axes or not axes[a].get("values")]
    return {
        "mode": "prefix",
        "source_kind": "template",
        "axes": axes,
        "missing_axes": missing,
        "counts": {a: len(axes.get(a, {}).get("values", [])) for a in AXES},
        "note_template": ("WORD 템플릿에서 값을 읽었습니다(템플릿이 노트에 쓰는 표지를 붙임). 볼트에 WORD 속성값 "
                          "대시보드가 있으면 그 노트를 기준으로 다시 읽어 주세요."),
    }


def parse(text: str, prefixes: dict[str, str], doctrine_heading: str | None = None) -> dict:
    text = nfc(text)
    axes: dict[str, dict] = {}
    sections = split_sections(text, 2)

    doctrine_body = None
    if doctrine_heading:
        for title, body in sections:
            if doctrine_heading in title:
                doctrine_body = body
                break

    for title, body in sections:
        axis = classify_section(body, prefixes)
        if not axis or axis in axes:
            continue
        entry: dict = {"prefix": prefixes[axis], "heading": title}
        subsections = split_sections(body, 3)
        if axis == "world":
            entry["major_prefix"] = prefixes["world_major"]
            groups = []
            for sub_title, sub_body in subsections:
                values = find_values(sub_body, prefixes["world"])
                if values:
                    major = find_values(sub_title, prefixes["world_major"])
                    groups.append({"major": major[0] if major else sub_title, "values": values})
            entry["groups"] = groups or [{"major": title, "values": find_values(body, prefixes["world"])}]
            entry["values"] = [v for g in entry["groups"] for v in g["values"]]
            entry["major_values"] = find_values(body, prefixes["world_major"])
        elif axis == "doctrine":
            source = doctrine_body if doctrine_body is not None else body
            groups = []
            for sub_title, sub_body in split_sections(source, 3):
                values = find_values(sub_body, prefixes["doctrine"])
                if values:
                    groups.append({"section": sub_title, "values": values})
            entry["groups"] = groups
            entry["values"] = [v for g in groups for v in g["values"]] or find_values(source, prefixes["doctrine"])
        else:
            entry["values"] = find_values(body, prefixes[axis])
            if axis == "route":
                entry["scalar"] = True
        axes[axis] = entry

    missing = [a for a in AXES if a not in axes or not axes[a].get("values")]
    return {
        "mode": "prefix",
        "source_kind": "dashboard",
        "axes": axes,
        "missing_axes": missing,
        "counts": {a: len(axes.get(a, {}).get("values", [])) for a in AXES},
    }


SERMON_WORDS = ("설교", "말씀", "주일", "예배", "기도회", "강해", "sermon", "목양", "사역")
FRAGMENT_WORDS = ("조각", "영감", "메모", "묵상")
DONE_WORDS = ("완료", "완성", "마침", "종료", "done")
INPUT_WORDS = ("입력", "수집", "인박스", "inbox", "input")

# WORD 생성기가 만드는 두 파일에 D축 이름이 들어 있다.
#   대시보드: "## ✝️ D — Doctrine (신학 분류)" / "## 🧭 D — Discipline (주제 분류)"
#   템플릿  : "//  W: World · O: Outcome · R: Route · D: Discipline"  ·  "D(Discipline)"
D_HEADING = re.compile(r"^#{1,3}\s*\S*\s*D\s*[—–-]\s*(Doctrine|Discipline)\b\s*(?:\(([^)]{1,20})\))?",
                       re.MULTILINE | re.IGNORECASE)
D_INLINE = re.compile(r"\bD\s*(?::|\()\s*(Doctrine|Discipline)\b", re.IGNORECASE)
D_LABEL_DEFAULT = {"Doctrine": "신학 분류", "Discipline": "주제 분류"}


def detect_d_axis(text: str) -> dict:
    """분류표가 D 를 Doctrine(신학·신앙)으로 쓰는지 Discipline(주제·학습·연구)으로 쓰는지 읽는다.

    목회자·크리스천 분류표는 Doctrine, 일반·학생·연구자 분류표는 Discipline 이다(WORD 생성기 갈래).
    못 찾으면 d_axis 가 빈 문자열 — 온보딩이 한 번 여쭙는다.
    """
    text = nfc(text)
    m = D_HEADING.search(text)
    if m:
        word = m.group(1).capitalize()
        label = (m.group(2) or "").strip() or D_LABEL_DEFAULT[word]
        return {"d_axis": word, "d_label": label, "evidence": m.group(0).strip()[:80]}
    m = D_INLINE.search(text)
    if m:
        word = m.group(1).capitalize()
        return {"d_axis": word, "d_label": D_LABEL_DEFAULT[word], "evidence": m.group(0).strip()[:80]}
    return {"d_axis": "", "d_label": "", "evidence": "",
            "ask": "분류표의 D축은 신학(Doctrine)인가요, 주제·학습(Discipline)인가요?"}


def has_word(value: str, words: tuple[str, ...]) -> bool:
    low = value.lower()
    return any(word.lower() in low for word in words)


def sermon_subset(parsed: dict) -> dict:
    """설교 임포트에 실제로 쓰이는 값만 골라낸다.

    설교 한 편을 넣는 데 목사님 분류 체계 전부가 필요하지는 않다. World 는 설교·사역
    성격의 값, Outcome 은 설교 값 하나, Route 는 '완료' 하나면 된다. Doctrine 만은
    좁히지 않는다 — 신학 주제는 설교마다 달라 목사님 목록 전체가 후보다.
    """
    axes = parsed.get("axes", {})
    world = axes.get("world", {}) or {}
    world_values = list(world.get("values") or [])

    picked: list[str] = []
    why: list[str] = []
    for group in world.get("groups") or []:
        major = str(group.get("major") or "")
        if has_word(major, SERMON_WORDS):
            for value in group.get("values") or []:
                if value not in picked:
                    picked.append(value)
            why.append(f"'{major}' 묶음 전체")
    for value in world_values:
        if has_word(value, SERMON_WORDS) and value not in picked:
            picked.append(value)
            why.append(f"'{value}' — 이름에 설교 관련 단어")

    fragment_candidate = next((v for v in world_values if has_word(v, FRAGMENT_WORDS)), "")
    sermon_world = [v for v in picked if v != fragment_candidate]

    outcome_values = list((axes.get("outcome", {}) or {}).get("values") or [])
    outcome_hits = [v for v in outcome_values if has_word(v, ("설교",))]

    route_values = list((axes.get("route", {}) or {}).get("values") or [])
    route_hits = [v for v in route_values if has_word(v, DONE_WORDS)]

    doctrine_values = list((axes.get("doctrine", {}) or {}).get("values") or [])

    asks: list[str] = []
    subset: dict = {
        "world": {
            "values": sermon_world,
            "why": why,
            "fragment_candidate": fragment_candidate,
            "all_count": len(world_values),
        },
        "outcome": {
            "values": outcome_values,
            "recommended": outcome_hits[0] if outcome_hits else "",
        },
        "route": {
            "values": route_values,
            "recommended": route_hits[0] if route_hits else "",
            "scalar": True,
        },
        "doctrine": {
            "count": len(doctrine_values),
            "note": "신학 주제는 설교마다 달라 좁히지 않습니다 — 분류표 목록 전체를 후보로 둡니다.",
        },
    }

    if not sermon_world:
        asks.append(f"설교에 쓸 분류(World) 값을 찾지 못했습니다. 전체 {len(world_values)}개 중에서 "
                    "설교에 붙이실 값을 골라 주세요.")
    if not fragment_candidate:
        asks.append("설교 조각에 붙일 값(조각·영감 성격)을 찾지 못했습니다. 하나 골라 주시거나 "
                    "비워 두셔도 됩니다.")
    if subset["route"]["recommended"]:
        asks.append(f"설교는 이미 설교하신 완성 원고라, 진행 단계는 '{subset['route']['recommended']}' 로 "
                    "넣겠습니다. 괜찮으신가요?")
    elif route_values:
        asks.append(f"진행 단계(Route) 중 어느 값을 쓸까요? ({' · '.join(route_values[:6])})")
    if subset["outcome"]["recommended"]:
        asks.append(f"활용 목적(Outcome)은 '{subset['outcome']['recommended']}' 로 넣겠습니다. 맞습니까?")
    subset["ask"] = asks
    return subset


def material_subset(parsed: dict) -> dict:
    """자료 정리에 쓰는 값 — 자료는 무엇이든 될 수 있어 World·Outcome·D 는 좁히지 않는다.

    Route 만 「입력」 성격 값을 권한다 — 밖에서 새로 들여온 자료이기 때문이다.
    """
    axes = parsed.get("axes", {})
    world_values = list((axes.get("world", {}) or {}).get("values") or [])
    route_values = list((axes.get("route", {}) or {}).get("values") or [])
    route_hits = [v for v in route_values if has_word(v, INPUT_WORDS)]
    asks: list[str] = []
    if route_hits:
        asks.append(f"밖에서 들여온 자료라 진행 단계는 '{route_hits[0]}' 로 넣겠습니다. 괜찮으신가요?")
    elif route_values:
        asks.append(f"자료의 진행 단계(Route)는 어느 값을 쓸까요? ({' · '.join(route_values[:6])})")
    return {
        "world": {"count": len(world_values),
                  "note": "자료 조각의 World 는 조각 내용에 맞는 값을 전체 목록에서 하나 고릅니다."},
        "route": {"values": route_values, "recommended": route_hits[0] if route_hits else "", "scalar": True},
        "ask": asks,
    }


LECTURE_WORDS = ("강의",)
LECTURE_FRAGMENT_WORDS = ("강의 조각", "강의조각")


def lecture_subset(parsed: dict) -> dict:
    """강의 정리에 쓰는 추천 — 값은 분류표 글자 그대로, 맞는 값이 없으면 비운다(지어내지 않는다).

    Route    「완료」 성격 값(이미 한 강의) — 설정 lectures.route 의 기본값. 준비 중인 강의안은 편마다 「작업」.
    Outcome  「강의」 낱말이 든 값 — 설정 lectures.outcome(고정).
    World    「강의 조각」이 든 값 — 강의 조각의 World(설정 lectures.fragment_world).
    """
    axes = parsed.get("axes", {})
    world_values = list((axes.get("world", {}) or {}).get("values") or [])
    outcome_values = list((axes.get("outcome", {}) or {}).get("values") or [])
    route_values = list((axes.get("route", {}) or {}).get("values") or [])
    route_hits = [v for v in route_values if has_word(v, DONE_WORDS)]
    # 「강의」 그 낱말인 값(🏷️ 강의)을 먼저 — 「강의 수강」 같은 값보다 앞에 둔다.
    outcome_hits = sorted((v for v in outcome_values if has_word(v, LECTURE_WORDS)),
                          key=lambda v: value_key(v) != "강의")
    fragment_hits = [v for v in world_values if has_word(v, LECTURE_FRAGMENT_WORDS)]
    asks: list[str] = []
    if route_hits:
        asks.append(f"이미 하신 강의안이라 진행 단계는 '{route_hits[0]}' 를 기본으로 넣겠습니다"
                    "(준비 중인 강의안은 그 편만 「작업」 성격 값으로). 괜찮으신가요?")
    elif route_values:
        asks.append(f"강의안의 진행 단계(Route)는 어느 값을 기본으로 쓸까요? ({' · '.join(route_values[:6])})")
    if outcome_hits:
        asks.append(f"활용 목적(Outcome)은 '{outcome_hits[0]}' 로 넣겠습니다. 맞습니까?")
    elif outcome_values:
        asks.append("분류표에 「강의」 목적 값이 없습니다 — 가장 가까운 값을 고르시거나, 비워 두면 강의마다 분석이 고릅니다.")
    if fragment_hits:
        asks.append(f"강의 조각의 분류(World)는 '{fragment_hits[0]}' 로 넣겠습니다. 맞습니까?")
    return {
        "world": {"count": len(world_values), "fragment_recommended": fragment_hits[0] if fragment_hits else "",
                  "note": "강의 조각의 World — 추천 값이 없으면 조각 내용에 맞는 값을 전체 목록에서 하나 고릅니다."},
        "outcome": {"values": outcome_values, "recommended": outcome_hits[0] if outcome_hits else ""},
        "route": {"values": route_values, "recommended": route_hits[0] if route_hits else "", "scalar": True},
        "ask": asks,
    }


# 값 앞 표지 이모지 세기 — 한 묶음으로 보는 것: ZWJ 로 이은 이모지(가족 등) · 국기(지역 글자 둘) · 피부색 ·
# 변이 선택자 · 키캡. 보이지 않는 글자를 소스에 넣지 않으려고 코드값으로 적는다.
ZWJ = 0x200D
ATTACH = {0xFE0E, 0xFE0F, 0x20E3}
DOUBLE_MARKER_NOTE = ("분류표에 이모지가 두 번 붙은 값이 {count}개 있습니다 — 예) 「{example}」. WORD 생성기 입력칸에 "
                      "이모지를 함께 적으면 생성기가 붙이는 이모지와 겹쳐 이렇게 됩니다. 노트에는 값 노트와 이어지도록 "
                      "분류표 글자 그대로 넣습니다(깨진 것이 아닙니다). 이모지를 하나로 맞추시려면 WORD 생성기에서 "
                      "입력칸의 이모지를 지우고 다시 받으세요.")


def _attaches(cp: int) -> bool:
    return cp in ATTACH or 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F


def _regional(cp: int) -> bool:
    return 0x1F1E6 <= cp <= 0x1F1FF


def leading_marks(value: object) -> list[str]:
    """값 앞의 표지 이모지 — 「🏷️ 📜 설교」 → 두 개. 낱말 글자(한글·숫자·영문)나 다른 기호에서 멈춘다."""
    text = nfc(str(value or ""))
    marks: list[str] = []
    join = False
    for idx, ch in enumerate(text):
        cp = ord(ch)
        if ch.isspace():
            join = False
            continue
        if cp == ZWJ or _attaches(cp):
            if marks:
                marks[-1] += ch
                join = join or cp == ZWJ
            continue
        nxt = ord(text[idx + 1]) if idx + 1 < len(text) else 0
        emoji = (unicodedata.category(ch) == "So" or _regional(cp)
                 or (nxt in ATTACH and (not ch.isalnum() or ch in "0123456789")))
        if not emoji:
            break
        if join and marks:
            marks[-1] += ch
        elif _regional(cp) and marks and len(marks[-1]) == 1 and _regional(ord(marks[-1])):
            marks[-1] += ch  # 국기 — 지역 글자 둘이 한 국기
        else:
            marks.append(ch)
        join = False
    return marks


def double_markers(parsed: dict) -> dict:
    """값 앞에 표지 이모지가 두 개 이상 붙은 값(「🏷️ 📜 설교」) — 찾아서 알리기만 하고 값은 그대로 쓴다.

    값 노트·대시보드 링크가 그 글자 그대로라, 스킬이 이모지를 하나 떼면 노트의 분류가 값 노트와 끊긴다.
    """
    found = [{"axis": axis, "value": value}
             for axis in AXES
             for value in ((parsed.get("axes") or {}).get(axis) or {}).get("values") or []
             if len(leading_marks(value)) >= 2]
    if not found:
        return {}
    return {"count": len(found), "values": found[:10],
            "note": DOUBLE_MARKER_NOTE.format(count=len(found), example=found[0]["value"])}


def _respell(value: str, allowed: list[str]) -> str | None:
    """설정에 적힌 값을 분류표의 글자 그대로 — 표지가 빠졌거나 변이 선택자가 다르면 바로잡는다."""
    if value in allowed:
        return value
    same = [v for v in allowed if value_key(v) == value_key(value)]
    return same[0] if len(same) == 1 else None


def fill_config(config_path: Path, parsed: dict, note_path: Path, d_info: dict, approve: bool) -> dict:
    """분류표의 값 전체를 글자 그대로 설정의 허용 목록에 넣는다(미리보기 → --approve WRITE).

    설교용으로 좁힌 목록·표지 없는 값(1.8.1 설정)도 여기서 대시보드 전체로 바로잡는다. 설정에서
    값을 가리키는 곳(구분별 World · 조각 World · 자료 Route · 강의 조각 World·Route·Outcome)도 같은 글자로 맞춘다.
    """
    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"error": f"설정 파일이 없습니다: {config_path} — 설정을 먼저 저장한 뒤 다시 실행합니다"}
    except ValueError as exc:
        return {"error": f"설정 파일을 읽지 못했습니다: {exc}"}
    if parsed.get("mode") != "prefix":
        return {"error": "분류표에서 축을 읽지 못했습니다 — --explain 으로 찾는 모양을 안내합니다"}
    axes = parsed.get("axes") or {}
    cls = cfg.setdefault("classification", {})
    lists = {axis: list((axes.get(axis) or {}).get("values") or []) for axis in AXES}

    changes: dict[str, dict] = {}
    for axis in AXES:
        key = f"{axis}_values"
        old = [str(v) for v in cls.get(key) or []]
        new = lists[axis]
        if not new:
            changes[axis] = {"before": len(old), "after": len(old), "kept": True,
                             "note": "분류표에 이 축이 없어 지금 설정 값을 그대로 둡니다"}
            continue
        new_keys = {value_key(v) for v in new}
        old_keys = {value_key(o) for o in old}
        respelled = [(o, _respell(o, new)) for o in old if o not in new and value_key(o) in new_keys]
        outside = [o for o in old if value_key(o) not in new_keys]
        changes[axis] = {
            "before": len(old), "after": len(new), "same": old == new,
            "added": sum(1 for v in new if value_key(v) not in old_keys),
            "respelled": len(respelled),
            "respelled_examples": [f"{o} → {n}" for o, n in respelled if n][:3],
            "outside_dashboard": outside[:10], "outside_count": len(outside),
        }

    refs: list[dict] = []

    def fix_ref(field: str, value: object, axis: str) -> object:
        text = str(value or "").strip()
        if not text or not lists[axis]:
            return value
        fixed = _respell(text, lists[axis])
        if fixed is None:
            refs.append({"field": field, "value": text, "status": "not_found",
                         "note": f"설정의 「{text}」가 분류표에 없습니다 — 분류표 값 중에서 다시 고릅니다"})
            return value
        if fixed != text:
            refs.append({"field": field, "before": text, "after": fixed, "status": "respelled"})
        return fixed

    planned = json.loads(json.dumps(cfg))  # 고칠 모양을 미리 만든다(승인 전에는 쓰지 않는다)
    pcls = planned.setdefault("classification", {})
    for axis in AXES:
        if lists[axis]:
            pcls[f"{axis}_values"] = lists[axis]
    pcls["use_word"] = True
    pcls["route_scalar"] = True
    pcls["single_world"] = True
    pcls["wrap_values_in_wikilink"] = True
    pcls["fragment_word"] = pcls.get("fragment_word") or "full"
    pcls["preset"] = ""
    vault = str((planned.get("vault") or {}).get("path") or "").strip()
    try:
        source_note = str(note_path.expanduser().resolve().relative_to(Path(vault).expanduser().resolve())) \
            if vault else str(note_path)
    except ValueError:
        source_note = str(note_path)
    pcls["source_note"] = source_note.replace("\\", "/")
    if d_info.get("d_axis"):
        pcls["d_axis"] = d_info["d_axis"]
        pcls["d_label"] = d_info.get("d_label") or pcls.get("d_label", "")
    pcls["fragment_world"] = fix_ref("classification.fragment_world", pcls.get("fragment_world"), "world")
    kinds = planned.get("sermon_kinds") or {}
    for kind, value in list((kinds.get("world_by_kind") or {}).items()):
        kinds["world_by_kind"][kind] = fix_ref(f"sermon_kinds.world_by_kind.{kind}", value, "world")
    materials = planned.get("materials") or {}
    if materials:
        materials["fragment_world"] = fix_ref("materials.fragment_world", materials.get("fragment_world"), "world")
        materials["route"] = fix_ref("materials.route", materials.get("route"), "route")
    lectures = planned.get("lectures") or {}
    for key, axis in (("fragment_world", "world"), ("route", "route"), ("outcome", "outcome")):
        if key in lectures:  # 강의 정리 설정이 있을 때만 — 없는 칸을 새로 만들지 않는다
            lectures[key] = fix_ref(f"lectures.{key}", lectures.get(key), axis)

    counts = " · ".join(f"{label} {len(lists[a]) if lists[a] else changes[a]['before']}"
                        for a, label in (("world", "World"), ("outcome", "Outcome"),
                                         ("route", "Route"), ("doctrine", "D")))
    before = " · ".join(f"{label} {changes[a]['before']}"
                        for a, label in (("world", "World"), ("outcome", "Outcome"),
                                         ("route", "Route"), ("doctrine", "D")))
    unchanged = all(changes[a].get("same") or changes[a].get("kept") for a in AXES) and \
        cls.get("source_note") == pcls["source_note"] and not any(r["status"] == "respelled" for r in refs)
    report: dict = {
        "config": str(config_path),
        "source_note": pcls["source_note"],
        "status": "unchanged" if unchanged else ("written" if approve else "preview"),
        "summary": (f"분류표 「{note_path.stem}」 전체를 글자 그대로 씁니다 — {counts}"
                    + ("" if unchanged else f" (지금 설정: {before})")),
        "changes": changes,
        "refs": refs,
        "d_axis": pcls.get("d_axis", ""),
        "d_label": pcls.get("d_label", ""),
    }
    if any(r["status"] == "not_found" for r in refs):
        report["ask"] = [r["note"] for r in refs if r["status"] == "not_found"]
    if approve and not unchanged:
        tmp = config_path.with_name(config_path.name + ".tmp")
        tmp.write_text(json.dumps(planned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, config_path)
    elif not approve and not unchanged:
        report["next"] = "보여 드리고 승인받은 뒤 같은 명령에 --approve WRITE 를 붙여 설정에 넣습니다"
    return report


def _bare(value: object) -> str:
    """「📩 101 조직신학」 → 「101 조직신학」 — 짧은 목록용(저장할 때 스크립트가 표지를 되돌린다)."""
    return re.sub(r"^[^\w]+", "", strip_vs(nfc(str(value)))).strip()


def compact_lists(note_path: Path, cls: dict | None = None) -> str:
    """분류할 때 볼 허용 목록을 몇 줄로 — 대시보드의 묶음(대분류 > 소분류 · D 절)을 그대로 보여 고르기 쉽게.

    값 앞의 표지는 빼고 보인다(토큰 절약). 모델이 표지 없이 적어도 build_notes 가 허용 목록(대시보드 글자)으로
    되돌려 저장하므로 링크는 대시보드·값 노트와 같다.
    """
    text = Path(note_path).read_text(encoding="utf-8", errors="ignore")
    prefixes = dict(DEFAULT_PREFIXES)
    parsed = parse_template(text, prefixes) if is_template(text) else parse(text, prefixes)
    axes = parsed.get("axes") or {}
    cls = cls or {}
    found_d = detect_d_axis(text)
    d_axis = cls.get("d_axis") or found_d.get("d_axis") or "Doctrine"
    d_label = cls.get("d_label") or found_d.get("d_label") or ""
    lines: list[str] = []
    world = axes.get("world") or {}
    groups = [g for g in world.get("groups") or [] if g.get("values")]
    if groups and any(str(g.get("major") or "").strip() for g in groups):
        parts = [f"{_bare(g['major'])} > {' · '.join(_bare(v) for v in g['values'])}" for g in groups]
        lines.append("World(1개 — 대분류 > 소분류 가운데 소분류 하나): " + " | ".join(parts))
    else:
        lines.append("World(1개): " + " · ".join(_bare(v) for v in world.get("values") or []))
    lines.append("Outcome(1개): " + " · ".join(_bare(v) for v in (axes.get("outcome") or {}).get("values") or []))
    lines.append("Route(1개): " + " · ".join(_bare(v) for v in (axes.get("route") or {}).get("values") or []))
    doctrine = axes.get("doctrine") or {}
    dgroups = [g for g in doctrine.get("groups") or [] if g.get("values")]
    head = f"D({d_axis} — {d_label}, 3~6개 또는 빈 배열)"
    if dgroups:
        lines.append(head + ": " + " | ".join(
            f"{g['section']}: {' · '.join(_bare(v) for v in g['values'])}" for g in dgroups))
    else:
        lines.append(head + ": " + " · ".join(_bare(v) for v in doctrine.get("values") or []))
    lines.append("(값은 이 목록의 글자 그대로 — 앞 표지 📩·🏷️·📝·🔖 는 적지 않아도 저장할 때 대시보드 글자로 붙는다)")
    return "\n".join(lines)


def brief(result: dict) -> dict:
    """화면·대화에 남길 출력을 짧게 — 축마다 값 목록 대신 개수(묶음은 이름과 개수)."""
    out = json.loads(json.dumps(result))
    for entry in (out.get("axes") or {}).values():
        values = entry.pop("values", None)
        if isinstance(values, list):
            entry["count"] = len(values)
        entry.pop("major_values", None)
        if isinstance(entry.get("groups"), list):
            entry["groups"] = [{"name": str(g.get("major") or g.get("section") or ""),
                                "count": len(g.get("values") or [])} for g in entry["groups"]]
    return out


EXPLAIN = """스킬이 분류 노트에서 찾는 모양

    World 소분류   [[📩 201 청소년부 설교]]     (접두어 "📩 ")
    World 대분류   [[📖 200 설교 & 사역]]       (접두어 "📖 ")
    Outcome        [[🏷️ 설교]]                  (접두어 "🏷️ ")
    Route          [[📝완료]]                   (접두어 "📝")
    Doctrine       [[🔖칭의]]                   (접두어 "🔖")

- 축은 헤딩 제목이 아니라 그 묶음에서 가장 많이 나온 접두어로 판정합니다.
- `## 제목` 아래 `### 소제목` 이 있으면 묶음으로 함께 기록합니다.
- 접두어가 다르면:  --prefix world=🌍 --prefix doctrine=✝
- 접두어를 아예 쓰지 않으시면:  --generic
"""


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("note", nargs="?", help="분류 정리 노트 경로")
    parser.add_argument("--prefix", action="append", default=[], metavar="AXIS=값",
                        help="접두어 오버라이드 (world/world_major/outcome/route/doctrine)")
    parser.add_argument("--doctrine-heading", default=None,
                        help="Doctrine 섹션 제목의 일부 (기본: 접두어로 자동 판정)")
    parser.add_argument("--generic", action="store_true", help="접두어 없이 헤딩·목록만 수집")
    parser.add_argument("--sermon-only", action="store_true",
                        help="설교 임포트에 쓰이는 부분집합(설교 World·Outcome·Route 추천)을 함께 계산")
    parser.add_argument("--material", action="store_true",
                        help="자료 정리에 쓰이는 추천(Route 「입력」)을 함께 계산")
    parser.add_argument("--lecture", action="store_true",
                        help="강의 정리에 쓰이는 추천(Route 「완료」 · Outcome 「강의」 · 조각 World 「강의 조각」)을 함께 계산")
    parser.add_argument("--explain", action="store_true", help="파싱 계약을 출력")
    parser.add_argument("--fill-config", default="", metavar="CONFIG",
                        help="분류표 값 전체를 글자 그대로 설정 허용 목록에 넣는다(기본은 미리보기)")
    parser.add_argument("--approve", default="", help="--fill-config 를 실제로 쓰려면 WRITE")
    parser.add_argument("--brief", action="store_true",
                        help="값 목록 대신 개수만(추천·D축·개수는 그대로) — 대화에 남는 출력을 줄인다")
    parser.add_argument("--compact", action="store_true",
                        help="분류할 때 볼 허용 목록을 몇 줄 글로(대분류 > 소분류 · D 절, 표지 없이)")
    args = parser.parse_args(argv[1:])

    if args.explain:
        print(EXPLAIN)
        return 0
    if not args.note:
        parser.error("노트 경로가 필요합니다 (계약을 보려면 --explain)")

    prefixes = dict(DEFAULT_PREFIXES)
    for item in args.prefix:
        if "=" not in item:
            parser.error(f"--prefix 형식은 AXIS=값 입니다: {item}")
        key, value = item.split("=", 1)
        if key not in prefixes:
            parser.error(f"알 수 없는 축: {key} (가능: {', '.join(prefixes)})")
        prefixes[key] = value

    path = Path(args.note).expanduser()
    if not path.is_file():
        print(json.dumps({"error": f"노트를 찾을 수 없습니다: {path}"}, ensure_ascii=False))
        return 1
    text = path.read_text(encoding="utf-8", errors="ignore")
    if args.compact:
        print(compact_lists(path))
        return 0

    if args.generic:
        result = parse_generic(text)
    elif is_template(text):
        # WORD 생성기 전자동 템플릿 — 허용 목록 배열에서 읽는다(키 줄은 읽지도 출력하지도 않는다).
        result = parse_template(text, prefixes)
    else:
        result = parse(text, prefixes, args.doctrine_heading)
    if has_secret(text):
        result["has_secret"] = True
        result["secret_note"] = ("이 노트에는 API 키 같은 비밀 값이 들어 있습니다 — 화면에 열거나 출력하지 않습니다"
                                 "(cat·head·Read 금지). 분류값은 이 스크립트 출력만 씁니다.")
    if not args.generic and len(result["missing_axes"]) == len(AXES):
        result = parse_generic(text)
        result["note"] = "접두어 매칭이 0건이라 일반 모드로 다시 읽었습니다. " + result.get("note", "")
    doubled = double_markers(result) if result.get("mode") == "prefix" else {}
    if doubled:
        result["double_marker"] = doubled
    if args.sermon_only:
        if result.get("mode") == "generic":
            result["sermon_subset"] = {"ask": ["묶음이 어느 축인지 먼저 확인해야 설교용 값을 고를 수 있습니다."]}
        else:
            result["sermon_subset"] = sermon_subset(result)
    if args.material and result.get("mode") != "generic":
        result["material_subset"] = material_subset(result)
    if args.lecture and result.get("mode") != "generic":
        result["lecture_subset"] = lecture_subset(result)
    # D축(Doctrine/Discipline) — 같은 폴더의 WORD 템플릿·대시보드 어느 쪽에 적혀 있어도 읽는다.
    d_info = detect_d_axis(text)
    if not d_info["d_axis"]:
        for sibling in sorted(path.parent.glob("*.md"))[:40]:
            if sibling == path or "WORD" not in sibling.name.upper():
                continue
            found = detect_d_axis(sibling.read_text(encoding="utf-8", errors="ignore"))
            if found["d_axis"]:
                d_info = {**found, "evidence_note": sibling.name}
                break
    result["d_axis"] = d_info
    result["source_note"] = path.name
    if args.fill_config:
        report = fill_config(Path(args.fill_config).expanduser(), result, path, d_info,
                             approve=(args.approve == "WRITE"))
        report["counts"] = result.get("counts", {})
        report["source_kind"] = result.get("source_kind", "")
        if result.get("note_template"):
            report["note_template"] = result["note_template"]
        if report.get("status") == "unchanged":
            # 바뀔 것이 없으면 한 줄 — 정리할 때마다 도는 확인이라 짧게
            report = {"status": "unchanged", "summary": report["summary"], "source_note": report["source_note"]}
        if doubled:
            report["double_marker"] = doubled  # 이모지 두 번 — 값은 그대로, 알리기만
        print(json.dumps({"fill_config": report}, ensure_ascii=False, indent=2))
        return 1 if report.get("error") else 0
    print(json.dumps(brief(result) if args.brief else result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
