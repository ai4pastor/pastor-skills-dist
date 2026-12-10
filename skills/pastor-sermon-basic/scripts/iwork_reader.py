#!/usr/bin/env python3
"""애플 Pages(.pages) 문서에서 글자를 꺼낸다 — 표준 라이브러리만 쓴다(설치 없음).

    from iwork_reader import read_pages, preview_pdf
    text, method, warnings = read_pages(Path("설교.pages"))

읽는 형식
- Pages 5(2013) 이후 — 파일 하나(zip, 대부분) 또는 꾸러미 폴더. 글은 Index/*.iwa 에 있다(꾸러미는 Index.zip 안).
  IWA = [머리 4바이트(종류 0 · 길이 24비트 리틀 엔디언) + Snappy 블록(CRC 없음)] 의 이음.
  푼 내용 = [varint 길이 + ArchiveInfo + 본문들] 의 반복(protobuf). 글은 TSWP.StorageArchive(형 2001·2005)의
  kind(1번 칸 — BODY 0 · HEADER 1 · FOOTNOTE 2 · TEXTBOX 3 …, 칸이 없으면 TEXTBOX)와 text(3번 칸, 여러 번).
  출처: github.com/obriensp/iWorkFileFormat — Docs/index.md · TSWPArchives.proto · MessageTypes/Common.json.
  공동 편집 기록(OperationStorage.iwa)처럼 다른 압축(LZFSE, 머리 'bvx')을 쓰는 조각은 글이 없어 건너뛴다.
- Pages '09 까지 — index.xml(.gz)의 sf:text-storage → sf:p
- 둘 다 글이 없으면 옛 형식의 QuickLook/Preview.pdf 를 preview_pdf() 로 넘긴다(읽기는 extract_text 의 PDF 경로).

돌려주는 글: 본문 → 글상자 → 맨 끝 `## 각주`. 문단 사이에 빈 줄 하나, 끝에 줄바꿈 하나.
머리말·꼬리말·메모·표는 읽지 않는다 — 표에 글이 있으면 경고(pages_tables)를 함께 돌려준다.
암호가 걸린 문서는 읽지 못한다(암호를 없애거나 Word 로 내보내 달라는 안내).

지키는 약속 — 원본은 읽기만 한다 · 네트워크를 쓰지 않는다 · 표준 출력에 찍지 않는다 ·
zip 안 파일 하나 64MB · 문서 하나 512MB · 풀어 낸 IWA 합계 256MB 까지만 읽는다 ·
실패는 한국어 안내가 담긴 DocumentReadError(RuntimeError)로 알린다.
"""
from __future__ import annotations

import gzip
import io
import posixpath
import re
import unicodedata
import zipfile
import zlib
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

from doc_readers import DocumentReadError, MAX_ARCHIVE_BYTES, MAX_MEMBER_BYTES, _fail, _parse_xml, fix_surrogates

KIND = "pages"
MAX_IWA_BYTES = 256 * 1024 * 1024    # 문서 하나에서 풀어 내는 IWA 합계

STORAGE_TYPES = frozenset({2001, 2005})   # TSWP.StorageArchive
TABLE_LIST_TYPE = 6005                    # TST.TableDataList — 표 칸의 값 목록(listType 1 = 글자)
STRING_LIST = 1
BODY, HEADER, FOOTNOTE, TEXTBOX, CELL = 0, 1, 2, 3, 5
DEFAULT_KIND = TEXTBOX                    # proto2 기본값 — kind 칸이 없으면 글상자
# 암호 걸린 꾸러미 맨 위에 생기는 파일(암호 힌트 · 암호 확인값)
ENCRYPTION_MARKERS = (".iwph", ".iwpv2", ".iwpv")

TABLES_WARNING = ("pages_tables: 이 문서의 표 안 글자는 읽지 않았습니다 — 표 내용이 필요하면 Pages에서 "
                  "'파일 → 다음으로 내보내기 → Word…'로 저장해 가져오세요.")


class IwaFormatError(ValueError):
    """IWA 조각을 풀 수 없음(다른 압축 · 암호 · 손상)."""


