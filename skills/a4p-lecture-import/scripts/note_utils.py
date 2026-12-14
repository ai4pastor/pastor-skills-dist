#!/usr/bin/env python3
"""Utility helpers for pastor-sermon-import note generation.

Normalization rule (one place, three cases):
- reading  -> nfc() only
- comparing -> compare_key() (NFC + variation selector removed + wikilink stripped)
- writing  -> the value exactly as the pastor stored it

Emoji values such as "🏷️ 설교" carry an optional U+FE0F variation selector, and
macOS hands back decomposed (NFD) Hangul from the filesystem. Comparing raw
strings therefore fails on values the pastor copied out of their own vault, so
every allow-list check must go through compare_key().
"""
from __future__ import annotations

from pathlib import Path
import re
import unicodedata
from typing import Iterable

# Obsidian 금지 문자 + wikilink 안에서 의미를 갖는 문자들.
# '#'(헤딩) '^'(블록 참조) '[' ']'(링크 경계)가 파일명에 남으면
# `[[제목 #1]]` 이 헤딩 참조로 해석돼 역방향 링크가 조용히 깨진다.
FORBIDDEN_FILENAME_CHARS = set(':?/\\*<>|"#^[]')
VARIATION_SELECTOR = "️"

# Nouns that signal a label-shaped title ("계시의 필요성") rather than a claim
# ("유한한 인간에게 계시는 필수다").
LABEL_TAILS = (
    "필요성", "중요성", "차이", "이해", "의미", "개요", "태도",
    "방법", "이유", "과정", "특징", "원리", "정의", "개념", "역할",
)
# Korean sentence-final endings that indicate a proposition.
CLAIM_TAILS = ("다", "라", "까", "요", "자", "냐", "오", "죠", "군", "네")

TITLE_LIMITS = {"argument": (10, 20), "illustration": (15, 25), "practice": (15, 25)}
# 강의 조각의 실습·도구 표지(🛠️) — 소스에 보이지 않는 글자(U+FE0F)를 넣지 않으려고 코드값으로 적는다.
PRACTICE_BASE = chr(0x1F6E0)
PRACTICE_MARK = PRACTICE_BASE + chr(0xFE0F)


def nfc(value: str) -> str:
    """Normalize to NFC. Use when reading any external string."""
    return unicodedata.normalize("NFC", value or "")


# 설교가 아닌데 설교 파일처럼 보이는 것들.
GOOGLE_STUB_SUFFIXES = {".gdoc", ".gsheet", ".gslides", ".gdraw", ".gform"}


def sidecar_reason(path: Path) -> str:
    """설교로 다루면 안 되는 파일이면 그 이유를, 아니면 빈 문자열.

    워드는 문서를 열어 둔 동안 "~$설교.docx" 를 남기고, macOS 는 "._이름" 리소스
    포크를 떨어뜨린다. 구글 드라이브의 ".gdoc" 은 실제 문서가 아니라 링크 한 줄이고,
    클라우드 동기화 폴더에는 아직 내려오지 않은 0바이트 자리표시자가 있다.
    넷 다 그냥 두면 빈 설교 노트가 된다.
    """
    name = path.name
    if name.startswith("~$"):
        return "lock_file"
    if name.startswith("._"):
        return "mac_metadata"
    if name.startswith("."):
        return "hidden"
    if path.suffix.lower() in GOOGLE_STUB_SUFFIXES:
        return "google_stub"
    try:
        if path.is_file() and path.stat().st_size == 0:
            return "empty_or_cloud_placeholder"
    except OSError:
        return "unreadable"
    return ""


def is_sidecar(path: Path) -> bool:
    """Word lock files, macOS metadata, and cloud stubs are not sermons."""
    return bool(sidecar_reason(path))


def strip_vs(value: str) -> str:
    """Drop the emoji variation selector so 🏷️ and 🏷 compare equal."""
    return (value or "").replace(VARIATION_SELECTOR, "")


def strip_wikilink(value: str) -> str:
    """Unwrap [[target]] or [[target|alias]] to its target."""
    text = (value or "").strip()
    if text.startswith("[[") and text.endswith("]]"):
        text = text[2:-2]
        if "|" in text:
            text = text.split("|", 1)[0]
    return text.strip()


def compare_key(value: str) -> str:
    """Canonical form for allow-list checks and duplicate detection."""
    return strip_vs(nfc(strip_wikilink(str(value)))).strip()


def value_key(value: str) -> str:
    """분류값을 앞의 이모지 표지 없이 비교하는 열쇠.

    「📩 203 대예배 설교」·「203 대예배 설교」 → 「203 대예배 설교」, 「🔖믿음」·「믿음」 → 「믿음」.
    모델이 표지를 빼먹고 값을 줘도 대시보드의 글자(표지 포함)로 되돌려 저장하기 위한 것 —
    표지가 빠진 링크는 대시보드·값 노트와 이어지지 않는다.
    """
    return re.sub(r"^[^\w]+", "", compare_key(value)).strip()


