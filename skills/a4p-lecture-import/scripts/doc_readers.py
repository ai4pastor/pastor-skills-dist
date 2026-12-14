#!/usr/bin/env python3
"""표준 라이브러리만으로 여러 문서 형식을 읽어 Markdown 비슷한 UTF-8 글로 돌려준다.

읽는 형식 — .docx .pptx .xlsx .csv .odt .epub .html/.htm .rtf .doc(맥은 textutil, 그 밖은 안내)

    from doc_readers import READERS, text_quality, fix_surrogates
    text, method = READERS[".docx"](Path("설교.docx"))

돌려주는 글의 모양
  - 제목은 `#`, 목록은 `- `(하위 목록은 두 칸 들여쓰기), 표는 GFM 파이프 표
    (칸 안의 `|` 는 `\\|`, 칸 안 줄바꿈은 공백, 첫 줄이 머리글)
  - 블록 사이에는 빈 줄 하나, 끝에 줄바꿈 하나 (읽을 글이 없으면 빈 문자열)
  - 각주·미주는 본문 자리에 [1] 표시, 맨 끝 `## 각주` 아래 `- [1] 내용`
  - 칸이 하나뿐인 표(글 상자처럼 쓰는 표)는 표 대신 안의 문단을 그대로 둔다

방식(method) 이름 — docx-stdlib · pptx-stdlib · xlsx-stdlib · csv-stdlib:<인코딩> · odt-stdlib · epub-stdlib ·
  html-stdlib:<인코딩> · rtf-striprtf · doc-textutil (이름만 .doc 인 RTF·HTML·docx 는 그 형식의 이름)

지키는 약속
  - 원본 파일은 읽기만 한다(옮기기·고치기·지우기 없음). 네트워크를 쓰지 않는다.
  - 표준 출력에 아무것도 찍지 않는다. 실패는 한국어 안내가 담긴 DocumentReadError(RuntimeError)로 알린다.
  - zip 안 파일은 하나에 64MB(압축 푼 크기), 문서 하나에 모두 512MB까지만 읽는다.
  - XML 은 ElementTree·expat 로만 읽고, 엔티티 선언(<!ENTITY)이 든 부분은 읽지 않는다. 흘려 읽는 엑셀 시트는
    DTD 자체를 거절한다(맥 기본 파이썬 3.9 의 expat 2.2.x 에는 엔티티 폭탄 방어가 없다).
  - 외부 패키지를 쓰지 않는다. RTF 만 스킬 안 vendor/striprtf 를 쓴다(그때만 sys.path 에 vendor 추가).
"""
from __future__ import annotations

import codecs
import csv
import datetime
import functools
import html
import io
import os
import posixpath
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
import zlib
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple
from urllib.parse import unquote
from xml.parsers import expat

__all__ = [
    "DocumentReadError", "READERS", "fix_surrogates", "html_to_text", "text_quality",
    "read_csv", "read_doc", "read_docx", "read_epub", "read_html", "read_odt", "read_pptx",
    "read_rtf", "read_xlsx",
]

MAX_MEMBER_BYTES = 64 * 1024 * 1024    # zip 안 파일 하나(압축 푼 크기)
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024  # 문서 하나에서 압축을 풀어 읽는 전체
MAX_FILE_BYTES = 256 * 1024 * 1024     # .rtf·.html 처럼 통째로 읽는 파일
MAX_ROWS = 2000                        # 시트·CSV 하나에서 옮기는 행
DOC_TIMEOUT = 120                      # 맥 textutil 변환 제한 시간(초)


class DocumentReadError(RuntimeError):
    """읽기 실패 — 메시지는 사용자에게 그대로 보여 줄 한국어 안내다."""


# ── 안내 문구 ─────────────────────────────────────────────────────────────
_WHAT = {
    "docx": "이 워드 문서(.docx)를",
    "pptx": "이 파워포인트 파일(.pptx)을",
    "xlsx": "이 엑셀 파일(.xlsx)을",
    "csv": "이 CSV 파일을",
    "odt": "이 오픈문서 파일(.odt)을",
    "epub": "이 전자책 파일(.epub)을",
    "html": "이 웹 페이지 파일(.html)을",
    "rtf": "이 RTF 문서를",
    "doc": "이 옛 워드 문서(.doc)를",
    "pages": "이 Pages 문서(.pages)를",
}
_HOW = {
    "docx": "워드에서 파일을 연 뒤 '다른 이름으로 저장 → Word 문서(*.docx)'로 다시 저장해 보시거나, "
            "'서식 없는 텍스트(*.txt)'로 저장해 주세요.",
    "pptx": "파워포인트에서 열어 '다른 이름으로 저장 → PowerPoint 프레젠테이션(*.pptx)'으로 다시 저장해 보시거나, "
            "PDF로 저장해 주세요.",
    "xlsx": "엑셀에서 열어 '다른 이름으로 저장 → Excel 통합 문서(*.xlsx)' 또는 "
            "'CSV UTF-8(쉼표로 분리)(*.csv)'로 저장해 주세요.",
    "csv": "엑셀이나 메모장에서 열어 'CSV UTF-8(쉼표로 분리)(*.csv)'로 다시 저장해 주세요.",
    "odt": "리브레오피스(LibreOffice)나 한컴오피스에서 열어 '다른 이름으로 저장 → Word 문서(*.docx)'로 저장해 주세요.",
    "epub": "보호(DRM)가 걸리지 않은 전자책인지 확인해 주세요. 필요한 부분을 복사해 메모장에 붙인 뒤 "
            ".txt로 저장하셔도 됩니다.",
    "html": "브라우저에서 그 페이지를 열어 본문을 복사해 메모장에 붙인 뒤 .txt(UTF-8)로 저장해 주세요.",
    "rtf": "워드나 워드패드에서 열어 '다른 이름으로 저장 → Word 문서(*.docx)'로 저장해 주세요.",
    "doc": "워드에서 파일을 열어 '다른 이름으로 저장 → Word 문서(*.docx)'로 저장해 주세요. "
           "한컴오피스나 리브레오피스에서도 같은 방법으로 .docx로 저장할 수 있습니다.",
    "pages": "Pages에서 열어 '파일 → 다음으로 내보내기 → Word…'로 저장해 가져오세요. 암호가 걸린 문서는 먼저 "
             "'파일 → 암호 변경…'에서 '암호 제거'를 눌러 주세요.",
}
_OLE_REASON = {
    "docx": "암호가 걸려 있거나, 이름만 .docx인 옛 형식(.doc) 파일로 보입니다(암호가 있으면 먼저 풀어 주세요)",
    "pptx": "암호가 걸려 있거나, 이름만 .pptx인 옛 형식(.ppt) 파일로 보입니다(암호가 있으면 먼저 풀어 주세요)",
    "xlsx": "암호가 걸려 있거나, 이름만 .xlsx인 옛 형식(.xls) 파일로 보입니다(암호가 있으면 먼저 풀어 주세요)",
    "odt": "이름만 .odt인 다른 형식의 파일로 보입니다",
    "epub": "이름만 .epub인 다른 형식의 파일로 보입니다",
}
_DOC_ELSEWHERE = ("옛 워드 형식(.doc) 파일은 이 컴퓨터에서 바로 읽을 수 없습니다. " + _HOW["doc"])


def _fail(kind: str, reason: str) -> DocumentReadError:
    return DocumentReadError(f"{_WHAT[kind]} 읽지 못했습니다 — {reason}. {_HOW[kind]}")


def _size_text(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f}MB"
    if n >= 1024:
        return f"{n / 1024:.0f}KB"
    return f"{n}바이트"


def _reader(kind: str) -> Callable[[Callable[[Path], Tuple[str, str]]], Callable[[Path], Tuple[str, str]]]:
    """읽기 함수 공통 껍질 — 뜻밖의 오류도 한국어 안내(DocumentReadError)로 바꿔 올린다."""
    def wrap(fn: Callable[[Path], Tuple[str, str]]) -> Callable[[Path], Tuple[str, str]]:
        @functools.wraps(fn)
        def run(path: Path) -> Tuple[str, str]:
            path = Path(path)
            if path.is_dir():  # 윈도우는 폴더를 열면 '권한 없음'으로 알려 와서 먼저 가린다
                raise DocumentReadError(f"파일이 아니라 폴더입니다({path.name}). 폴더 안의 파일을 골라 주세요.")
            try:
                return fn(path)
            except DocumentReadError:
                raise
            except FileNotFoundError as exc:
                raise DocumentReadError(f"파일을 찾을 수 없습니다({path.name}). 파일이 옮겨졌거나 이름이 "
                                        "바뀌지 않았는지 확인해 주세요.") from exc
            except IsADirectoryError as exc:
                raise DocumentReadError(f"파일이 아니라 폴더입니다({path.name}).") from exc
            except PermissionError as exc:
                raise _fail(kind, "파일을 열 권한이 없습니다(다른 프로그램에서 열려 있으면 닫고 다시 시도해 주세요)") from exc
            except MemoryError as exc:
                raise _fail(kind, "파일이 너무 커서 메모리가 부족합니다") from exc
            except RecursionError as exc:
                raise _fail(kind, "문서 구조가 지나치게 깊게 겹쳐 있습니다") from exc
            except Exception as exc:  # noqa: BLE001 — 목회자 화면에 파이썬 오류 대신 안내를 보인다
                detail = (str(exc).strip().splitlines() or [""])[0][:160]
                name = type(exc).__name__
                raise _fail(kind, f"예상하지 못한 문제가 생겼습니다({name}{': ' + detail if detail else ''})") from exc
        return run
    return wrap


# ── 공용: 글 다듬기 ───────────────────────────────────────────────────────
_WS_RE = re.compile(r"\s+")
_CTRL_RE = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")
_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def fix_surrogates(text: str) -> str:
    """반쪽으로 갈라진 UTF-16 대리 문자(\\ud83d\\ude00 같은 쌍)를 한 글자로 되붙인다.

    짝이 없는 반쪽은 U+FFFD 로 바뀐다. 대리 문자가 없는 보통 글은 그대로 돌려준다.
    """
    if not text or not _SURROGATE_RE.search(text):
        return text
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _int(value: Optional[str], default: Optional[int]) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _one_line(text: str) -> str:
    return _WS_RE.sub(" ", (text or "").replace("\u00a0", " ")).strip()


def _cell_text(text: str) -> str:
    return _one_line(text).replace("|", "\\|")