# ── Snappy · IWA ─────────────────────────────────────────────────────────
def _varint(buf: bytes, pos: int) -> Tuple[int, int]:
    result = 0
    shift = 0
    end = len(buf)
    while True:
        if pos >= end:
            raise IwaFormatError("varint 가 중간에 끊겼습니다")
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise IwaFormatError("varint 가 너무 깁니다")


def snappy_block(data: bytes, limit: int = MAX_IWA_BYTES) -> bytes:
    """Snappy 블록 하나(앞머리 varint = 풀린 길이)를 푼다. 길이·거리를 모두 검사한다."""
    total, pos = _varint(data, 0)
    if total > limit:
        raise IwaFormatError("풀린 크기가 너무 큽니다")
    out = bytearray()
    end = len(data)
    while pos < end:
        tag = data[pos]
        pos += 1
        kind = tag & 3
        if kind == 0:  # 글자 그대로(literal)
            length = tag >> 2
            if length >= 60:
                extra = length - 59
                if pos + extra > end:
                    raise IwaFormatError("literal 길이가 끊겼습니다")
                length = int.from_bytes(data[pos:pos + extra], "little")
                pos += extra
            length += 1
            if pos + length > end or len(out) + length > total:
                raise IwaFormatError("literal 이 범위를 넘습니다")
            out += data[pos:pos + length]
            pos += length
            continue
        if kind == 1:
            if pos >= end:
                raise IwaFormatError("copy 가 끊겼습니다")
            length = ((tag >> 2) & 7) + 4
            offset = ((tag >> 5) << 8) | data[pos]
            pos += 1
        elif kind == 2:
            if pos + 2 > end:
                raise IwaFormatError("copy 가 끊겼습니다")
            length = (tag >> 2) + 1
            offset = int.from_bytes(data[pos:pos + 2], "little")
            pos += 2
        else:
            if pos + 4 > end:
                raise IwaFormatError("copy 가 끊겼습니다")
            length = (tag >> 2) + 1
            offset = int.from_bytes(data[pos:pos + 4], "little")
            pos += 4
        if offset <= 0 or offset > len(out) or len(out) + length > total:
            raise IwaFormatError("copy 거리가 잘못됐습니다")
        start = len(out) - offset
        if offset >= length:
            out += out[start:start + length]
        else:  # 겹치는 복사 — 앞 조각이 되풀이된다
            pattern = bytes(out[start:])
            out += (pattern * (length // offset + 1))[:length]
    if len(out) != total:
        raise IwaFormatError("풀린 길이가 머리글과 다릅니다")
    return bytes(out)


def iwa_decompress(data: bytes, limit: int = MAX_IWA_BYTES) -> bytes:
    """IWA 조각 이음을 푼다. 머리가 0(Snappy)·1(압축 없음)이 아니면 IwaFormatError."""
    out = bytearray()
    pos = 0
    end = len(data)
    while pos < end:
        if pos + 4 > end:
            raise IwaFormatError("조각 머리가 끊겼습니다")
        ctype = data[pos]
        length = int.from_bytes(data[pos + 1:pos + 4], "little")
        chunk = data[pos + 4:pos + 4 + length]
        if len(chunk) != length:
            raise IwaFormatError("조각이 끊겼습니다")
        pos += 4 + length
        if ctype == 0:
            out += snappy_block(chunk, limit - len(out))
        elif ctype == 1:
            out += chunk
        else:
            raise IwaFormatError(f"모르는 조각 종류({ctype})")
        if len(out) > limit:
            raise IwaFormatError("풀린 크기가 너무 큽니다")
    return bytes(out)


# ── protobuf (필요한 만큼만) ─────────────────────────────────────────────
def fields(buf: bytes) -> Iterator[Tuple[int, int, object]]:
    """protobuf 칸을 (번호, 형, 값)으로 — 값은 정수 또는 bytes. 묶음(group) 형은 오류."""
    pos = 0
    end = len(buf)
    while pos < end:
        key, pos = _varint(buf, pos)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _varint(buf, pos)
            yield number, wire, value
        elif wire == 1:
            if pos + 8 > end:
                raise IwaFormatError("칸이 끊겼습니다")
            yield number, wire, int.from_bytes(buf[pos:pos + 8], "little")
            pos += 8
        elif wire == 2:
            size, pos = _varint(buf, pos)
            if pos + size > end:
                raise IwaFormatError("칸이 끊겼습니다")
            yield number, wire, buf[pos:pos + size]
            pos += size
        elif wire == 5:
            if pos + 4 > end:
                raise IwaFormatError("칸이 끊겼습니다")
            yield number, wire, int.from_bytes(buf[pos:pos + 4], "little")
            pos += 4
        else:
            raise IwaFormatError(f"모르는 칸 형({wire})")


def iwa_objects(raw: bytes) -> Iterator[Tuple[int, bytes]]:
    """(메시지 형, 본문) 차례로. 깨진 곳을 만나면 그 조각은 거기서 멈춘다(다시 맞출 수 없다)."""
    pos = 0
    end = len(raw)
    try:
        while pos < end:
            size, pos = _varint(raw, pos)
            if pos + size > end:
                return
            infos: List[Tuple[int, int]] = []
            for number, wire, value in fields(raw[pos:pos + size]):
                if number == 2 and wire == 2:  # MessageInfo
                    mtype = mlen = 0
                    for n2, w2, v2 in fields(value):  # type: ignore[arg-type]
                        if n2 == 1 and w2 == 0:
                            mtype = int(v2)  # type: ignore[arg-type]
                        elif n2 == 3 and w2 == 0:
                            mlen = int(v2)  # type: ignore[arg-type]
                    infos.append((mtype, mlen))
            pos += size
            for mtype, mlen in infos:
                if pos + mlen > end:
                    return
                yield mtype, raw[pos:pos + mlen]
                pos += mlen
    except IwaFormatError:
        return


def storage_text(payload: bytes) -> Tuple[int, str]:
    """TSWP.StorageArchive → (kind, 글)."""
    kind = DEFAULT_KIND
    parts: List[str] = []
    for number, wire, value in fields(payload):
        if number == 1 and wire == 0:
            kind = int(value)  # type: ignore[arg-type]
        elif number == 3 and wire == 2:
            parts.append(bytes(value).decode("utf-8", "replace"))  # type: ignore[arg-type]
    return kind, "".join(parts)


_LETTER_RE = re.compile(r"[A-Za-z0-9\uac00-\ud7a3\u3131-\u318e\u4e00-\u9fff]")


def table_has_text(payload: bytes) -> bool:
    """TST.TableDataList 가 글자 목록(listType 1)이고 글이 든 칸(ListEntry.string = 3번)이 있는가.

    서식·스타일·수식 목록(listType 2·4·3 …)에는 글자 칸이 없다 — 빈 표만 있는 문서에 알림이 뜨지 않게 가른다.
    """
    try:
        items = list(fields(payload))
        if not any(n == 1 and w == 0 and v == STRING_LIST for n, w, v in items):
            return False
        for number, wire, value in items:
            if number != 3 or wire != 2:
                continue
            for n2, w2, v2 in fields(bytes(value)):  # type: ignore[arg-type]
                if n2 == 3 and w2 == 2 and _LETTER_RE.search(bytes(v2).decode("utf-8", "replace")):  # type: ignore[arg-type]
                    return True
    except IwaFormatError:
        return False
    return False


# ── 꾸러미 열기 (zip 파일 · 폴더) ─────────────────────────────────────────
class _Budget:
    def __init__(self) -> None:
        self.left = MAX_ARCHIVE_BYTES

    def take(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise _fail(KIND, "압축을 푼 전체 크기가 너무 큽니다(문서 하나에 512MB까지만 읽습니다)")


def _too_big(name: str) -> DocumentReadError:
    return _fail(KIND, f"문서 안 '{name}' 부분이 너무 큽니다(한 부분에 64MB까지만 읽습니다)")


def _zip_read(zf: zipfile.ZipFile, info: zipfile.ZipInfo, budget: _Budget) -> bytes:
    if info.file_size > MAX_MEMBER_BYTES:
        raise _too_big(info.filename)
    try:
        with zf.open(info) as handle:
            data = handle.read(MAX_MEMBER_BYTES + 1)
    except NotImplementedError as exc:
        raise _fail(KIND, "이 파일이 쓰는 압축 방식을 읽을 수 없습니다") from exc
    except RuntimeError as exc:  # 압축 자체에 암호
        if isinstance(exc, DocumentReadError):
            raise
        raise _fail(KIND, "압축 안의 파일에 암호가 걸려 있습니다") from exc
    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
        raise _fail(KIND, f"압축 안의 '{info.filename}' 부분이 손상되었습니다({exc})") from exc
    if len(data) > MAX_MEMBER_BYTES:  # 머리글의 크기 표시를 믿지 않는다(압축 폭탄)
        raise _too_big(info.filename)
    budget.take(len(data))
    return data


class _Parts:
    """Pages 꾸러미에서 읽은 부분 — IWA 조각 · '09 XML · 미리보기 PDF 이름 · 암호 표시."""

    def __init__(self) -> None:
        self.iwa: List[Tuple[str, bytes]] = []
        self.xml: Optional[Tuple[str, bytes]] = None
        self.preview: Optional[str] = None
        self.encrypted = False


def _is_zip(path: Path) -> bool:
    with open(path, "rb") as handle:
        return handle.read(4) == b"PK\x03\x04"


def _gather_names(names: List[str], read: Callable[[str], bytes], parts: _Parts, budget: _Budget) -> None:
    lower: Dict[str, str] = {}
    for name in names:
        key = name.replace("\\", "/").lstrip("/")
        lower.setdefault(key.lower(), name)
        if posixpath.basename(key).lower().startswith(ENCRYPTION_MARKERS):
            parts.encrypted = True
    for name in names:
        if name.lower().endswith(".iwa"):
            parts.iwa.append((name, read(name)))
    inner = lower.get("index.zip")
    if inner is not None:
        try:
            with zipfile.ZipFile(io.BytesIO(read(inner))) as zf:
                for info in zf.infolist():
                    if info.filename.lower().endswith(".iwa"):
                        parts.iwa.append((info.filename, _zip_read(zf, info, budget)))
        except zipfile.BadZipFile as exc:
            if not parts.iwa:
                raise _fail(KIND, "글이 든 부분(Index.zip)이 손상되었거나 암호가 걸려 있습니다") from exc
    for key in ("index.xml", "index.xml.gz"):
        if key in lower:
            parts.xml = (key, read(lower[key]))
            break
    parts.preview = lower.get("quicklook/preview.pdf")


def _gather(path: Path) -> _Parts:
    parts = _Parts()
    budget = _Budget()
    if path.is_dir():
        files: Dict[str, Path] = {}
        for item in sorted(path.rglob("*")):
            if item.is_file():
                files[item.relative_to(path).as_posix()] = item

        def read_file(name: str) -> bytes:
            item = files[name]
            if item.stat().st_size > MAX_MEMBER_BYTES:
                raise _too_big(name)
            data = item.read_bytes()
            budget.take(len(data))
            return data

        _gather_names(list(files), read_file, parts, budget)
        return parts
    if not _is_zip(path):
        raise _fail(KIND, "Pages 문서의 모양(zip 꾸러미)이 아닙니다 — 손상되었거나 확장자만 .pages 인 다른 파일로 보입니다")
    try:
        zf = zipfile.ZipFile(str(path))
    except zipfile.BadZipFile as exc:
        raise _fail(KIND, "파일이 손상되었거나, 확장자만 .pages 인 다른 형식의 파일입니다") from exc
    with zf:
        _gather_names(zf.namelist(), lambda name: _zip_read(zf, zf.getinfo(name), budget), parts, budget)
    return parts


def preview_pdf(path: Path) -> Optional[bytes]:
    """옛 Pages 문서 안의 미리보기 PDF(QuickLook/Preview.pdf) — 없으면 None. 글을 못 꺼냈을 때만 쓴다."""
    path = Path(path)
    budget = _Budget()
    try:
        if path.is_dir():
            item = path / "QuickLook" / "Preview.pdf"
            if item.is_file() and item.stat().st_size <= MAX_MEMBER_BYTES:
                return item.read_bytes()
            return None
        if not _is_zip(path):
            return None
        with zipfile.ZipFile(str(path)) as zf:
            for info in zf.infolist():
                if info.filename.replace("\\", "/").lower() == "quicklook/preview.pdf":
                    return _zip_read(zf, info, budget)
    except (OSError, zipfile.BadZipFile, DocumentReadError):
        return None
    return None


# ── 글 다듬기 ─────────────────────────────────────────────────────────────
# 문단·쪽·단·구역 나눔 → 문단 경계 · 문단 안 줄바꿈 → 한 줄 바꿈 · 개체 자리(U+FFFC)·제어 문자는 뺀다
_PARA_CHARS = ("\u2029", "\x04", "\x05", "\x0c", "\r")
_SOFT_CHARS = ("\u2028", "\x0b")
_DROP_RE = re.compile("[\ufffc\x00-\x08\x0e-\x1f\x7f]")


def paragraphs(text: str) -> List[str]:
    text = fix_surrogates(text or "")
    for ch in _PARA_CHARS:
        text = text.replace(ch, "\n")
    for ch in _SOFT_CHARS:
        text = text.replace(ch, "\u2028")
    text = _DROP_RE.sub("", text)
    out: List[str] = []
    for para in text.split("\n"):
        lines = [line.strip(" \t\u00a0") for line in para.split("\u2028")]
        para = "\n".join(line for line in lines if line)
        if para:
            out.append(para)
    return out


def _compose(body: List[str], boxes: List[str], notes: List[str]) -> str:
    blocks = list(body)
    seen = set()
    for box in boxes:
        key = re.sub(r"\s+", "", box)
        if not key or key in seen:
            continue
        seen.add(key)
        blocks.extend(paragraphs(box))
    note_lines = [" ".join(paragraphs(note)) for note in notes]
    note_lines = [line for line in note_lines if line]
    if note_lines:
        blocks.append("## 각주")
        blocks.append("\n".join(f"- {line}" for line in note_lines))
    text = unicodedata.normalize("NFC", "\n\n".join(blocks)).strip()
    return text + "\n" if text else ""


# ── Pages 5 이후 (IWA) ────────────────────────────────────────────────────
def _iwa_order(item: Tuple[str, bytes]) -> Tuple[int, str]:
    return (0 if posixpath.basename(item[0].replace("\\", "/")) == "Document.iwa" else 1, item[0])


def _read_iwa(parts: _Parts) -> Tuple[str, List[str]]:
    body: List[str] = []
    boxes: List[str] = []
    notes: List[str] = []
    tables = False
    used = 0
    doc_seen = doc_ok = False
    doc_head = b""
    for name, blob in sorted(parts.iwa, key=_iwa_order):
        is_doc = posixpath.basename(name.replace("\\", "/")) == "Document.iwa"
        doc_seen = doc_seen or is_doc
        try:
            raw = iwa_decompress(blob, MAX_IWA_BYTES - used)
        except IwaFormatError:
            if is_doc:
                doc_head = blob[:4]
            continue  # 공동 편집 기록(LZFSE) 같은 조각 — 글이 없다
        used += len(raw)
        if is_doc:
            doc_ok = True
        for mtype, payload in iwa_objects(raw):
            if mtype in STORAGE_TYPES:
                try:
                    kind, text = storage_text(payload)
                except IwaFormatError:
                    continue
                if kind == BODY:
                    body.extend(paragraphs(text))
                elif kind == TEXTBOX:
                    boxes.append(text)
                elif kind == FOOTNOTE:
                    notes.append(text)
                elif kind == CELL and _LETTER_RE.search(text):
                    tables = True  # 서식 있는 표 칸
            elif mtype == TABLE_LIST_TYPE and not tables:
                tables = table_has_text(payload)
    if doc_seen and not doc_ok:
        if parts.encrypted:
            raise _fail(KIND, "암호가 걸린 문서입니다")
        if doc_head.startswith(b"bvx"):
            raise _fail(KIND, "새 압축 방식(LZFSE)으로 저장된 문서라 아직 읽지 못합니다")
        raise _fail(KIND, "본문 부분(Document.iwa)이 손상되었거나 아직 모르는 형식입니다")
    warnings = [TABLES_WARNING] if tables else []
    return _compose(body, boxes, notes), warnings


# ── Pages '09 (index.xml) ────────────────────────────────────────────────
def _ln(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _attr(el, name: str) -> str:
    for key, value in el.attrib.items():
        if _ln(key) == name:
            return value or ""
    return ""


_XML_BREAKS = {"br", "lnbr", "crbr", "intratopicbr", "pgbr", "sectbr", "layoutbr", "contbr"}


def _xml_paragraph(p, notes: List[str]) -> str:
    buf: List[str] = []

    def walk(el) -> None:
        if el.text:
            buf.append(el.text)
        for child in el:
            name = _ln(child.tag)
            if name == "footnote":
                found: List[str] = []
                _xml_collect(child, found, [])
                if found:
                    notes.append(" ".join(found))
            elif name == "tab":
                buf.append("\t")
            elif name in _XML_BREAKS:
                buf.append("\u2028")
            elif name not in ("attachment-ref", "link-ref"):
                walk(child)
            if child.tail:
                buf.append(child.tail)

    walk(p)
    return "".join(buf)


def _xml_collect(el, paras: List[str], notes: List[str]) -> None:
    """el 아래의 sf:p 를 문서 차례로 — 각주 안의 문단은 notes 로."""
    for child in el:
        name = _ln(child.tag)
        if name == "p":
            paras.extend(paragraphs(_xml_paragraph(child, notes)))
        elif name == "footnote":
            found: List[str] = []
            _xml_collect(child, found, [])
            if found:
                notes.append(" ".join(found))
        else:
            _xml_collect(child, paras, notes)


def _read_xml09(name: str, data: bytes) -> str:
    if name.endswith(".gz"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
                data = handle.read(MAX_MEMBER_BYTES + 1)
        except (OSError, EOFError, zlib.error) as exc:
            raise _fail(KIND, f"문서 안 '{name}' 부분이 손상되었습니다") from exc
        if len(data) > MAX_MEMBER_BYTES:
            raise _too_big(name)
    root = _parse_xml(data, KIND, "index.xml")
    storages = [el for el in root.iter() if _ln(el.tag) == "text-storage"]
    targets = [el for el in storages if _attr(el, "kind").lower() == "body"]
    if not targets:
        targets = [el for el in storages if _attr(el, "kind").lower() not in ("header", "footer")]
    paras: List[str] = []
    notes: List[str] = []
    for el in targets or [root]:
        _xml_collect(el, paras, notes)
    return _compose(paras, [], notes)


# ── 입구 ──────────────────────────────────────────────────────────────────
def _read(path: Path) -> Tuple[str, str, List[str]]:
    parts = _gather(path)
    if parts.iwa:
        text, warnings = _read_iwa(parts)
        if text.strip() or parts.xml is None:
            return text, "pages-iwa", warnings
    if parts.xml is not None:
        return _read_xml09(*parts.xml), "pages-xml09", []
    if parts.encrypted:
        raise _fail(KIND, "암호가 걸린 문서입니다")
    if parts.preview:
        return "", "pages-preview", []  # 글은 호출하는 쪽이 미리보기 PDF 로 읽는다
    raise _fail(KIND, "Pages 문서 안에서 글이 든 부분(Index)을 찾지 못했습니다")


def read_pages(path: Path) -> Tuple[str, str, List[str]]:
    """Pages 문서 → (글, 방식, 경고). 방식 — pages-iwa · pages-xml09 · pages-preview(글 없음, 미리보기 PDF 만)."""
    path = Path(path)
    try:
        return _read(path)
    except DocumentReadError:
        raise
    except FileNotFoundError as exc:
        raise DocumentReadError(f"파일을 찾을 수 없습니다({path.name}). 파일이 옮겨졌거나 이름이 "
                                "바뀌지 않았는지 확인해 주세요.") from exc
    except PermissionError as exc:
        raise _fail(KIND, "파일을 열 권한이 없습니다(다른 프로그램에서 열려 있으면 닫고 다시 시도해 주세요)") from exc
    except MemoryError as exc:
        raise _fail(KIND, "파일이 너무 커서 메모리가 부족합니다") from exc
    except Exception as exc:  # noqa: BLE001 — 목회자 화면에 파이썬 오류 대신 안내를 보인다
        detail = (str(exc).strip().splitlines() or [""])[0][:160]
        name = type(exc).__name__
        raise _fail(KIND, f"예상하지 못한 문제가 생겼습니다({name}{': ' + detail if detail else ''})") from exc