# 분류표·템플릿 노트 안의 비밀 값(WORD 생성기 전자동 템플릿에는 OpenAI 키가 들어 있다).
# 찾기만 하고 값은 어디에도 출력하지 않는다.
SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)\b(?:[A-Z0-9_]*API_?KEY|api[_-]?key|secret|access[_-]?token)\b\s*[:=]\s*[\"'`][^\"'`\s]{12,}[\"'`]"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-\.]{24,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"),
)


def has_secret(text: str) -> bool:
    """API 키 같은 비밀 값이 들어 있는가 — 들어 있으면 그 노트는 화면에 열지 않는다."""
    return any(p.search(text or "") for p in SECRET_PATTERNS)


def collapse_separators(name: str) -> str:
    """Collapse separator runs left by empty pattern placeholders.

    "260101__제목" -> "260101_제목", "_최종_" -> "최종"
    """
    text = re.sub(r"_{2,}", "_", name or "")
    text = re.sub(r"\s*_\s*", "_", text)
    return text.strip("_- ")


def sanitize_title(value: str, fallback: str = "untitled") -> str:
    text = nfc(value).strip()
    text = re.sub(r"\s+", " ", text)
    for ch in FORBIDDEN_FILENAME_CHARS:
        text = text.replace(ch, " ")
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text or fallback


def strip_markdown_link(value: str) -> str:
    """Backwards-compatible alias for strip_wikilink()."""
    return strip_wikilink(value)


def is_practice_title(title: str) -> bool:
    """강의 조각의 실습·도구 제목(🛠️ 로 시작)인가 — 변이 선택자(U+FE0F)는 있어도 없어도 같다."""
    return strip_vs(nfc(title)).strip().startswith(PRACTICE_BASE)


def practice_title_ok(title: str) -> bool:
    """「🛠️ {도구·실습 이름} - {핵심}」 꼴인가 — 표지 뒤 띄어쓰기와 ` - ` 둘 다 있어야 한다."""
    return re.match(rf"^{PRACTICE_BASE} .+ - .+$", strip_vs(nfc(title)).strip()) is not None


def title_kind(title: str, kind: str = "argument", mode: str = "sermon") -> str:
    """제목 모양을 볼 종류 — 제목 표지가 먼저: 💡 → illustration · 🛠️ → practice(강의 갈래만) · 그다음 kind.

    practice(🛠️ 실습·도구)는 강의 갈래에만 있다 — 설교·자료 갈래에서는 지금까지처럼 주장 조각으로 본다.
    """
    text = nfc(title).strip()
    if text.startswith("💡"):
        return "illustration"
    if mode == "lecture" and is_practice_title(text):
        return "practice"
    kind = str(kind or "argument")
    if kind == "practice" and mode != "lecture":
        return "argument"
    return kind


def check_title_style(title: str, kind: str = "argument") -> list[str]:
    """Return style warnings for a fragment title. Never rejects — only warns.

    Rejecting a title would drop that fragment's sermon content, so the caller
    reports these to the pastor and keeps the fragment.
    kind="practice"(강의 조각 🛠️ 실습·도구)는 예화처럼 「표지 이름 - 핵심」 꼴을 본다 — 강의 갈래에서만 이 kind 로 부른다.
    """
    warnings: list[str] = []
    text = nfc(title).strip()
    if not text:
        return ["제목이 비어 있음"]

    if kind == "practice":
        low, high = TITLE_LIMITS["practice"]
        bare = strip_vs(text)
        body = bare[1:].strip() if bare.startswith(PRACTICE_BASE) else text
        if not low <= len(body) <= high:
            warnings.append(f"제목 '{text}': 실습·도구 제목 권장 길이 {low}~{high}자, 현재 {len(body)}자")
        if not bare.startswith(PRACTICE_BASE + " "):
            warnings.append(f"제목 '{text}': 실습·도구 조각은 '{PRACTICE_MARK} '로 시작해야 함")
        if " - " not in body:
            warnings.append(f"제목 '{text}': 실습·도구 제목은 '{{도구·실습 이름}} - {{핵심}}' 형식")
        return warnings

    is_illustration = kind == "illustration" or text.startswith("💡")
    low, high = TITLE_LIMITS["illustration" if is_illustration else "argument"]
    body = text[1:].strip() if text.startswith("💡") else text
    length = len(body)
    if length < low or length > high:
        label = "예화" if is_illustration else "본 메시지"
        warnings.append(f"제목 '{text}': {label} 제목 권장 길이 {low}~{high}자, 현재 {length}자")

    if is_illustration:
        if not text.startswith("💡 "):
            warnings.append(f"제목 '{text}': 예화 조각은 '💡 '로 시작해야 함")
        if " - " not in body:
            warnings.append(f"제목 '{text}': 예화 제목은 '{{비유명}} - {{핵심메시지}}' 형식")
        return warnings

    if body.endswith(LABEL_TAILS):
        warnings.append(f"제목 '{text}': 라벨형으로 보임 — 명제형 문장으로 (예: 'X는 Y다')")
    elif not (body.endswith(CLAIM_TAILS) or body.endswith(("?", "!", "."))):
        warnings.append(f"제목 '{text}': 명제형이 아님 — 문장으로 끝나야 함")
    if " " not in body and length < 8:
        warnings.append(f"제목 '{text}': 한 단어 제목 — 내용이 드러나는 문장으로")
    return warnings