def _clean_block(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = "\n".join(line.strip(" \t") for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n")


def _finish(text: str) -> str:
    text = fix_surrogates(text or "")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0b", "\n").replace("\x0c", "\n")
    text = _CTRL_RE.sub("", text)
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text + "\n" if text else ""


def _pipe_table(rows: Sequence[Sequence[str]], drop_empty_columns: bool = False) -> str:
    """GFM 파이프 표 — 첫 줄이 머리글. 오른쪽 끝의 빈 열은 덜어낸다(엑셀은 가운데 빈 열도)."""
    grid = [[_cell_text(cell or "") for cell in row] for row in rows]
    grid = [row for row in grid if any(row)]
    if not grid:
        return ""
    width = max(len(row) for row in grid)
    grid = [row + [""] * (width - len(row)) for row in grid]
    keep = [i for i in range(width) if any(row[i] for row in grid)]
    if not keep:
        return ""
    if not drop_empty_columns:
        keep = list(range(keep[-1] + 1))
    grid = [[row[i] for i in keep] for row in grid]
    lines = ["| " + " | ".join(grid[0]) + " |", "| " + " | ".join(["---"] * len(keep)) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in grid[1:])
    return "\n".join(lines)


def _list_md(items: Sequence[Tuple[int, str]]) -> str:
    """(수준, 글) 목록 → `- ` 목록. 첫 항목을 0 수준으로 맞추고, 한 번에 한 단계씩만 들어가게 한다."""
    lines: List[str] = []
    base: Optional[int] = None
    prev = -1
    for raw_level, text in items:
        parts = [part.strip() for part in (text or "").split("\n") if part.strip()]
        if not parts:
            continue
        raw = max(0, int(raw_level or 0))
        if base is None:
            base = raw
        level = min(max(0, raw - base), prev + 1)
        prev = level
        indent = "  " * level
        lines.append(f"{indent}- {parts[0]}")
        lines.extend(f"{indent}  {part}" for part in parts[1:])
    return "\n".join(lines)


# 블록 표현: ("p", 글) · ("h", 수준, 글) · ("li", 수준, 글) · ("table", 행들) · ("raw", 이미 다듬은 글)
Block = tuple


def _block_text(block: Block) -> str:
    kind = block[0]
    if kind == "table":
        return " ".join(cell for row in block[1] for cell in row if cell)
    if kind in ("h", "li"):
        return block[2] or ""
    return block[1] or ""


def _flatten(blocks: Sequence[Block]) -> str:
    return _one_line(" ".join(_block_text(block) for block in blocks))


def _has_text(blocks: Sequence[Block]) -> bool:
    return any(_block_text(block).strip() for block in blocks)


def _render(blocks: Sequence[Block], drop_empty_columns: bool = False) -> str:
    out: List[str] = []
    items: List[Tuple[int, str]] = []

    def flush_items() -> None:
        if items:
            listed = _list_md(items)
            if listed:
                out.append(listed)
            items.clear()

    for block in blocks:
        kind = block[0]
        if kind == "li":
            items.append((block[1], block[2]))
            continue
        flush_items()
        if kind == "p":
            text = _clean_block(block[1])
            if text:
                out.append(text)
        elif kind == "h":
            text = _one_line(block[2])
            if text:
                out.append("#" * max(1, min(6, int(block[1] or 1))) + " " + text)
        elif kind == "table":
            table = _pipe_table(block[1], drop_empty_columns)
            if table:
                out.append(table)
        elif kind == "raw":
            text = (block[1] or "").strip("\n")
            if text.strip():
                out.append(text)
    flush_items()
    return "\n\n".join(out)


# ── 공용: XML ─────────────────────────────────────────────────────────────
_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_W_NS = {"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
         "http://purl.oclc.org/ooxml/wordprocessingml/main"}
_A_NS = {"http://schemas.openxmlformats.org/drawingml/2006/main",
         "http://purl.oclc.org/ooxml/drawingml/main"}
_DGM_NS = {"http://schemas.openxmlformats.org/drawingml/2006/diagram",
           "http://purl.oclc.org/ooxml/drawingml/diagram"}
_ODF_DRAW = "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"
_ODF_SVG = "urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"

_ENTITY_RE = re.compile(rb"<!\s*ENTITY", re.I)
_XML_DECL_RE = re.compile(r"^\s*<\?xml[^>]*\?>")
_XML_ENC_RE = re.compile(rb"^\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._:-]+)[\"']")
_NATIVE_XML_ENC = {"utf-8", "utf8", "us-ascii", "ascii", "iso-8859-1", "latin-1", "latin1"}


def _ln(tag: object) -> str:
    """지역 이름 — 문서마다 이름공간 접두어가 달라 접두어를 믿지 않는다."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _nsuri(tag: object) -> str:
    if isinstance(tag, str) and tag.startswith("{"):
        return tag[1:].split("}", 1)[0]
    return ""


def _attr(el: Optional[ET.Element], name: str) -> Optional[str]:
    if el is None:
        return None
    value = el.get(name)
    if value is not None:
        return value
    suffix = "}" + name
    for key, val in el.attrib.items():
        if key.endswith(suffix):
            return val
    return None


def _rel_id(el: ET.Element, name: str = "id") -> Optional[str]:
    """r:id 처럼 관계 이름공간 속성만 본다 — 같은 이름의 보통 속성(id)과 섞이지 않게."""
    suffix = "}" + name
    for key, val in el.attrib.items():
        if key.endswith(suffix) and "relationships" in key:
            return val
    return None


def _child(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if el is None:
        return None
    for ch in el:
        if _ln(ch.tag) == name:
            return ch
    return None


def _find(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if el is None:
        return None
    for node in el.iter():
        if _ln(node.tag) == name:
            return node
    return None


def _val(el: Optional[ET.Element], child: str) -> Optional[str]:
    return _attr(_child(el, child), "val")


def _mc_branches(ac: ET.Element) -> List[ET.Element]:
    """mc:AlternateContent 의 갈래 — Choice 를 먼저, Fallback 은 마지막(Choice 가 비었을 때만 쓴다)."""
    choices = [ch for ch in ac if _ln(ch.tag) == "Choice"]
    fallback = [ch for ch in ac if _ln(ch.tag) == "Fallback"]
    return choices + fallback


def _xml_bytes(data: bytes) -> bytes:
    """expat 이 못 읽는 인코딩(UTF-16 무BOM·EUC-KR 등)을 UTF-8 로 바꿔 둔다."""
    text: Optional[str] = None
    if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        text = data.decode("utf-16", "replace")
    elif len(data) >= 4 and data[0] == 0 and data[1] != 0:
        text = data.decode("utf-16-be", "replace")
    elif len(data) >= 4 and data[1] == 0 and data[0] != 0:
        text = data.decode("utf-16-le", "replace")
    else:
        match = _XML_ENC_RE.match(data)
        if match:
            declared = match.group(1).decode("ascii", "ignore").lower()
            if declared not in _NATIVE_XML_ENC:
                codec = _norm_charset(declared)
                if codec:
                    try:
                        text = data.decode(codec)
                    except UnicodeDecodeError:
                        text = None
    if text is None:
        return data
    return _XML_DECL_RE.sub("", text.lstrip("\ufeff"), count=1).encode("utf-8")


def _parse_xml(data: bytes, kind: str, part: str) -> ET.Element:
    data = _xml_bytes(data)
    if _ENTITY_RE.search(data):
        raise _fail(kind, f"문서 안 '{part}' 부분에 안전하지 않은 XML 정의(엔티티 선언)가 있어 읽지 않았습니다")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise _fail(kind, f"문서 안 '{part}' 부분의 XML 구조가 깨져 있습니다({exc})") from exc


# ── 공용: zip 꾸러미 ──────────────────────────────────────────────────────
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
Rel = Tuple[str, str, bool]  # (관계 종류, 대상 경로 또는 주소, 바깥 주소 여부)


def _peek(path: Path, size: int) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(size)


def _zip_key(name: str) -> str:
    return unicodedata.normalize("NFC", name.replace("\\", "/").lstrip("/")).lower()


def _resolve(base_dir: str, target: str) -> str:
    target = unquote((target or "").split("#", 1)[0])
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    return posixpath.normpath(posixpath.join(base_dir, target)) if base_dir else posixpath.normpath(target)


def _target(rels: Dict[str, Rel], suffix: str, default: Optional[str] = None) -> Optional[str]:
    for typ, target, external in rels.values():
        if not external and typ.endswith(suffix):
            return target
    return default


class _Package:
    """zip 기반 문서 — 파일마다 압축 푼 크기 상한을 지키며 읽는다. 원본은 읽기만 한다."""

    def __init__(self, path: Path, kind: str) -> None:
        self.kind = kind
        if _peek(path, 8).startswith(_OLE_MAGIC):
            raise _fail(kind, _OLE_REASON.get(kind, "다른 형식의 파일로 보입니다"))
        try:
            self.zf = zipfile.ZipFile(str(path))
        except zipfile.BadZipFile as exc:
            raise _fail(kind, "파일이 손상되었거나, 확장자만 바뀐 다른 형식의 파일입니다") from exc
        self.left = MAX_ARCHIVE_BYTES
        self._rels: Dict[str, Dict[str, Rel]] = {}
        self._lookup: Dict[str, str] = {}
        for info in self.zf.infolist():
            for alias in self._aliases(info):
                self._lookup.setdefault(alias, info.filename)

    def __enter__(self) -> "_Package":
        return self

    def __exit__(self, *exc: object) -> None:
        self.zf.close()

    @staticmethod
    def _aliases(info: zipfile.ZipInfo) -> List[str]:
        names = [info.filename]
        if not info.flag_bits & 0x800:  # UTF-8 표시가 없는 이름 — 한국어 윈도우 압축 도구는 cp949 로 쓴다
            try:
                raw = info.filename.encode("cp437")
            except UnicodeEncodeError:
                raw = b""
            for enc in ("utf-8", "cp949"):
                try:
                    names.append(raw.decode(enc))
                except UnicodeDecodeError:
                    continue
        return [_zip_key(name) for name in names]

    def names(self) -> List[str]:
        return self.zf.namelist()

    def find(self, name: str) -> Optional[str]:
        try:
            self.zf.getinfo(name)
            return name
        except KeyError:
            return self._lookup.get(_zip_key(name))

    def _spend(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise _fail(self.kind, f"압축을 푼 전체 크기가 너무 큽니다(문서 하나에 {_size_text(MAX_ARCHIVE_BYTES)}까지만 읽습니다)")

    def _too_big(self, name: str, size: int) -> DocumentReadError:
        return _fail(self.kind, f"문서 안 '{name}' 부분이 너무 큽니다(압축을 풀면 {_size_text(size)} 이상, "
                                f"한 부분에 {_size_text(MAX_MEMBER_BYTES)}까지만 읽습니다)")

    def read(self, name: str, required: bool = True) -> Optional[bytes]:
        real = self.find(name)
        if real is None:
            if required:
                raise _fail(self.kind, f"문서 안에 꼭 있어야 할 '{name}' 부분이 없습니다")
            return None
        info = self.zf.getinfo(real)
        limit = MAX_MEMBER_BYTES
        if info.file_size > limit:
            if required:
                raise self._too_big(name, info.file_size)
            return None
        try:
            with self.zf.open(info) as handle:
                data = handle.read(limit + 1)
        except NotImplementedError as exc:  # RuntimeError 의 하위 — 암호보다 먼저 가린다
            if required:
                raise _fail(self.kind, "이 파일이 쓰는 압축 방식을 읽을 수 없습니다") from exc
            return None
        except RuntimeError as exc:  # 압축 자체에 암호
            raise _fail(self.kind, "압축 안의 파일에 암호가 걸려 있습니다") from exc
        except (zipfile.BadZipFile, zlib.error, EOFError, OSError) as exc:
            if required:
                raise _fail(self.kind, f"압축 안의 '{name}' 부분이 손상되었습니다({exc})") from exc
            return None
        if len(data) > limit:  # 머리글의 크기 표시를 믿지 않는다(압축 폭탄)
            if required:
                raise self._too_big(name, len(data))
            return None
        self._spend(len(data))
        return data

    def chunks(self, name: str, size: int = 1 << 16) -> Iterator[bytes]:
        """큰 시트를 나눠 읽는다 — 크기 상한은 똑같이 지킨다."""
        real = self.find(name)
        if real is None:
            raise _fail(self.kind, f"문서 안에 꼭 있어야 할 '{name}' 부분이 없습니다")
        info = self.zf.getinfo(real)
        if info.file_size > MAX_MEMBER_BYTES:
            raise self._too_big(name, info.file_size)
        total = 0
        try:
            with self.zf.open(info) as handle:
                while True:
                    data = handle.read(size)
                    if not data:
                        break
                    total += len(data)
                    if total > MAX_MEMBER_BYTES:
                        raise self._too_big(name, total)
                    self._spend(len(data))
                    yield data
        except NotImplementedError as exc:
            raise _fail(self.kind, "이 파일이 쓰는 압축 방식을 읽을 수 없습니다") from exc
        except RuntimeError as exc:
            if isinstance(exc, DocumentReadError):
                raise
            raise _fail(self.kind, "압축 안의 파일에 암호가 걸려 있습니다") from exc
        except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
            raise _fail(self.kind, f"압축 안의 '{name}' 부분이 손상되었습니다({exc})") from exc

    def xml(self, name: str, required: bool = True) -> Optional[ET.Element]:
        """XML 부분 하나. 꼭 필요하지 않은 부분(스타일·각주 등)은 깨졌거나 안전하지 않으면 건너뛴다(None)."""
        data = self.read(name, required)
        if data is None:
            return None
        try:
            return _parse_xml(data, self.kind, name)
        except DocumentReadError:
            if required:
                raise
            return None

    def rels(self, part: str) -> Dict[str, Rel]:
        if part in self._rels:
            return self._rels[part]
        base = posixpath.dirname(part)
        rels_path = posixpath.join(base, "_rels", posixpath.basename(part) + ".rels") if part else "_rels/.rels"
        out: Dict[str, Rel] = {}
        try:
            root = self.xml(rels_path, required=False)
        except DocumentReadError:
            root = None
        if root is not None:
            for rel in root:
                if _ln(rel.tag) != "Relationship":
                    continue
                rid = rel.get("Id") or ""
                external = (rel.get("TargetMode") or "") == "External"
                target = rel.get("Target") or ""
                out[rid] = (rel.get("Type") or "", target if external else _resolve(base, target), external)
        self._rels[part] = out
        return out

    def main_part(self, default: str) -> str:
        target = _target(self.rels(""), "/officeDocument")
        if target and self.find(target):
            return target
        return default


def _dml_walk(el: ET.Element, parts: List[str]) -> None:
    for ch in el:
        tag = ch.tag
        if not isinstance(tag, str):
            continue
        ns, ln = _nsuri(tag), _ln(tag)
        if ns == _MC:
            if ln == "AlternateContent":
                for branch in _mc_branches(ch):
                    sub: List[str] = []
                    _dml_walk(branch, sub)
                    if "".join(sub).strip():
                        parts.extend(sub)
                        break
            continue
        if ns in _A_NS:
            if ln == "t":
                parts.append(ch.text or "")
                continue
            if ln == "br":
                parts.append("\n")
                continue
            if ln in ("pPr", "rPr", "endParaRPr"):
                continue
        _dml_walk(ch, parts)


def _dml_text(el: ET.Element) -> str:
    """DrawingML 문단(a:p)의 글 — a:t 와 a:br 만 모은다."""
    parts: List[str] = []
    _dml_walk(el, parts)
    return "".join(parts)


def _diagram_lines(pkg: _Package, rels: Dict[str, Rel], relids: ET.Element) -> List[str]:
    """SmartArt 글 — dgm:relIds 의 r:dm 이 가리키는 데이터 부분에서 노드 글만 모은다."""
    rid = _rel_id(relids, "dm")
    rel = rels.get(rid or "")
    if not rel or rel[2]:
        return []
    try:
        root = pkg.xml(rel[1], required=False)
    except DocumentReadError:
        return []
    lines: List[str] = []
    if root is None:
        return lines
    for pt in root.iter():
        if _ln(pt.tag) != "pt" or (pt.get("type") or "node") not in ("node", "asst"):
            continue
        body = _child(pt, "t")
        if body is None:
            continue
        for para in body:
            if _ln(para.tag) == "p":
                text = _one_line(_dml_text(para))
                if text:
                    lines.append(text)
    return lines


# ── .docx ─────────────────────────────────────────────────────────────────
_W_SKIP = frozenset({
    "pPr", "rPr", "del", "moveFrom", "delText", "delInstrText", "instrText", "fldData", "commentReference",
    "annotationRef", "footnoteRef", "endnoteRef", "sectPr", "tblPr", "tcPr", "trPr", "proofErr", "permStart",
    "permEnd", "bookmarkStart", "bookmarkEnd", "lastRenderedPageBreak", "separator", "continuationSeparator",
    "sdtPr", "sdtEndPr", "rubyPr", "rt", "commentRangeStart", "commentRangeEnd", "softHyphen", "sym",
})
_HEADING_NAME_RE = re.compile(r"^(?:heading|제목)\s*([1-9])$")
_TOC_NAME_RE = re.compile(r"^(?:toc|목차)\s*[1-9]$")


def _heading_from_name(name: Optional[str]) -> Optional[int]:
    norm = re.sub(r"[\s_]+", " ", (name or "").strip().lower())
    match = _HEADING_NAME_RE.match(norm)
    if match:
        return int(match.group(1))
    if norm in ("title", "제목"):
        return 1
    return None


class _Docx:
    def __init__(self, pkg: _Package, part: str) -> None:
        self.pkg = pkg
        self.rels = pkg.rels(part)
        self.styles: Dict[str, dict] = {}
        self.default_style: Optional[str] = None
        self.notes: Dict[Tuple[str, str], ET.Element] = {}
        self.note_numbers: Dict[Tuple[str, str], int] = {}
        self.note_order: List[Tuple[str, str]] = []
        self._load_styles()
        self._load_notes()

    # 스타일 ─────────────────────────────────────────────
    def _load_styles(self) -> None:
        root = self.pkg.xml(_target(self.rels, "/styles", "word/styles.xml") or "word/styles.xml", required=False)
        if root is None:
            return
        for st in root:
            if _ln(st.tag) != "style":
                continue
            sid = _attr(st, "styleId")
            if not sid:
                continue
            ppr = _child(st, "pPr")
            numpr = _child(ppr, "numPr")
            info = {
                "id": sid,
                "name": _val(st, "name") or "",
                "based": _val(st, "basedOn"),
                "outline": _int(_val(ppr, "outlineLvl"), None),
                "num": (_val(numpr, "numId"), _val(numpr, "ilvl")) if numpr is not None else None,
            }
            self.styles[sid] = info
            if (_attr(st, "type") or "") == "paragraph" and (_attr(st, "default") or "").lower() in ("1", "true", "on"):
                self.default_style = sid

    def _chain(self, sid: Optional[str]) -> Iterator[dict]:
        seen: Set[str] = set()
        while sid and sid not in seen and len(seen) < 32:
            seen.add(sid)
            info = self.styles.get(sid)
            if info is None:
                return
            yield info
            sid = info["based"]

    def heading_level(self, ppr: Optional[ET.Element], sid: Optional[str]) -> Optional[int]:
        direct = _int(_val(ppr, "outlineLvl"), None)
        if direct is not None:
            return direct + 1 if 0 <= direct < 9 else None
        for info in self._chain(sid):
            level = _heading_from_name(info["name"] or info["id"])
            if level:
                return level
            if info["outline"] is not None:
                return info["outline"] + 1 if 0 <= info["outline"] < 9 else None
        if sid and sid not in self.styles:  # styles.xml 이 없는 문서 — 스타일 ID 를 이름처럼 본다
            return _heading_from_name(sid)
        return None

    def list_level(self, ppr: Optional[ET.Element], sid: Optional[str]) -> Optional[int]:
        numpr = _child(ppr, "numPr")
        num_id = _val(numpr, "numId")
        ilvl = _val(numpr, "ilvl")
        if num_id is None:
            for info in self._chain(sid):
                if info["num"] is not None:
                    num_id = info["num"][0]
                    ilvl = ilvl if ilvl is not None else info["num"][1]
                    break
        if num_id is None or num_id.strip() in ("", "0"):
            return None
        return _int(ilvl, 0) or 0

    def is_toc(self, sid: Optional[str]) -> bool:
        info = self.styles.get(sid or "")
        name = (info or {}).get("name") or sid or ""
        return bool(_TOC_NAME_RE.match(re.sub(r"[\s_]+", " ", name.strip().lower())))

    # 각주·미주 ──────────────────────────────────────────
    def _load_notes(self) -> None:
        for suffix, default, kind in (("/footnotes", "word/footnotes.xml", "footnote"),
                                      ("/endnotes", "word/endnotes.xml", "endnote")):
            try:
                root = self.pkg.xml(_target(self.rels, suffix, default) or default, required=False)
            except DocumentReadError:
                root = None
            if root is None:
                continue
            for el in root:
                if _ln(el.tag) != kind or (_attr(el, "type") or "normal") != "normal":
                    continue
                nid = _attr(el, "id")
                if nid is not None:
                    self.notes[(kind, nid)] = el

    def marker(self, ref: str, nid: Optional[str]) -> str:
        key = ("footnote" if ref == "footnoteReference" else "endnote", nid or "")
        if key not in self.note_numbers:
            self.note_numbers[key] = len(self.note_numbers) + 1
            self.note_order.append(key)
        return f"[{self.note_numbers[key]}]"

    def notes_section(self) -> str:
        lines: List[str] = []
        keys = list(self.note_order) + [key for key in self.notes if key not in self.note_numbers]
        for key in keys:
            el = self.notes.get(key)
            if el is None:
                continue
            text = _flatten(self.blocks(el))
            if not text:
                continue
            if key not in self.note_numbers:
                self.note_numbers[key] = len(self.note_numbers) + 1
            lines.append(f"- [{self.note_numbers[key]}] {text}")
        return "\n".join(lines)

    # 본문 ───────────────────────────────────────────────
    def blocks(self, container: ET.Element) -> List[Block]:
        out: List[Block] = []
        for child in container:
            tag = child.tag
            if not isinstance(tag, str):
                continue
            ns, ln = _nsuri(tag), _ln(tag)
            if ns == _MC:
                if ln == "AlternateContent":
                    for branch in _mc_branches(child):
                        got = self.blocks(branch)
                        if _has_text(got):
                            out.extend(got)
                            break
                continue
            if ns not in _W_NS:
                continue
            if ln == "p":
                out.extend(self.paragraph(child))
            elif ln == "tbl":
                out.extend(self.table(child))
            elif ln == "sdt":
                props = _child(child, "sdtPr")
                gallery = _find(props, "docPartGallery")
                if "contents" in (_attr(gallery, "val") or "").lower():
                    continue  # 자동 목차 — 제목을 되풀이할 뿐이다
                if _child(props, "showingPlcHdr") is not None:
                    continue  # '여기를 클릭하여 텍스트를 입력하십시오' 같은 자리표시 글
                content = _child(child, "sdtContent")
                if content is not None:
                    out.extend(self.blocks(content))
            elif ln in ("customXml", "ins", "moveTo", "smartTag", "sdtContent", "txbxContent"):
                out.extend(self.blocks(child))
        return out

    def paragraph(self, p: ET.Element) -> List[Block]:
        ppr = _child(p, "pPr")
        sid = _val(ppr, "pStyle") or self.default_style
        if self.is_toc(sid):
            return []
        parts: List[str] = []
        extra: List[Block] = []
        self.inline(p, parts, extra)
        text = "".join(parts)
        out: List[Block] = []
        if text.strip():
            level = self.heading_level(ppr, sid)
            if level:
                out.append(("h", level, text))
            else:
                item = self.list_level(ppr, sid)
                out.append(("li", item, text) if item is not None else ("p", text))
        out.extend(extra)  # 글상자·SmartArt 글은 그 문단 바로 뒤에
        return out

    def inline(self, el: ET.Element, parts: List[str], extra: List[Block]) -> None:
        for child in el:
            tag = child.tag
            if not isinstance(tag, str):
                continue
            ns, ln = _nsuri(tag), _ln(tag)
            if ns == _MC:
                if ln == "AlternateContent":
                    for branch in _mc_branches(child):
                        sub_parts: List[str] = []
                        sub_extra: List[Block] = []
                        self.inline(branch, sub_parts, sub_extra)
                        if "".join(sub_parts).strip() or _has_text(sub_extra):
                            parts.extend(sub_parts)
                            extra.extend(sub_extra)
                            break
                continue
            if ns in _W_NS:
                if ln == "t":
                    parts.append(child.text or "")
                    continue
                if ln in ("tab", "ptab"):
                    parts.append(" ")
                    continue
                if ln in ("br", "cr"):
                    parts.append("\n")
                    continue
                if ln == "noBreakHyphen":
                    parts.append("-")
                    continue
                if ln in _W_SKIP:
                    continue
                if ln in ("footnoteReference", "endnoteReference"):
                    parts.append(self.marker(ln, _attr(child, "id")))
                    continue
                if ln == "txbxContent":
                    extra.extend(self.blocks(child))
                    continue
                if ln == "tbl":
                    extra.extend(self.table(child))
                    continue
                if ln == "p":
                    extra.extend(self.paragraph(child))
                    continue
                if ln == "sdt" and _child(_child(child, "sdtPr"), "showingPlcHdr") is not None:
                    continue  # 자리표시 글만 든 콘텐츠 컨트롤
            elif ns in _DGM_NS and ln == "relIds":
                lines = _diagram_lines(self.pkg, self.rels, child)
                if lines:
                    extra.append(("p", "\n".join(lines)))
                continue
            elif ln == "textpath" and child.get("string"):  # 옛 워드아트(VML)
                extra.append(("p", child.get("string") or ""))
                continue
            self.inline(child, parts, extra)

    @staticmethod
    def _wrapped(el: ET.Element, name: str) -> Iterator[ET.Element]:
        for child in el:
            ln = _ln(child.tag)
            if ln == name:
                yield child
            elif ln in ("sdt", "sdtContent", "customXml"):
                yield from _Docx._wrapped(child, name)

    def table(self, tbl: ET.Element) -> List[Block]:
        rows_el = list(self._wrapped(tbl, "tr"))
        if len(rows_el) == 1:
            only = list(self._wrapped(rows_el[0], "tc"))
            if len(only) == 1:  # 칸 하나짜리 표 = 글 상자 — 문단 그대로
                return self.blocks(only[0])
        rows: List[List[str]] = []
        for tr in rows_el:
            row: List[str] = []
            for tc in self._wrapped(tr, "tc"):
                tcpr = _child(tc, "tcPr")
                span = max(1, min(_int(_val(tcpr, "gridSpan"), 1) or 1, 64))
                vmerge = _child(tcpr, "vMerge")
                hmerge = _child(tcpr, "hMerge")
                continued = ((vmerge is not None and (_attr(vmerge, "val") or "continue") != "restart")
                             or (hmerge is not None and (_attr(hmerge, "val") or "continue") != "restart"))
                row.append("" if continued else _flatten(self.blocks(tc)))
                row.extend([""] * (span - 1))
            rows.append(row)
        return [("table", rows)]


@_reader("docx")
def read_docx(path: Path) -> Tuple[str, str]:
    """워드 .docx — 본문 순서 그대로(표 포함), 제목·목록·글상자·하이퍼링크·각주까지."""
    with _Package(path, "docx") as pkg:
        part = pkg.main_part("word/document.xml")
        root = pkg.xml(part)
        doc = _Docx(pkg, part)
        body = _find(root, "body")
        if body is None:
            raise _fail("docx", "본문(body)을 찾지 못했습니다")
        text = _render(doc.blocks(body))
        notes = doc.notes_section()
    if notes:
        text = "\n\n".join(piece for piece in (text, "## 각주", notes) if piece)
    return _finish(text), "docx-stdlib"


# ── .pptx ─────────────────────────────────────────────────────────────────
_PPTX_SKIP_PH = frozenset({"dt", "ftr", "sldNum", "hdr", "sldImg"})
_NOTE_LABEL_RE = re.compile(r"^\s*발표자\s*노트\s*[:：]\s*")


def _pptx_placeholder(sp: ET.Element) -> Optional[str]:
    ph = _child(_child(_child(sp, "nvSpPr"), "nvPr"), "ph")
    if ph is None:
        return None
    return ph.get("type") or "obj"


def _pptx_shape(sp: ET.Element) -> List[Block]:
    ph_type = _pptx_placeholder(sp)
    if ph_type in _PPTX_SKIP_PH:
        return []
    body = _child(sp, "txBody")
    if body is None:
        return []
    bodyish = ph_type in ("body", "obj")  # 본문 자리 글은 슬라이드 마스터의 글머리표를 물려받는다
    out: List[Block] = []
    for para in body:
        if _ln(para.tag) != "p":
            continue
        text = _dml_text(para)
        if not text.strip():
            continue
        ppr = _child(para, "pPr")
        level = _int(ppr.get("lvl") if ppr is not None else None, 0) or 0
        bullet: Optional[bool] = None
        if ppr is not None:
            if _child(ppr, "buNone") is not None:
                bullet = False
            elif any(_child(ppr, name) is not None for name in ("buChar", "buAutoNum", "buBlip")):
                bullet = True
        if bullet is None:
            bullet = bodyish
        out.append(("li", level, text) if bullet else ("p", text))
    return out


def _dml_table(tbl: ET.Element) -> List[Block]:
    rows: List[List[List[str]]] = []
    for tr in tbl:
        if _ln(tr.tag) != "tr":
            continue
        row: List[List[str]] = []
        for tc in tr:
            if _ln(tc.tag) != "tc":
                continue
            if (tc.get("hMerge") or "") in ("1", "true") or (tc.get("vMerge") or "") in ("1", "true"):
                row.append([])
                continue
            body = _child(tc, "txBody")
            texts = [_dml_text(p) for p in body if _ln(p.tag) == "p"] if body is not None else []
            row.append([t for t in texts if t.strip()])
        rows.append(row)
    if len(rows) == 1 and len(rows[0]) == 1:
        return [("p", "\n".join(rows[0][0]))] if rows[0][0] else []
    return [("table", [[" ".join(cell) for cell in row] for row in rows])]


def _pptx_tree(tree: ET.Element, pkg: _Package, rels: Dict[str, Rel]) -> List[Block]:
    out: List[Block] = []
    for ch in tree:
        tag = ch.tag
        if not isinstance(tag, str):
            continue
        ns, ln = _nsuri(tag), _ln(tag)
        if ns == _MC:
            if ln == "AlternateContent":
                for branch in _mc_branches(ch):
                    got = _pptx_tree(branch, pkg, rels)
                    if _has_text(got):
                        out.extend(got)
                        break
            continue
        if ln == "sp":
            out.extend(_pptx_shape(ch))
        elif ln == "grpSp":
            out.extend(_pptx_tree(ch, pkg, rels))
        elif ln == "graphicFrame":
            data = _find(ch, "graphicData")
            for item in (data if data is not None else []):
                item_ln = _ln(item.tag)
                if item_ln == "tbl":
                    out.extend(_dml_table(item))
                elif item_ln == "relIds":
                    lines = _diagram_lines(pkg, rels, item)
                    if lines:
                        out.append(("p", "\n".join(lines)))
    return out


def _pptx_notes(pkg: _Package, rels: Dict[str, Rel]) -> str:
    target = _target(rels, "/notesSlide")
    if not target:
        return ""
    try:
        root = pkg.xml(target, required=False)
    except DocumentReadError:
        return ""
    tree = _find(_child(root, "cSld"), "spTree") if root is not None else None
    if tree is None:
        return ""
    shapes = [sp for sp in tree.iter() if _ln(sp.tag) == "sp"]
    chosen = [sp for sp in shapes if _pptx_placeholder(sp) == "body"]
    if not chosen:  # 본문 자리표시자가 없는 노트 — 번호·그림 자리만 빼고 모두
        chosen = [sp for sp in shapes if _pptx_placeholder(sp) not in _PPTX_SKIP_PH]
    lines: List[str] = []
    for sp in chosen:
        body = _child(sp, "txBody")
        for para in (body if body is not None else []):
            if _ln(para.tag) != "p":
                continue
            for line in _dml_text(para).split("\n"):
                line = _NOTE_LABEL_RE.sub("", line.strip())
                if line:
                    lines.append(line)
    return "\n".join(f"> 발표자 노트: {line}" for line in lines)


def _pptx_slide(pkg: _Package, part: str, number: int) -> str:
    heading = f"## 슬라이드 {number}"
    try:
        root = pkg.xml(part)
    except DocumentReadError:
        return heading + "\n\n(이 슬라이드는 읽지 못했습니다)"
    if root is None:
        return heading
    if (root.get("show") or "").lower() in ("0", "false"):
        heading += " (숨김)"
    rels = pkg.rels(part)
    tree = _find(_child(root, "cSld"), "spTree")
    body = _render(_pptx_tree(tree, pkg, rels)) if tree is not None else ""
    notes = _pptx_notes(pkg, rels)
    return "\n\n".join(piece for piece in (heading, body or "(글자 없음)", notes) if piece)


@_reader("pptx")
def read_pptx(path: Path) -> Tuple[str, str]:
    """파워포인트 .pptx — presentation.xml 의 슬라이드 순서대로(파일 이름 순서가 아니라)."""
    with _Package(path, "pptx") as pkg:
        part = pkg.main_part("ppt/presentation.xml")
        pres = pkg.xml(part)
        prels = pkg.rels(part)
        slides: List[str] = []
        listing = _find(pres, "sldIdLst")
        for sld in (listing if listing is not None else []):
            if _ln(sld.tag) != "sldId":
                continue
            rel = prels.get(_rel_id(sld) or "")
            if rel and not rel[2]:
                slides.append(rel[1])
        if not slides:  # 목록이 없는 파일 — 이름의 번호 순서로
            found = [n for n in pkg.names() if re.match(r"^ppt/slides/slide\d+\.xml$", n)]
            slides = sorted(found, key=lambda n: int(re.findall(r"\d+", n)[-1]))
        chunks = [_pptx_slide(pkg, part_name, number) for number, part_name in enumerate(slides, 1)]
    return _finish("\n\n".join(chunks)), "pptx-stdlib"


# ── .xlsx ─────────────────────────────────────────────────────────────────
_DATE_FMT_IDS = frozenset(set(range(14, 18)) | {22} | set(range(27, 37)) | set(range(50, 59)))
_TIME_FMT_IDS = frozenset(set(range(18, 22)) | {45, 46, 47})


def _fmt_kind(code: str) -> Optional[str]:
    body = re.sub(r'"[^"]*"', "", code or "")
    body = re.sub(r"\\.", "", body)
    body = re.sub(r"\[(?:h+|m+|s+)\]", "h", body, flags=re.I)
    body = re.sub(r"\[[^\]]*\]", "", body)
    body = body.split(";")[0].lower().replace("general", "")
    if re.search(r"[yd]", body):
        return "date"
    if re.search(r"[hs]", body):
        return "time"
    return None


def _xlsx_date_styles(root: Optional[ET.Element]) -> Dict[int, str]:
    """셀 서식 번호 → 'date'|'time' — 날짜로 보이는 숫자(일련번호)를 날짜 글로 바꾸려고."""
    out: Dict[int, str] = {}
    if root is None:
        return out
    custom: Dict[int, str] = {}
    numfmts = _find(root, "numFmts")
    for nf in (numfmts if numfmts is not None else []):
        fid = _int(nf.get("numFmtId"), None)
        if fid is not None:
            custom[fid] = nf.get("formatCode") or ""
    xfs = _find(root, "cellXfs")
    index = 0
    for xf in (xfs if xfs is not None else []):
        if _ln(xf.tag) != "xf":
            continue
        fid = _int(xf.get("numFmtId"), 0) or 0
        kind = _fmt_kind(custom[fid]) if fid in custom else (
            "date" if fid in _DATE_FMT_IDS else "time" if fid in _TIME_FMT_IDS else None)
        if kind:
            out[index] = kind
        index += 1
    return out


def _excel_date(raw: str, kind: str, date1904: bool) -> str:
    try:
        value = float(raw)
    except ValueError:
        return raw
    if not 0 <= value < 2958466:
        return raw
    if kind == "time":
        secs = int(round((value % 1 if value >= 1 else value) * 86400)) % 86400
        hours, rest = divmod(secs, 3600)
        minutes, seconds = divmod(rest, 60)
        return f"{hours:02d}:{minutes:02d}" + (f":{seconds:02d}" if seconds else "")
    if date1904:
        base = datetime.datetime(1904, 1, 1)
    elif value < 60:  # 엑셀은 1900-02-29(없는 날)를 센다 — 그 앞은 하루 당긴다
        base = datetime.datetime(1899, 12, 31)
    else:
        base = datetime.datetime(1899, 12, 30)
    try:
        moment = base + datetime.timedelta(seconds=round(value * 86400))
    except OverflowError:
        return raw
    day = f"{moment.year:04d}-{moment.month:02d}-{moment.day:02d}"
    if moment.hour or moment.minute or moment.second:
        return f"{day} {moment.hour:02d}:{moment.minute:02d}"
    return day


def _col_index(ref: str) -> int:
    number = 0
    for ch in ref:
        if "A" <= ch <= "Z":
            number = number * 26 + (ord(ch) - 64)
        elif "a" <= ch <= "z":
            number = number * 26 + (ord(ch) - 96)
        else:
            break
    return number


def _expat_parser(kind: str, part: str) -> "expat.XMLParserType":
    parser = expat.ParserCreate(namespace_separator="}")
    parser.buffer_text = True

    def refuse(*_args: object) -> None:
        raise _fail(kind, f"문서 안 '{part}' 부분에 안전하지 않은 XML 정의(DTD)가 있어 읽지 않았습니다")

    parser.StartDoctypeDeclHandler = refuse
    parser.EntityDeclHandler = refuse
    return parser


def _expat_run(pkg: _Package, part: str, parser: "expat.XMLParserType") -> None:
    try:
        for chunk in pkg.chunks(part):
            parser.Parse(chunk, False)
        parser.Parse(b"", True)
    except expat.ExpatError as exc:
        raise _fail(pkg.kind, f"문서 안 '{part}' 부분의 XML 구조가 깨져 있습니다({exc})") from exc


def _xlsx_shared(pkg: _Package, part: Optional[str]) -> List[str]:
    out: List[str] = []
    if not part or not pkg.find(part):
        return out
    state = {"si": False, "t": False, "rph": 0}
    buf: List[str] = []

    def start(name: str, _attrs: dict) -> None:
        ln = name.rsplit("}", 1)[-1]
        if ln == "si":
            state["si"] = True
            buf.clear()
        elif ln == "rPh":
            state["rph"] += 1
        elif ln == "t" and state["si"] and not state["rph"]:
            state["t"] = True

    def end(name: str) -> None:
        ln = name.rsplit("}", 1)[-1]
        if ln == "t":
            state["t"] = False
        elif ln == "rPh":
            state["rph"] = max(0, state["rph"] - 1)
        elif ln == "si":
            out.append("".join(buf))
            state["si"] = False

    def data(text: str) -> None:
        if state["t"]:
            buf.append(text)

    parser = _expat_parser("xlsx", part)
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = data
    _expat_run(pkg, part, parser)
    return out


class _SheetReader:
    """시트 XML 을 흘려 읽는다 — 내용 있는 행을 MAX_ROWS 개까지 모으고, 전체 개수는 끝까지 센다."""

    def __init__(self, shared: List[str], date_styles: Dict[int, str], date1904: bool) -> None:
        self.shared = shared
        self.date_styles = date_styles
        self.date1904 = date1904
        self.limit = MAX_ROWS
        self.rows: List[Dict[int, str]] = []
        self.total = 0
        self.row: Optional[Dict[int, str]] = None
        self.col = 0
        self.cell: Optional[Tuple[int, str, Optional[str]]] = None
        self.in_v = self.in_is = self.in_t = False
        self.rph = 0
        self.vbuf: List[str] = []
        self.tbuf: List[str] = []

    def start(self, name: str, attrs: dict) -> None:
        ln = name.rsplit("}", 1)[-1]
        if ln == "row":
            self.row = {}
            self.col = 0
        elif ln == "c":
            ref = attrs.get("r") or ""
            col = _col_index(ref) if ref else self.col + 1
            self.col = col or self.col + 1
            self.cell = (self.col, attrs.get("t") or "n", attrs.get("s"))
            self.vbuf = []
            self.tbuf = []
        elif self.cell is not None:
            if ln == "v":
                self.in_v = True
            elif ln == "is":
                self.in_is = True
            elif ln == "rPh":
                self.rph += 1
            elif ln == "t" and self.in_is and not self.rph:
                self.in_t = True

    def end(self, name: str) -> None:
        ln = name.rsplit("}", 1)[-1]
        if ln == "v":
            self.in_v = False
        elif ln == "t":
            self.in_t = False
        elif ln == "is":
            self.in_is = False
        elif ln == "rPh":
            self.rph = max(0, self.rph - 1)
        elif ln == "c" and self.cell is not None:
            value = self._value()
            if value.strip() and self.row is not None:
                self.row[self.cell[0]] = value
            self.cell = None
        elif ln == "row" and self.row is not None:
            if self.row:
                self.total += 1
                if len(self.rows) < self.limit:
                    self.rows.append(self.row)
            self.row = None

    def data(self, text: str) -> None:
        if self.in_v:
            self.vbuf.append(text)
        elif self.in_t:
            self.tbuf.append(text)

    def _value(self) -> str:
        _col, typ, style = self.cell or (0, "n", None)
        raw = "".join(self.vbuf).strip()
        if typ == "s":
            index = _int(raw, -1)
            return self.shared[index] if index is not None and 0 <= index < len(self.shared) else ""
        if typ == "inlineStr":
            return "".join(self.tbuf)
        if typ == "b":
            return "TRUE" if raw in ("1", "true") else ("FALSE" if raw else "")
        if typ in ("str", "e", "d"):
            return raw
        kind = self.date_styles.get(_int(style, -1) or 0) if style is not None else None
        if raw and kind:
            return _excel_date(raw, kind, self.date1904)
        return raw


def _xlsx_sheet(pkg: _Package, part: str, shared: List[str], date_styles: Dict[int, str],
                date1904: bool) -> Tuple[List[Dict[int, str]], int]:
    reader = _SheetReader(shared, date_styles, date1904)
    parser = _expat_parser("xlsx", part)
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.data
    _expat_run(pkg, part, parser)
    return reader.rows, reader.total


def _cap_note(total: int, kept: int, unit: str = "행") -> str:
    return (f"> 참고: 내용이 있는 {unit}이 {total:,}개라서 앞의 {kept:,}{unit}만 옮겼습니다. "
            "나머지는 원본 파일에서 확인해 주세요.")


@_reader("xlsx")
def read_xlsx(path: Path) -> Tuple[str, str]:
    """엑셀 .xlsx — 통합 문서의 시트 순서대로, 시트마다 `## 시트: 이름` + 표(첫 행 머리글)."""
    with _Package(path, "xlsx") as pkg:
        part = pkg.main_part("xl/workbook.xml")
        book = pkg.xml(part)
        rels = pkg.rels(part)
        props = _find(book, "workbookPr")
        date1904 = (props.get("date1904") or "").lower() in ("1", "true") if props is not None else False
        shared = _xlsx_shared(pkg, _target(rels, "/sharedStrings", "xl/sharedStrings.xml"))
        try:
            styles_root = pkg.xml(_target(rels, "/styles", "xl/styles.xml") or "xl/styles.xml", required=False)
        except DocumentReadError:
            styles_root = None
        date_styles = _xlsx_date_styles(styles_root)
        chunks: List[str] = []
        sheets = _find(book, "sheets")
        for sheet in (sheets if sheets is not None else []):
            if _ln(sheet.tag) != "sheet":
                continue
            name = sheet.get("name") or "이름 없음"
            heading = f"## 시트: {name}"
            if (sheet.get("state") or "") in ("hidden", "veryHidden"):
                heading += " (숨김)"
            rel = rels.get(_rel_id(sheet) or "")
            if not rel or rel[2]:
                continue
            if not rel[0].endswith("/worksheet"):
                chunks.append(heading + "\n\n(차트 시트 — 옮길 표가 없습니다)")
                continue
            rows, total = _xlsx_sheet(pkg, rel[1], shared, date_styles, date1904)
            if not rows:
                chunks.append(heading + "\n\n(빈 시트)")
                continue
            columns = sorted({col for row in rows for col in row})
            table = _pipe_table([[row.get(col, "") for col in columns] for row in rows], drop_empty_columns=True)
            pieces = [heading, table]
            if total > len(rows):
                pieces.append(_cap_note(total, len(rows)))
            chunks.append("\n\n".join(piece for piece in pieces if piece))
    return _finish("\n\n".join(chunks)), "xlsx-stdlib"


# ── .csv ──────────────────────────────────────────────────────────────────
_CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp949", "euc-kr")
_CSV_DELIMITERS = ",;\t|"


def _decode_text(raw: bytes, encodings: Sequence[str]) -> Tuple[Optional[str], str]:
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        return raw.decode("utf-16", "replace"), "utf-16"
    for enc in encodings:
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        if enc == "utf-8-sig" and not raw.startswith(codecs.BOM_UTF8):
            enc = "utf-8"
        return text, enc
    return None, ""


def _sniff_delimiter(text: str) -> str:
    lines = [line for line in text[:131072].splitlines()[:50] if line.strip()]
    sample = "\n".join(lines)[:65536]
    if not sample:
        return ","
    try:
        found = csv.Sniffer().sniff(sample, delimiters=_CSV_DELIMITERS).delimiter
        if found in _CSV_DELIMITERS and found in sample:
            return found
    except csv.Error:
        pass
    best, best_score = ",", 0
    for delim in _CSV_DELIMITERS:  # 줄마다 고르게 나오는 구분자를 고른다
        counts = [line.count(delim) for line in lines[:20]]
        if counts and min(counts) > best_score:
            best, best_score = delim, min(counts)
    return best


@_reader("csv")
def read_csv(path: Path) -> Tuple[str, str]:
    """CSV — utf-8-sig·utf-8·cp949·euc-kr 순서로 풀고, 구분자(, ; 탭 |)를 알아낸 뒤 표로."""
    head = _peek(path, 8)
    if head.startswith(b"PK\x03\x04"):  # 확장자만 .csv 인 엑셀 파일
        return read_xlsx(path)
    if head.startswith(_OLE_MAGIC):
        raise _fail("csv", "CSV가 아니라 옛 엑셀 파일(.xls)로 보입니다")
    size = path.stat().st_size
    with open(path, "rb") as handle:
        raw = handle.read(MAX_MEMBER_BYTES)
    partial = size > len(raw)
    if partial and b"\n" in raw:
        raw = raw[: raw.rfind(b"\n") + 1]
    text, enc = _decode_text(raw, _CSV_ENCODINGS)
    if text is None:
        if b"\x00" in raw[:4096]:
            raise _fail("csv", "글자 파일이 아니라 다른 형식(이진 파일)으로 보입니다")
        text, enc = raw.decode("utf-8", "replace"), "utf-8(replace)"
    delim = ""
    first, _, rest = text.partition("\n")
    hint = re.match(r"^\s*sep=(.)\s*$", first)
    if hint:  # 엑셀이 쓰는 'sep=;' 첫 줄
        delim, text = hint.group(1), rest
    delim = delim or _sniff_delimiter(text)
    rows: List[List[str]] = []
    total = 0
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delim):
            if not any(cell.strip() for cell in row):
                continue
            total += 1
            if len(rows) < MAX_ROWS:
                rows.append(row)
    except csv.Error as exc:
        raise _fail("csv", f"CSV 형식을 해석하지 못했습니다({exc})") from exc
    pieces = [_pipe_table(rows)]
    if total > len(rows):
        pieces.append(_cap_note(total, len(rows)))
    if partial:
        pieces.append(f"> 참고: 파일이 커서 앞의 {_size_text(len(raw))}만 읽었습니다.")
    return _finish("\n\n".join(piece for piece in pieces if piece)), f"csv-stdlib:{enc}"


# ── .odt ──────────────────────────────────────────────────────────────────
_ODT_SKIP_BLOCK = frozenset({
    "tracked-changes", "sequence-decls", "variable-decls", "user-field-decls", "dde-connection-decls",
    "forms", "annotation", "annotation-end", "soft-page-break", "table-of-content", "calculation-settings",
    "content-validations", "label-ranges", "named-expressions", "database-ranges", "table-columns",
    "table-column", "table-column-group",
})
_ODT_SKIP_INLINE = frozenset({
    "annotation", "annotation-end", "bookmark", "bookmark-start", "bookmark-end", "reference-mark",
    "reference-mark-start", "reference-mark-end", "change", "change-start", "change-end", "soft-page-break",
    "ruby-text", "toc-mark", "toc-mark-start", "toc-mark-end", "alphabetical-index-mark",
    "alphabetical-index-mark-start", "alphabetical-index-mark-end", "user-index-mark",
    "user-index-mark-start", "user-index-mark-end", "tracked-changes",
})
_ODT_WS_RE = re.compile(r"[ \t\r\n]+")


class _Odt:
    def __init__(self) -> None:
        self.notes: List[Tuple[int, str]] = []

    def blocks(self, container: ET.Element, list_level: Optional[int] = None) -> List[Block]:
        out: List[Block] = []
        for child in container:
            tag = child.tag
            if not isinstance(tag, str):
                continue
            ln = _ln(tag)
            if ln in _ODT_SKIP_BLOCK or ln.endswith("-source") or (_nsuri(tag) == _ODF_SVG):
                continue
            if ln == "h":
                text, extra = self.inline(child)
                level = _int(_attr(child, "outline-level"), 1) or 1
                if text.strip():
                    out.append(("h", level, text))
                out.extend(extra)
            elif ln == "p":
                text, extra = self.inline(child)
                if text.strip():
                    out.append(("li", list_level, text) if list_level is not None else ("p", text))
                out.extend(extra)
            elif ln == "list":
                level = 0 if list_level is None else list_level + 1
                for item in child:
                    if _ln(item.tag) in ("list-item", "list-header"):
                        out.extend(self.blocks(item, level))
            elif ln == "table":
                out.extend(self.table(child))
            else:  # section·index-body·frame·text-box 등 감싸는 요소
                out.extend(self.blocks(child, list_level))
        return out

    def inline(self, el: ET.Element) -> Tuple[str, List[Block]]:
        parts: List[str] = []
        extra: List[Block] = []

        def walk(node: ET.Element) -> None:
            if node.text:
                parts.append(_ODT_WS_RE.sub(" ", node.text))
            for child in node:
                tag = child.tag
                if isinstance(tag, str):
                    ln = _ln(tag)
                    if ln == "s":
                        parts.append(" " * max(1, min(_int(_attr(child, "c"), 1) or 1, 50)))
                    elif ln == "tab":
                        parts.append(" ")
                    elif ln == "line-break":
                        parts.append("\n")
                    elif ln == "note":
                        parts.append(self.note(child))
                    elif ln in _ODT_SKIP_INLINE or _nsuri(tag) == _ODF_SVG:
                        pass
                    elif _nsuri(tag) == _ODF_DRAW:  # 글상자·도형 — 안의 문단을 이 문단 뒤에 따로
                        extra.extend(self.blocks(child))
                    elif ln in ("p", "h", "list", "table"):
                        extra.extend(self.blocks([child]))  # type: ignore[arg-type]
                    else:
                        walk(child)
                if child.tail:
                    parts.append(_ODT_WS_RE.sub(" ", child.tail))

        walk(el)
        return "".join(parts).strip(" "), extra

    def note(self, el: ET.Element) -> str:
        body = _child(el, "note-body")
        number = len(self.notes) + 1
        self.notes.append((number, _flatten(self.blocks(body)) if body is not None else ""))
        return f"[{number}]"

    def table(self, tbl: ET.Element) -> List[Block]:
        rows_el: List[ET.Element] = []

        def collect(node: ET.Element) -> None:
            for child in node:
                ln = _ln(child.tag)
                if ln == "table-row":
                    rows_el.append(child)
                elif ln in ("table-header-rows", "table-rows", "table-row-group"):
                    collect(child)

        collect(tbl)
        if len(rows_el) == 1:
            cells = [c for c in rows_el[0] if _ln(c.tag) == "table-cell"]
            if len(cells) == 1 and (_int(_attr(cells[0], "number-columns-repeated"), 1) or 1) == 1:
                return self.blocks(cells[0])
        grid: List[List[str]] = []
        for tr in rows_el:
            row: List[str] = []
            for tc in tr:
                ln = _ln(tc.tag)
                if ln not in ("table-cell", "covered-table-cell"):
                    continue
                repeat = max(1, min(_int(_attr(tc, "number-columns-repeated"), 1) or 1, 64))
                text = "" if ln == "covered-table-cell" else _flatten(self.blocks(tc))
                row.extend([text] * repeat)
            if any(cell.strip() for cell in row):
                repeat_rows = max(1, min(_int(_attr(tr, "number-rows-repeated"), 1) or 1, 100))
                grid.extend([row] * repeat_rows)
        return [("table", grid)]

    def notes_section(self) -> str:
        return "\n".join(f"- [{number}] {text}" for number, text in self.notes if text)


@_reader("odt")
def read_odt(path: Path) -> Tuple[str, str]:
    """오픈문서 .odt — content.xml 의 제목·문단·목록·표·각주(메모는 뺀다)."""
    with _Package(path, "odt") as pkg:
        try:
            root = pkg.xml("content.xml")
        except DocumentReadError:
            manifest = pkg.read("META-INF/manifest.xml", required=False) or b""
            if b"encryption-data" in manifest:
                raise _fail("odt", "암호가 걸린 문서입니다(암호를 풀고 다시 저장해 주세요)")
            raise
        body = _find(root, "body")
        text_el = _child(body, "text") if body is not None else None
        doc = _Odt()
        blocks = doc.blocks(text_el if text_el is not None else (body if body is not None else root))
        text = _render(blocks)
        notes = doc.notes_section()
    if notes:
        text = "\n\n".join(piece for piece in (text, "## 각주", notes) if piece)
    return _finish(text), "odt-stdlib"


# ── HTML ──────────────────────────────────────────────────────────────────
_HTML_HARD_SKIP = frozenset({"script", "style", "noscript", "svg", "template", "iframe", "object", "canvas",
                             "select", "textarea", "button", "rt", "rp", "math", "audio", "video", "map"})
_HTML_SOFT = frozenset({"nav", "header", "footer", "form"})
_HTML_HEAD_OK = frozenset({"title", "meta", "link", "script", "style", "base", "noscript", "template"})
_HTML_VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
                        "source", "track", "wbr"})
_HTML_BLOCKS = frozenset({"address", "article", "aside", "blockquote", "body", "caption", "center", "dd",
                          "details", "dialog", "div", "dl", "dt", "fieldset", "figcaption", "figure", "hgroup",
                          "hr", "html", "legend", "main", "p", "section", "summary", "thead", "tbody", "tfoot"})
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_META_CHARSET_RE = re.compile(rb"<meta[^>]*?charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.I)
_XML_ANY_ENC_RE = re.compile(rb"<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9_.:-]+)", re.I)
_CHARSET_ALIASES = {
    "euc-kr": "cp949", "euc_kr": "cp949", "euckr": "cp949", "ks_c_5601-1987": "cp949", "ks_c_5601": "cp949",
    "ksc5601": "cp949", "ksc_5601": "cp949", "x-windows-949": "cp949", "windows-949": "cp949",
    "ms949": "cp949", "uhc": "cp949", "korean": "cp949",
    "utf8": "utf-8", "unicode-1-1-utf-8": "utf-8", "x-unicode20utf8": "utf-8",
    "iso-8859-1": "cp1252", "latin1": "cp1252", "latin-1": "cp1252", "us-ascii": "cp1252", "ascii": "cp1252",
    "windows-1252": "cp1252", "iso8859-1": "cp1252",
}
_WESTERN = {"cp1252", "latin-1", "iso8859-1", "ascii"}


def _norm_charset(name: str) -> Optional[str]:
    key = (name or "").strip().strip("\"'").lower()
    if not key:
        return None
    key = _CHARSET_ALIASES.get(key, key)
    try:
        return codecs.lookup(key).name
    except LookupError:
        return None


def _decode_markup(data: bytes) -> Tuple[str, str]:
    """HTML/XHTML 바이트 → 글. <meta charset>·XML 선언을 먼저 보고, 안 되면 utf-8·cp949·euc-kr."""
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", "replace"), "utf-8"
    if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return data.decode("utf-16", "replace"), "utf-16"
    head = data[:16384]
    match = _XML_ANY_ENC_RE.search(head) or _META_CHARSET_RE.search(head)
    declared = _norm_charset(match.group(1).decode("ascii", "ignore")) if match else None
    order: List[str] = []
    if declared and declared not in _WESTERN:  # 라틴 계열 선언은 무엇이든 '풀려서' 한글을 깨뜨린다 — UTF-8 먼저
        order.append(declared)
    order.append("utf-8")
    if declared:
        order.append(declared)
    order.extend(["cp949", "euc_kr"])
    seen: Set[str] = set()
    for enc in order:
        if enc in seen:
            continue
        seen.add(enc)
        try:
            return data.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    fallback = declared or "utf-8"
    return data.decode(fallback, "replace"), fallback


class _Frame:
    __slots__ = ("kind", "tag", "blocks", "buf", "rows", "row", "span")

    def __init__(self, kind: str, tag: str = "", span: int = 1) -> None:
        self.kind = kind          # root | cell | soft | table
        self.tag = tag
        self.blocks: List[Block] = []
        self.buf: List[str] = []
        self.rows: List[List[List[Block]]] = []
        self.row: Optional[List[List[Block]]] = None
        self.span = span


def _html_table_blocks(rows: List[List[List[Block]]]) -> List[Block]:
    rows = [row for row in rows if row]
    if not rows:
        return []
    width = max(len(row) for row in rows)
    texts = [[_flatten(cell) for cell in row] for row in rows]
    nested = any(block[0] == "table" for row in rows for cell in row for block in cell)
    longest = max((len(text) for row in texts for text in row), default=0)
    if nested or width <= 1 or longest > 300:  # 배치용 표 — 칸 글을 문단으로 풀어 둔다
        out: List[Block] = []
        for row in rows:
            for cell in row:
                out.extend(cell)
        return out
    return [("table", texts)]


class _HTMLText(HTMLParser):
    """html.parser 로 본문만 Markdown 비슷하게 — 스크립트·스타일·메뉴·머리말/꼬리말·양식은 뺀다."""

    def __init__(self, heading_offset: int = 0) -> None:
        super().__init__(convert_charrefs=True)
        self.h_offset = heading_offset  # HTMLParser 가 self.offset 을 위치 추적에 쓴다
        self.frames: List[_Frame] = [_Frame("root")]
        self.skip_tag = ""
        self.skip_depth = 0
        self.in_head = False
        self.in_title = False
        self.title_parts: List[str] = []
        self.heading = 0
        self.lists: List[Dict[str, bool]] = []
        self.pre = 0
        self.quote = 0
        self.article = 0

    def error(self, message: str) -> None:  # 파이썬 3.9 의 _markupbase 가 부르는 자리
        raise ValueError(message)

    # 틀(frame) ───────────────────────────────────────────
    def _content(self) -> _Frame:
        for frame in reversed(self.frames):
            if frame.kind != "table":
                return frame
        return self.frames[0]

    def _table_index(self) -> Optional[int]:
        for index in range(len(self.frames) - 1, 0, -1):
            if self.frames[index].kind == "table":
                return index
        return None

    def _flush(self) -> None:
        frame = self._content()
        if not frame.buf:
            return
        raw = "".join(frame.buf)
        frame.buf = []
        if self.pre:
            text = raw.strip("\n")
            if text.strip():
                frame.blocks.append(("raw", self._quoted(text)))
            return
        text = _clean_block(re.sub(r"[ \t\u00a0]+", " ", raw))
        if not text:
            return
        if self.heading:
            frame.blocks.append(("h", self.heading + self.h_offset, text))
        elif self.lists and self.lists[-1]["li"]:
            frame.blocks.append(("li", len(self.lists) - 1, text))
        else:
            frame.blocks.append(("p", self._quoted(text)))

    def _quoted(self, text: str) -> str:
        if not self.quote:
            return text
        prefix = "> " * self.quote
        return "\n".join(prefix + line for line in text.split("\n"))

    def _pop(self, eof: bool = False) -> None:
        if len(self.frames) <= 1:
            return
        self._flush()
        frame = self.frames.pop()
        if frame.kind == "cell":
            index = self._table_index()
            if index is not None:
                table = self.frames[index]
                if table.row is None:
                    table.row = []
                table.row.append(frame.blocks)
                table.row.extend([[] for _ in range(frame.span - 1)])
            else:
                self._content().blocks.extend(frame.blocks)
        elif frame.kind == "table":
            if frame.row is not None:
                frame.rows.append(frame.row)
                frame.row = None
            self._content().blocks.extend(_html_table_blocks(frame.rows))
        elif frame.kind == "soft":
            keep = eof or (frame.tag == "form" and len(_flatten(frame.blocks)) >= 300)
            if keep:  # 닫히지 않은 채 끝난 틀은 본문을 삼킨 것일 수 있어 남긴다
                self._content().blocks.extend(frame.blocks)

    def _close_to(self, index: int) -> None:
        while len(self.frames) - 1 > index:
            self._pop(eof=True)

    def _close_soft(self, tag: str) -> None:
        for index in range(len(self.frames) - 1, 0, -1):
            frame = self.frames[index]
            if frame.kind == "soft" and frame.tag == tag:
                self._close_to(index)
                self._pop()
                return
        self._flush()

    # 표 ─────────────────────────────────────────────────
    def _start_row(self) -> None:
        index = self._table_index()
        if index is None:
            return
        self._close_to(index)
        table = self.frames[index]
        if table.row is not None:
            table.rows.append(table.row)
        table.row = []

    def _start_cell(self, attrs: List[Tuple[str, Optional[str]]]) -> None:
        index = self._table_index()
        if index is None:
            self._flush()
            return
        self._close_to(index)
        table = self.frames[index]
        if table.row is None:
            table.row = []
        span = dict(attrs).get("colspan")
        self.frames.append(_Frame("cell", span=max(1, min(_int(span, 1) or 1, 32))))

    def _end_cell(self) -> None:
        for index in range(len(self.frames) - 1, 0, -1):
            kind = self.frames[index].kind
            if kind == "cell":
                self._close_to(index)
                self._pop()
                return
            if kind == "table":
                return

    def _end_row(self) -> None:
        index = self._table_index()
        if index is None:
            return
        self._close_to(index)
        table = self.frames[index]
        if table.row is not None:
            table.rows.append(table.row)
        table.row = None

    def _end_table(self) -> None:
        index = self._table_index()
        if index is None:
            return
        self._close_to(index)
        self._pop()

    # 파서 손잡이 ─────────────────────────────────────────
    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_depth += 1
            return
        if self.in_head:
            if tag in _HTML_HEAD_OK:
                if tag == "title":
                    self.in_title = True
                elif tag not in _HTML_VOID:
                    self.skip_tag, self.skip_depth = tag, 1
                return
            self.in_head = False  # <body> 없이 본문이 시작된 문서
        if tag == "head":
            self.in_head = True
            return
        if tag == "title":
            self.in_title = True
            return
        if tag in _HTML_HARD_SKIP:
            if tag not in _HTML_VOID:
                self.skip_tag, self.skip_depth = tag, 1
            return
        if tag in _HTML_SOFT:
            self._flush()
            if tag in ("header", "footer") and self.article:
                return  # 글(article·main) 안의 머리말·꼬리말은 본문이다
            self.frames.append(_Frame("soft", tag))
            return
        if tag == "br":
            self._content().buf.append("\n")
            return
        if tag in _HEADINGS:
            self._flush()
            self.heading = _HEADINGS[tag]
            return
        if tag in ("ul", "ol"):
            self._flush()
            self.lists.append({"li": False, "implicit": False})
            return
        if tag == "li":
            self._flush()
            if self.lists:
                self.lists[-1]["li"] = True
            else:
                self.lists.append({"li": True, "implicit": True})
            return
        if tag == "blockquote":
            self._flush()
            self.quote += 1
            return
        if tag == "pre":
            self._flush()
            self.pre += 1
            return
        if tag in ("article", "main"):
            self._flush()
            self.article += 1
            return
        if tag == "table":
            self._flush()
            self.frames.append(_Frame("table"))
            return
        if tag == "tr":
            self._start_row()
            return
        if tag in ("td", "th"):
            self._start_cell(attrs)
            return
        if tag in _HTML_BLOCKS or tag in ("dt", "dd"):
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_depth -= 1
                if self.skip_depth <= 0:
                    self.skip_tag, self.skip_depth = "", 0
            return
        if tag == "title":
            self.in_title = False
            return
        if tag == "head":
            self.in_head = False
            return
        if self.in_head:
            return
        if tag in _HTML_SOFT:
            self._close_soft(tag)
            return
        if tag in _HEADINGS:
            self._flush()
            self.heading = 0
            return
        if tag in ("ul", "ol"):
            self._flush()
            if self.lists:
                self.lists.pop()
            return
        if tag == "li":
            self._flush()
            if self.lists:
                if self.lists[-1].get("implicit"):
                    self.lists.pop()
                else:
                    self.lists[-1]["li"] = False
            return
        if tag == "blockquote":
            self._flush()
            self.quote = max(0, self.quote - 1)
            return
        if tag == "pre":
            self._flush()
            self.pre = max(0, self.pre - 1)
            return
        if tag in ("article", "main"):
            self._flush()
            self.article = max(0, self.article - 1)
            return
        if tag in ("td", "th"):
            self._end_cell()
            return
        if tag == "tr":
            self._end_row()
            return
        if tag == "table":
            self._end_table()
            return
        if tag in _HTML_BLOCKS or tag in ("dt", "dd"):
            self._flush()

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
            return
        if self.skip_tag or self.in_head:
            return
        frame = self._content()
        frame.buf.append(data if self.pre else _WS_RE.sub(" ", data))

    def finish(self) -> str:
        try:
            self.close()
        except Exception:  # noqa: BLE001 — 끝부분이 깨진 HTML 이라도 앞까지 읽은 것은 살린다
            pass
        self._flush()
        while len(self.frames) > 1:
            self._pop(eof=True)
        self._flush()
        return _render(self.frames[0].blocks)


def _crude_strip(markup: str) -> str:
    body = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>", " ", markup)
    body = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr)\s*>", "\n", body)
    body = html.unescape(re.sub(r"(?s)<[^>]+>", " ", body))
    return "\n\n".join(_one_line(line) for line in body.split("\n") if line.strip())


def _html_convert(markup: str, heading_offset: int = 0) -> Tuple[str, str]:
    parser = _HTMLText(heading_offset)
    try:
        parser.feed(markup)
        text = parser.finish()
    except Exception:  # noqa: BLE001 — 3.9 의 html.parser 가 이상한 <![…]> 선언에서 멈추는 일이 있다
        cleaned = re.sub(r"(?s)<!\[(?!CDATA\[).*?\]>", " ", markup)
        parser = _HTMLText(heading_offset)
        try:
            parser.feed(cleaned)
            text = parser.finish()
        except Exception:  # noqa: BLE001
            text = _crude_strip(markup)
    return text, _one_line("".join(parser.title_parts))


def html_to_text(markup: str) -> str:
    """HTML 글(str) → Markdown 비슷한 글. 스크립트·스타일·메뉴·머리말/꼬리말·양식은 빼고 표는 파이프 표로."""
    return _finish(_html_convert(markup or "")[0])


def _read_limited(path: Path, kind: str) -> bytes:
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise _fail(kind, f"파일이 너무 큽니다({_size_text(size)}, {_size_text(MAX_FILE_BYTES)}까지만 읽습니다)")
    with open(path, "rb") as handle:
        return handle.read()


@_reader("html")
def read_html(path: Path) -> Tuple[str, str]:
    """저장한 웹 페이지(.html/.htm) — 문자 집합을 알아내 본문만."""
    markup, enc = _decode_markup(_read_limited(path, "html"))
    text, title = _html_convert(markup)
    if title and not re.search(r"^#{1,6} ", text, re.M):
        text = f"# {title}\n\n{text}" if text.strip() else f"# {title}"
    return _finish(text), f"html-stdlib:{enc}"


# ── .epub ─────────────────────────────────────────────────────────────────
_EPUB_HTML_TYPES = {"application/xhtml+xml", "text/html", "application/xml+xhtml"}


def _epub_drm(pkg: _Package) -> bool:
    if pkg.find("META-INF/rights.xml"):
        return True
    try:
        enc = pkg.xml("META-INF/encryption.xml", required=False)
    except DocumentReadError:
        return False
    if enc is None:
        return False
    for el in enc.iter():
        if _ln(el.tag) == "CipherReference":
            uri = (el.get("URI") or "").lower()
            if uri.endswith((".xhtml", ".html", ".htm", ".xml")):
                return True  # 글꼴만 가린 것은 괜찮고, 본문이 암호화된 것은 읽을 수 없다
    return False


@_reader("epub")
def read_epub(path: Path) -> Tuple[str, str]:
    """전자책 .epub — container.xml → OPF → spine(읽는 순서) 차례로, 맨 위에 책 제목."""
    with _Package(path, "epub") as pkg:
        if _epub_drm(pkg):
            raise _fail("epub", "보호(DRM)가 걸린 전자책이라 본문을 읽을 수 없습니다")
        opf_path = ""
        container = pkg.xml("META-INF/container.xml", required=False)
        for el in (container.iter() if container is not None else []):
            if _ln(el.tag) == "rootfile" and el.get("full-path"):
                media = el.get("media-type") or ""
                if not media or "oebps-package" in media:
                    opf_path = unquote(el.get("full-path") or "").lstrip("/")
                    break
        if not opf_path or not pkg.find(opf_path):
            opf_path = next((n for n in pkg.names() if n.lower().endswith(".opf")), "")
        if not opf_path:
            raise _fail("epub", "책의 차례 정보(OPF)를 찾지 못했습니다")
        opf = pkg.xml(opf_path)
        base = posixpath.dirname(opf_path)
        title = ""
        meta = _find(opf, "metadata")
        for el in (meta.iter() if meta is not None else []):
            if _ln(el.tag) == "title" and (el.text or "").strip():
                title = _one_line(el.text or "")
                break
        manifest: Dict[str, Tuple[str, str]] = {}
        for el in opf.iter():
            if _ln(el.tag) == "item" and el.get("id"):
                manifest[el.get("id") or ""] = (_resolve(base, el.get("href") or ""), (el.get("media-type") or "").lower())
        spine = [el.get("idref") or "" for el in opf.iter() if _ln(el.tag) == "itemref"]
        if not spine:  # 읽는 순서(spine)가 빠진 책 — 목록(manifest) 순서로
            spine = list(manifest)
        chunks: List[str] = [f"# {title}"] if title else []
        offset = 1 if title else 0
        for idref in spine:
            item = manifest.get(idref)
            if not item:
                continue
            href, media = item
            if media not in _EPUB_HTML_TYPES and not href.lower().endswith((".xhtml", ".html", ".htm")):
                continue
            data = pkg.read(href, required=False)
            if data is None:
                continue
            chapter = _html_convert(_decode_markup(data)[0], heading_offset=offset)[0]
            if chapter.strip():
                chunks.append(chapter.strip())
    return _finish("\n\n".join(chunks)), "epub-stdlib"


# ── .rtf (vendor/striprtf) ────────────────────────────────────────────────
_DBCS = frozenset({"cp932", "gbk", "cp949", "cp950", "johab", "big5", "euc_kr", "shift_jis"})
_RTF_BULLET_RE = re.compile("^[\u2022\u25e6\u25aa\u25cf\u00b7\uf0b7\uf0a7\uf076\uf0d8]\\s*", re.M)
_RTF_LINE_RE = re.compile(r"(?<!\\)\\line(?![A-Za-z])\s?")


def _codec_name(name: str) -> Optional[str]:
    try:
        return codecs.lookup(name).name
    except LookupError:
        return None


def _load_striprtf():  # noqa: ANN202 — 모듈을 돌려준다
    vendor = str(Path(__file__).resolve().parent / "vendor")
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    try:
        from striprtf import striprtf as module  # type: ignore[import-not-found]  # noqa: PLC0415
    except ImportError as exc:
        raise _fail("rtf", "스킬 안의 RTF 읽기 도구(vendor/striprtf)를 찾지 못했습니다") from exc
    return module


def _rtf_codec(raw: bytes) -> str:
    """문서가 밝힌 코드 페이지(\\ansicpgN) — striprtf 에 encoding 으로 넘길 값."""
    head = raw[:8192]
    match = re.search(rb"\\ansicpg(\d{1,5})", head)
    if match:
        page = int(match.group(1))
        codec = _codec_name({1361: "johab", 10003: "cp949", 65001: "utf-8"}.get(page, f"cp{page}"))
        if codec:
            return codec
    if re.search(rb"\\mac(?![A-Za-z])", head):
        return "mac_roman"
    if re.search(rb"\\pca(?![A-Za-z])", head):
        return "cp850"
    if re.search(rb"\\pc(?![A-Za-z])", head):
        return "cp437"
    return "cp1252"


def _rtf_source(raw: bytes, codec: str) -> str:
    """RTF 는 보통 7비트지만, 날 바이트로 한글을 쓴 파일도 있어 밝힌 코드 페이지로 먼저 푼다."""
    if raw.isascii():
        return raw.decode("ascii")
    if b"\\bin" in raw:  # 그림 이진 자료 — 바이트 수를 지켜야 하므로 1:1 로
        return raw.decode("latin-1")
    for enc in (codec, "utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("latin-1")


def _rtf_font_span(text: str) -> Optional[Tuple[int, int]]:
    start = re.search(r"\{[^{}]*\\fonttbl", text)
    if not start:
        return None
    depth = 1
    for brace in re.finditer(r"(?<!\\)[{}]", text[start.end():]):
        depth += 1 if brace.group() == "{" else -1
        if depth == 0:
            return start.start(), start.end() + brace.end()
    return start.start(), len(text)


def _rtf_charsets(text: str) -> Set[int]:
    span = _rtf_font_span(text)
    if not span:
        return set()
    return {int(m.group(1)) for m in re.finditer(r"\\fcharset(\d+)", text[span[0]:span[1]])}


def _rtf_neutralize(text: str, which: Set[int]) -> str:
    """글꼴 표의 \\fcharsetN 을 \\fcharset1(기본)로 — striprtf 가 그 글꼴의 \\'xx 를 문서 코드 페이지로 풀게 한다."""
    span = _rtf_font_span(text)
    if not span or not which:
        return text
    start, end = span
    table = re.sub(r"\\fcharset(\d+)",
                   lambda m: "\\fcharset1" if int(m.group(1)) in which else m.group(0), text[start:end])
    return text[:start] + table + text[end:]


def _list_kind(line: str) -> str:
    # 번호 문단('2. 이번 주 적용')은 묶지 않는다 — 제목 같은 번호 문단과 번호 목록이 한 목록으로 이어져 번호가 바뀐다.
    return "-" if line.startswith("- ") else ""


def _rtf_tidy(text: str) -> str:
    """striprtf 결과 다듬기 — 문단 사이 빈 줄, 표 행('칸|칸|') → 파이프 표, 이어지는 목록은 한 덩어리."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xad", "").replace(" ", " ")
    text = text.replace("\t", " ")
    blocks: List[str] = []
    rows: List[List[str]] = []

    def flush_rows() -> None:
        if not rows:
            return
        if max(len(row) for row in rows) >= 2:
            blocks.append(_pipe_table(rows))
        else:  # 칸 하나짜리 표 = 글 상자
            blocks.extend(row[0] for row in rows if row and row[0])
        rows.clear()

    for raw in text.split("\n"):
        line = raw.strip()
        if line.endswith("|"):  # striprtf 는 \cell 을 '|', \row 를 줄바꿈으로 쓴다
            rows.append([cell.replace(" ", " ").strip() for cell in line[:-1].split("|")])
            continue
        flush_rows()
        if not line:
            continue
        line = _RTF_BULLET_RE.sub("- ", line).replace(" ", "\n")
        kind = _list_kind(line)
        if kind and blocks and _list_kind(blocks[-1].rsplit("\n", 1)[-1]) == kind:
            blocks[-1] += "\n" + line  # 이어지는 목록은 한 덩어리로
        else:
            blocks.append(line)
    flush_rows()
    return "\n\n".join(block for block in blocks if block)


@_reader("rtf")
def read_rtf(path: Path) -> Tuple[str, str]:
    """RTF — 스킬 안 striprtf 로. \\ansicpg949 + \\'xx(cp949) 와 \\uN? 이스케이프를 모두 한글로 푼다."""
    raw = _read_limited(path, "rtf")
    if not raw.lstrip(b"\xef\xbb\xbf \t\r\n")[:5] == b"{\\rtf":
        raise _fail("rtf", "RTF 형식이 아닙니다(파일 첫머리에 '{\\rtf' 표시가 없습니다)")
    codec = _rtf_codec(raw)
    source = _rtf_source(raw, codec)
    # 수동 줄바꿈(\line)은 문단(\par)과 구별해 두었다가 문단 안 줄바꿈으로 되살린다.
    source = _RTF_LINE_RE.sub(lambda _m: "{\\uc0\\u8232 }", source)
    module = _load_striprtf()
    charset_map: Dict[int, str] = getattr(module, "charset_map", {})
    missing = {n for n in _rtf_charsets(source) if charset_map.get(n) and not _codec_name(charset_map[n])}
    source = _rtf_neutralize(source, missing)  # 파이썬에 없는 코덱(mac_korean 등)으로 풀다 멈추지 않게
    text = module.rtf_to_text(source, encoding=codec, errors="replace")
    if codec in _DBCS and _mojibake_hits(text) >= 3:
        # \ansicpg949 인데 글꼴 표가 \fcharset0(서유럽)이라 한글 \'xx 가 'ÇÑ±Û' 처럼 깨진 경우 — 한 번 더
        retry = module.rtf_to_text(_rtf_neutralize(source, {0}), encoding=codec, errors="replace")
        if _mojibake_hits(retry) < _mojibake_hits(text) and _cjk_count(retry) > _cjk_count(text):
            text = retry
    return _finish(_rtf_tidy(text)), "rtf-striprtf"


# ── .doc (맥 textutil) ────────────────────────────────────────────────────
def _find_textutil() -> Optional[str]:
    if sys.platform != "darwin":
        return None
    found = shutil.which("textutil")
    if found:
        return found
    return "/usr/bin/textutil" if os.path.exists("/usr/bin/textutil") else None


@_reader("doc")
def read_doc(path: Path) -> Tuple[str, str]:
    """옛 워드 .doc — 맥은 textutil 로 변환, 그 밖에서는 .docx 로 저장하라는 안내.

    이름만 .doc 인 RTF·HTML·.docx 파일은 어느 컴퓨터에서나 해당 읽기 함수로 읽는다.
    """
    head = _peek(path, 4096)
    stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if stripped.startswith(b"{\\rtf"):
        return read_rtf(path)
    if head.startswith(b"PK\x03\x04"):
        return read_docx(path)
    low = stripped[:2048].lower()
    if low.startswith(b"<") and (b"<html" in low or b"<!doctype html" in low or b"<meta" in low):
        return read_html(path)
    tool = _find_textutil()
    if not tool:
        raise DocumentReadError(_DOC_ELSEWHERE)
    source = os.path.abspath(str(path))  # '-' 로 시작하는 이름이 옵션으로 읽히지 않게

    def convert(fmt: str) -> "subprocess.CompletedProcess[str]":
        return subprocess.run([tool, "-convert", fmt, "-encoding", "UTF-8", "-stdout", source],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=DOC_TIMEOUT)

    try:
        # HTML 로 받으면 문단·표가 살아 있다(txt 는 표 칸이 한 줄씩 흩어진다). 안 되면 txt 로.
        proc = convert("html")
        if proc.returncode == 0 and proc.stdout.strip():
            text = _html_convert(proc.stdout)[0]
            if text.strip():
                return _finish(text), "doc-textutil"
        proc = convert("txt")
    except subprocess.TimeoutExpired as exc:
        raise _fail("doc", f"변환이 {DOC_TIMEOUT}초 안에 끝나지 않았습니다") from exc
    except OSError as exc:
        raise _fail("doc", f"맥의 textutil 을 실행하지 못했습니다({exc})") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip().splitlines()
        raise _fail("doc", "맥의 textutil 이 이 파일을 열지 못했습니다" + (f"({detail[0][:160]})" if detail else ""))
    lines = [line.strip() for line in proc.stdout.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return _finish("\n\n".join(line for line in lines if line)), "doc-textutil"


# ── 추출 품질 진단 ────────────────────────────────────────────────────────
_HANGUL_RE = re.compile("[\uac00-\ud7a3]")
_GAP_RE = re.compile("[\uac00-\ud7a3][ \t\u00a0\u3000]+(?=[\uac00-\ud7a3])")
_CJK_RE = re.compile("[\uac00-\ud7a3\u3040-\u30ff\u4e00-\u9fff]")
# UTF-8 한글(EA–ED + 이어지는 바이트 둘)을 Latin-1/cp1252 로 읽은 모양: 'ì£¼ì\x9d¼'
_UTF8_AS_LATIN_RE = re.compile(
    "[\u00ea-\u00ed][\u0080-\u00bf\u20ac\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039"
    "\u0152\u017d\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\u017e\u0178]{2}")
# cp949 한글(앞 바이트 B0–C8, 뒤 바이트 A1–FE)을 Latin-1 로 읽은 모양: 'ÁÖÀÏ'
_CP949_AS_LATIN_RE = re.compile("[\u00b0-\u00c8][\u00a1-\u00fe]")
_DIST_MARK_RE = re.compile(r"배포용\s*문서")
_DIST_LINE_RE = re.compile(r"[^\n]*(?:배포용|상위\s*버전|전용\s*뷰어|원래\s*문서의\s*내용이\s*사라|문서를\s*읽으려면)[^\n]*")


def _count(pattern: "re.Pattern[str]", text: str) -> int:
    """맞는 곳의 수 — 큰 글에서도 목록을 만들지 않고 센다."""
    return pattern.subn("", text)[1]


def _mojibake_hits(text: str) -> int:
    return _count(_UTF8_AS_LATIN_RE, text) + _count(_CP949_AS_LATIN_RE, text)


def _cjk_count(text: str) -> int:
    return _count(_CJK_RE, text)


def _distribution_only(text: str) -> bool:
    """한글 '배포용 문서' 안내문만 있고 본문이 없는가."""
    if not _DIST_MARK_RE.search(text):
        return False
    rest = _DIST_LINE_RE.sub(" ", text)
    rest = re.sub(r"\(?\s*주의\s*!?[^\n)]*\)?", " ", rest)
    return len(re.sub(r"[\W_]+", "", rest)) < 40


def text_quality(text: str) -> dict:
    """추출한 글이 멀쩡한지 숫자로 본다.

    - hangul: 한글 음절(U+AC00–U+D7A3) 수
    - space_ratio: 한글 음절 사이 띄어쓰기 수 ÷ 한글 수 (한글 200자 미만이면 None).
      보통 한국어 글은 0.22–0.26, 띄어쓰기가 사라진 PDF 추출은 0.003–0.04 로 재 보았다.
    - replacement_chars: U+FFFD 수 · lone_surrogates: 짝 잃은 대리 문자 수
    - mojibake: UTF-8/CP949 를 Latin-1 로 읽은 흔적이 많고 한글이 적은가
    - distribution_only: 한글 '상위 버전의 배포용 문서' 안내문만 있는가
    - flags: spacing_collapsed · replacement_chars · lone_surrogates · mojibake · distribution_only 가운데 해당하는 것
    """
    text = text or ""
    hangul = _count(_HANGUL_RE, text)
    gaps = _count(_GAP_RE, text)
    space_ratio = round(gaps / hangul, 4) if hangul >= 200 else None
    replacement = text.count("\ufffd")
    lone = _count(_SURROGATE_RE, text)
    hits = _mojibake_hits(text)
    mojibake = hits >= 5 and hits * 2 >= hangul
    distribution = _distribution_only(text)
    flags: List[str] = []
    if space_ratio is not None and space_ratio < 0.10:
        flags.append("spacing_collapsed")
    if text and replacement / len(text) > 0.005:
        flags.append("replacement_chars")
    if lone:
        flags.append("lone_surrogates")
    if mojibake:
        flags.append("mojibake")
    if distribution:
        flags.append("distribution_only")
    return {
        "chars": len(text),
        "hangul": hangul,
        "space_ratio": space_ratio,
        "replacement_chars": replacement,
        "lone_surrogates": lone,
        "mojibake": mojibake,
        "distribution_only": distribution,
        "flags": flags,
    }


READERS: Dict[str, Callable[[Path], Tuple[str, str]]] = {
    ".docx": read_docx,
    ".pptx": read_pptx,
    ".xlsx": read_xlsx,
    ".csv": read_csv,
    ".odt": read_odt,
    ".epub": read_epub,
    ".html": read_html,
    ".htm": read_html,
    ".rtf": read_rtf,
    ".doc": read_doc,
}