def parse_bullets(md_text: str) -> tuple[str, list[str], str]:
    """Split an existing fragment note into (frontmatter, bullets, trailer).

    The frontmatter block is returned verbatim so a merge can reuse the pastor's
    existing values byte-for-byte instead of regenerating them.
    """
    text = md_text or ""
    frontmatter = ""
    rest = text
    m = re.match(r"\A(---\n.*?\n---\n)", text, re.DOTALL)
    if m:
        frontmatter = m.group(1)
        rest = text[m.end():]

    lines = rest.splitlines()
    bullets: list[str] = []
    last_bullet_index = -1
    for idx, line in enumerate(lines):
        if re.match(r"^\s*[-*]\s+", line):
            bullets.append(re.sub(r"^\s*[-*]\s+", "", line).strip())
            last_bullet_index = idx
    trailer_lines = lines[last_bullet_index + 1:] if last_bullet_index >= 0 else lines
    trailer = "\n".join(trailer_lines)
    return frontmatter, bullets, trailer


def unique_name(base: str, used: set[str], suffix: str = ".md") -> str:
    stem = sanitize_title(base)
    name = f"{stem}{suffix}"
    if name not in used:
        used.add(name)
        return name
    index = 2
    while True:
        candidate = f"{stem}_{index:02d}{suffix}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        index += 1


def ensure_relative_folder(folder: str) -> Path:
    from config_loader import escapes_vault  # 같은 스킬 폴더의 설정 계약 — 맥·윈도우 두 규칙으로 본다

    p = Path(folder)
    if escapes_vault(folder):
        if ".." in str(folder):
            raise ValueError(f"folder must not contain '..': {folder}")
        raise ValueError(f"vault-relative folder required, got absolute path: {folder}")
    return p


DATE_VALUE_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?\Z")
YAML_SPECIAL_RE = re.compile(r"""[:\[\]{}&*!|>%@#,"'\\]""")


def needs_quote(value: str) -> bool:
    """Whether a scalar has to be quoted.

    Follows the vault guideline: wikilinks are quoted, timestamps are not. Bare
    Korean tags stay bare so an imported note looks like the pastor's own notes
    rather than a machine-generated one.
    """
    if value == "":
        return True
    if DATE_VALUE_RE.match(value):
        return False
    if value != value.strip():
        return True
    if value[0] in "-?":
        return True
    return bool(YAML_SPECIAL_RE.search(value))


def yaml_quote(value: str) -> str:
    """Double-quote a scalar with YAML escaping.

    Backslashes must double before quoting — a Windows path ("C:\\Users\\…")
    written verbatim turns \\U into an invalid escape and breaks the whole
    frontmatter block in Obsidian.
    """
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def yaml_scalar(value: str) -> str:
    return yaml_quote(value) if needs_quote(value) else value


def yaml_list(key: str, values: Iterable[str], quote: bool | None = None) -> list[str]:
    rows = [f"{key}:"]
    values = list(values)
    if not values:
        rows.append("  []")
        return rows
    for value in values:
        text = str(value)
        use_quote = needs_quote(text) if quote is None else quote
        rows.append(f"  - {yaml_quote(text)}" if use_quote else f"  - {text}")
    return rows


def format_frontmatter(fields: dict[str, object]) -> str:
    lines = ["---"]
    for key, value in fields.items():
        if isinstance(value, list):
            lines.extend(yaml_list(key, [str(v) for v in value]))
        elif isinstance(value, bool):
            lines.append(f"{key}: {'true' if value else 'false'}")
        elif value is None:
            lines.append(f"{key}: null")
        else:
            lines.append(f"{key}: {yaml_scalar(str(value))}")
    lines.append("---")
    return "\n".join(lines) + "\n"
