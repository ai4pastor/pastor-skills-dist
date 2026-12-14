#!/usr/bin/env python3
"""애플 Pages(.pages)·키노트(.key) 문서에서 글자를 꺼낸다 — 표준 라이브러리만 쓴다(설치 없음).

    from iwork_reader import read_keynote, read_pages, preview_pdf
    text, method, warnings = read_pages(Path("설교.pages"))
    text, method, warnings = read_keynote(Path("강의.key"))

Pages 읽는 형식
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

키노트 읽는 형식 (read_keynote)
- 키노트 6(2013) 이후 — Pages 와 같은 IWA·꾸러미. 슬라이드 하나가 Index/Slide-*.iwa 하나다.
  순서: Document.iwa 의 KN.ShowArchive(형 2) → slideTree(3번 칸, 품은 KN.SlideTreeArchive) → slides(2번 칸, 지금 판)
  또는 rootSlideNode(1번 칸, 2013 판 — children 1번 칸을 깊이 우선으로) → KN.SlideNodeArchive(형 4 — slide 2번 ·
  건너뜀 isSkipped 4번, 2013 판 이름 isHidden) → KN.SlideArchive(형 5·6).
  보이는 글: owned_drawables(7번)·drawables_z_order(42번) 차례의 글상자(TSWP.ShapeInfoArchive 형 2011 — owned_storage 4번,
  옛 판 containedStorage 2번) · 자리표시자(KN.PlaceholderArchive 형 7·12 — super 1번 안의 같은 칸, kind 1 = 쪽 번호 자리는 뺀다)
  · 묶음(TSD.GroupArchive 형 3008 — children 2번). 제목·본문 자리(5·6번)는 그리기 목록에 있을 때만 보인다 — 숨긴 자리에
  남은 글은 읽지 않는다(실제 덱 다섯 개로 확인).
  발표자 노트: note(27번) → KN.NoteArchive(형 15) → containedStorage(1번) → 저장소(kind 4 = NOTE) — 슬라이드 글(kind 3)과 따로.
  마스터(TemplateSlide-*·MasterSlide-*.iwa)는 읽지 않는다. 순서를 못 정하면 Slide*.iwa 파일 이름(번호) 순서 + 경고(keynote_order).
  출처: github.com/obriensp/iWorkFileFormat — KNArchives.proto · TSWPArchives.proto · MessageTypes/Keynote.json(2013 판),
  github.com/psobot/keynote-parser — protos/versions/14.5/KNArchives.proto · TSWPArchives.proto(slides 2번 · isSkipped ·
  owned_storage 4번 · drawables_z_order 42번). 노트의 kind 4 · 건너뜀 4번 칸 · 숨긴 자리표시자는 키노트 16.0 으로 만든 시험 덱으로 확인.
- 키노트 '09 까지 — index.apxl(.gz)의 key:slide-list → key:slide 차례. 제목·본문·개체 자리와 page 의 sf:text-storage 가 본문,
  key:notes 가 노트(sf:sticky-note 메모·쪽 번호 자리·마스터는 뺀다). 구조는 Apache Tika 의 KeynoteContentHandler 와 그 시험 문서로
  확인했다. 건너뜀 표시는 '09 파일에서 찾지 못해(시험 문서에 없음) 이름에 hidden·skipped 가 든 속성이 참일 때만 붙인다.
- 돌려주는 글은 파워포인트 읽기(doc_readers.read_pptx)와 같은 모양 — `## 슬라이드 N`(건너뛴 슬라이드면 뒤에
  ` (건너뛴 슬라이드)`) + 본문(글상자마다 문단, 빈 줄로 나눔 · 글이 없으면 `(글자 없음)`) + `> 발표자 노트: …`(줄마다).
  거르는 것: 개체 자리(U+FFFC) · 쪽 번호만 든 글상자(「7 / 14」) · 세 장 이상이면서 절반 넘는 슬라이드에 되풀이되는
  짧은 글(꼬리말 — 슬라이드마다 빼고 맨 끝 `## 모든 슬라이드 꼬리말`에 한 번, 원문은 잃지 않는다).
  표 글자는 읽지 않고 경고(keynote_tables) · 글자 없는 슬라이드가 절반 이상이면 경고(keynote_no_text) ·
  글머리표·들여쓰기 수준은 옮기지 않는다(문단만). 어느 슬라이드에도 글이 없으면 빈 글을 돌려준다(부르는 쪽이 내보내기 안내).

지키는 약속 — 원본은 읽기만 한다 · 네트워크를 쓰지 않는다 · 표준 출력에 찍지 않는다 ·
zip 안 파일 하나 64MB · 문서 하나 512MB · 풀어 낸 IWA 합계 256MB 까지만 읽는다(키노트의 그림·영상은 읽지 않는다) ·
실패는 한국어 안내가 담긴 DocumentReadError(RuntimeError)로 알린다.
"""
from __future__ import annotations

import gzip
import io
import posixpath
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Set, Tuple

from doc_readers import (DocumentReadError, MAX_ARCHIVE_BYTES, MAX_MEMBER_BYTES, _ENTITY_RE, _NOTE_LABEL_RE,
                         _fail as _doc_fail, _finish, _parse_xml, _xml_bytes, fix_surrogates)

KIND = "pages"
KEY_KIND = "key"
_KEY_WHAT = "이 키노트 문서(.key)를"
_KEY_HOW = ("키노트에서 열어 '파일 → 다음으로 내보내기 → PowerPoint…'로 저장해 가져오세요(슬라이드 글이 그림 속에 있으면 "
            "'… → PDF…'로 저장하시면 글자 인식으로 읽을 수 있습니다). 암호가 걸린 문서는 먼저 '파일 → 암호 변경…'에서 "
            "'암호 제거'를 눌러 주세요.")
# 문서 종류마다 — (안내에 쓰는 이름, 확장자, 꾸러미 안 옛 XML 이름)
_LABELS = {KIND: ("Pages", ".pages", ("index.xml", "index.xml.gz")),
           KEY_KIND: ("키노트", ".key", ("index.apxl", "index.apxl.gz"))}


def _fail(kind: str, reason: str) -> DocumentReadError:
    """doc_readers._fail 과 같은 안내 — 키노트(key)는 여기서 문구를 붙인다(doc_readers 의 표에는 없다)."""
    if kind == KEY_KIND:
        return DocumentReadError(f"{_KEY_WHAT} 읽지 못했습니다 — {reason}. {_KEY_HOW}")
    return _doc_fail(kind, reason)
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


def iwa_records(raw: bytes) -> Iterator[Tuple[int, int, bytes]]:
    """(개체 식별자, 메시지 형, 본문) 차례로 — 식별자는 ArchiveInfo 1번 칸(키노트는 개체끼리 이것으로 가리킨다).

    깨진 곳을 만나면 그 조각은 거기서 멈춘다(다시 맞출 수 없다).
    """
    pos = 0
    end = len(raw)
    try:
        while pos < end:
            size, pos = _varint(raw, pos)
            if pos + size > end:
                return
            ident = 0
            infos: List[Tuple[int, int]] = []
            for number, wire, value in fields(raw[pos:pos + size]):
                if number == 1 and wire == 0:  # identifier
                    ident = int(value)  # type: ignore[arg-type]
                elif number == 2 and wire == 2:  # MessageInfo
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
                yield ident, mtype, raw[pos:pos + mlen]
                pos += mlen
    except IwaFormatError:
        return


def iwa_objects(raw: bytes) -> Iterator[Tuple[int, bytes]]:
    """(메시지 형, 본문) 차례로. 깨진 곳을 만나면 그 조각은 거기서 멈춘다(다시 맞출 수 없다)."""
    for _ident, mtype, payload in iwa_records(raw):
        yield mtype, payload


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
    def __init__(self, kind: str = KIND) -> None:
        self.left = MAX_ARCHIVE_BYTES
        self.kind = kind

    def take(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise _fail(self.kind, "압축을 푼 전체 크기가 너무 큽니다(문서 하나에 512MB까지만 읽습니다)")


def _too_big(name: str, kind: str = KIND) -> DocumentReadError:
    return _fail(kind, f"문서 안 '{name}' 부분이 너무 큽니다(한 부분에 64MB까지만 읽습니다)")


def _zip_read(zf: zipfile.ZipFile, info: zipfile.ZipInfo, budget: _Budget) -> bytes:
    kind = budget.kind
    if info.file_size > MAX_MEMBER_BYTES:
        raise _too_big(info.filename, kind)
    try:
        with zf.open(info) as handle:
            data = handle.read(MAX_MEMBER_BYTES + 1)
    except NotImplementedError as exc:
        raise _fail(kind, "이 파일이 쓰는 압축 방식을 읽을 수 없습니다") from exc
    except RuntimeError as exc:  # 압축 자체에 암호
        if isinstance(exc, DocumentReadError):
            raise
        raise _fail(kind, "압축 안의 파일에 암호가 걸려 있습니다") from exc
    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
        raise _fail(kind, f"압축 안의 '{info.filename}' 부분이 손상되었습니다({exc})") from exc
    if len(data) > MAX_MEMBER_BYTES:  # 머리글의 크기 표시를 믿지 않는다(압축 폭탄)
        raise _too_big(info.filename, kind)
    budget.take(len(data))
    return data


class _Parts:
    """Pages·키노트 꾸러미에서 읽은 부분 — IWA 조각 · '09 XML(index.xml / index.apxl) · 미리보기 PDF 이름 · 암호 표시."""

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
                raise _fail(budget.kind, "글이 든 부분(Index.zip)이 손상되었거나 암호가 걸려 있습니다") from exc
    for key in _LABELS[budget.kind][2]:
        if key in lower:
            parts.xml = (key, read(lower[key]))
            break
    parts.preview = lower.get("quicklook/preview.pdf")


def _gather(path: Path, kind: str = KIND) -> _Parts:
    parts = _Parts()
    budget = _Budget(kind)
    label, suffix, _xml_names = _LABELS[kind]
    if path.is_dir():
        files: Dict[str, Path] = {}
        for item in sorted(path.rglob("*")):
            if item.is_file():
                files[item.relative_to(path).as_posix()] = item

        def read_file(name: str) -> bytes:
            item = files[name]
            if item.stat().st_size > MAX_MEMBER_BYTES:
                raise _too_big(name, kind)
            data = item.read_bytes()
            budget.take(len(data))
            return data

        _gather_names(list(files), read_file, parts, budget)
        return parts
    if not _is_zip(path):
        raise _fail(kind, f"{label} 문서의 모양(zip 꾸러미)이 아닙니다 — 손상되었거나 확장자만 {suffix} 인 다른 파일로 보입니다")
    try:
        zf = zipfile.ZipFile(str(path))
    except zipfile.BadZipFile as exc:
        raise _fail(kind, f"파일이 손상되었거나, 확장자만 {suffix} 인 다른 형식의 파일입니다") from exc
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


# ── 키노트 ────────────────────────────────────────────────────────────────
# 메시지 형 — MessageTypes/Keynote.json · Common.json(머리말의 출처)
KN_SHOW = 2                                # KN.ShowArchive — 발표 전체(슬라이드 나무)
KN_SLIDE_NODE = 4                          # KN.SlideNodeArchive — 나무의 마디(건너뜀 표시)
KN_SLIDE_TYPES = frozenset({5, 6})         # KN.SlideArchive
KN_PLACEHOLDER_TYPES = frozenset({7, 12})  # KN.PlaceholderArchive — 제목·본문·개체·쪽 번호 자리
KN_NOTE = 15                               # KN.NoteArchive — 발표자 노트
SHAPE_INFO = 2011                          # TSWP.ShapeInfoArchive — 글상자·도형
GROUP = 3008                               # TSD.GroupArchive — 묶음
TABLE_INFO = 6000                          # TST.TableInfoArchive — 표
SLIDE_NUMBER_KIND = 1                      # KN.PlaceholderArchive.Kind — 쪽 번호 자리
NOTE = 4                                   # TSWP.StorageArchive.KindType — 발표자 노트
_KEY_KEEP = STORAGE_TYPES | KN_SLIDE_TYPES | KN_PLACEHOLDER_TYPES | {KN_SHOW, KN_SLIDE_NODE, KN_NOTE, SHAPE_INFO,
                                                                     GROUP, TABLE_INFO}
_KEY_MASTER_FILES = ("TemplateSlide", "MasterSlide")  # 테마의 마스터 슬라이드(판에 따라 이름이 다르다)
OBJECT_CHAR = chr(0xFFFC)                  # 그림·쪽 번호 같은 개체가 글 속에 앉는 자리

FOOTER_MAX_CHARS = 80      # 꼬리말로 볼 만큼 짧은 글
FOOTER_MIN_SLIDES = 3      # 이만큼은 되풀이되어야 꼬리말 — 두 장짜리 덱의 같은 제목을 꼬리말로 보지 않게
_PAGE_NUMBER_RE = re.compile(r"(\d{1,4}) ?/ ?(\d{1,4})")

KEY_TABLES_WARNING = ("keynote_tables: 슬라이드의 표 안 글자는 읽지 않았습니다 — 표 내용이 필요하면 키노트에서 "
                      "'파일 → 다음으로 내보내기 → PowerPoint…'로 저장해 가져오세요.")
KEY_ORDER_WARNING = ("keynote_order: 슬라이드 순서 정보를 찾지 못해 파일 이름(번호) 순서로 두었습니다 — "
                     "키노트에서 보이는 순서와 다를 수 있습니다.")


class _KeySlide:
    """슬라이드 하나 — 글 덩어리(글상자마다 문단 목록) · 노트 줄 · 건너뜀 · 읽지 못함 · 표 있음."""

    def __init__(self, skipped: bool = False, missing: bool = False) -> None:
        self.blocks: List[List[str]] = []
        self.notes: List[str] = []
        self.skipped = skipped
        self.missing = missing
        self.tables = False


class _KeyDoc:
    """IWA 개체 — 식별자 → (메시지 형, 본문). 마스터 슬라이드 조각과 글에 쓰지 않는 개체는 담지 않는다."""

    def __init__(self) -> None:
        self.objects: Dict[int, Tuple[int, bytes]] = {}
        self.show: Optional[bytes] = None
        # 순서를 못 정할 때 쓰는 Slide*.iwa 조각마다의 개체 — (조각 이름, [(식별자, 형)])
        self.slide_files: List[Tuple[str, List[Tuple[int, int]]]] = []


def _ref(value: object) -> Optional[int]:
    """TSP.Reference(품은 메시지) → 가리키는 개체의 식별자(1번 칸)."""
    for number, wire, item in fields(bytes(value)):  # type: ignore[arg-type]
        if number == 1 and wire == 0:
            return int(item)  # type: ignore[arg-type]
    return None


def _refs(payload: bytes, number: int) -> List[int]:
    """payload 의 number 번 칸(되풀이되는 TSP.Reference)이 가리키는 식별자들 — 차례 그대로."""
    out: List[int] = []
    for n, wire, value in fields(payload):
        if n == number and wire == 2:
            ident = _ref(value)
            if ident is not None:
                out.append(ident)
    return out


def _key_index(parts: _Parts) -> _KeyDoc:
    doc = _KeyDoc()
    used = 0
    doc_seen = doc_ok = False
    doc_head = b""
    for name, blob in sorted(parts.iwa, key=_iwa_order):
        base = posixpath.basename(name.replace("\\", "/"))
        if base.startswith(_KEY_MASTER_FILES):
            continue
        is_doc = base == "Document.iwa"
        doc_seen = doc_seen or is_doc
        try:
            raw = iwa_decompress(blob, MAX_IWA_BYTES - used)
        except IwaFormatError:
            if is_doc:
                doc_head = blob[:4]
            continue  # 공동 편집 기록(LZFSE) 같은 조각 — 슬라이드 글이 없다
        used += len(raw)
        doc_ok = doc_ok or is_doc
        listed: List[Tuple[int, int]] = []
        for ident, mtype, payload in iwa_records(raw):
            if mtype in _KEY_KEEP and ident not in doc.objects:
                doc.objects[ident] = (mtype, payload)
                listed.append((ident, mtype))
            if mtype == KN_SHOW and doc.show is None:
                doc.show = payload
        if base.startswith("Slide"):
            doc.slide_files.append((name, listed))
    if (doc_seen and not doc_ok) or (parts.encrypted and not doc.objects):
        if parts.encrypted:
            raise _fail(KEY_KIND, "암호가 걸린 문서입니다")
        if doc_head.startswith(b"bvx"):
            raise _fail(KEY_KIND, "새 압축 방식(LZFSE)으로 저장된 문서라 아직 읽지 못합니다")
        raise _fail(KEY_KIND, "문서 뼈대(Document.iwa)가 손상되었거나 아직 모르는 형식입니다")
    return doc


def _key_order(doc: _KeyDoc) -> List[Tuple[int, bool]]:
    """발표 차례의 (슬라이드 식별자, 건너뜀) — 쇼의 슬라이드 나무를 깊이 우선으로 따라간다.

    마디가 없거나 슬라이드를 가리키지 않으면 (0, False) — 번호가 키노트와 어긋나지 않게 자리를 남긴다.
    """
    if doc.show is None:
        return []
    roots: List[int] = []
    legacy = False  # 2013 판 — 뿌리 마디 하나(슬라이드 없는 그릇)의 children 이 슬라이드들
    for number, wire, value in fields(doc.show):
        if number == 3 and wire == 2:  # slideTree(KN.SlideTreeArchive)
            tree = bytes(value)  # type: ignore[arg-type]
            roots = _refs(tree, 2)  # slides(지금 판)
            if not roots:
                roots = _refs(tree, 1)  # rootSlideNode(2013 판)
                legacy = bool(roots)
            break
    order: List[Tuple[int, bool]] = []
    listed = set() if legacy else set(roots)  # 지금 판은 2번 칸 목록이 차례 — 그 안의 마디는 children 으로 앞당기지 않는다
    seen: Set[int] = set()
    stack = list(reversed(roots))
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        item = doc.objects.get(node)
        if item is None or item[0] != KN_SLIDE_NODE:
            order.append((0, False))
            continue
        slide: Optional[int] = None
        skipped = False
        children: List[int] = []
        for number, wire, value in fields(item[1]):
            if number == 2 and wire == 2:
                slide = _ref(value)
            elif number == 4 and wire == 0:  # isSkipped(2013 판 isHidden)
                skipped = bool(value)
            elif number == 1 and wire == 2:  # children(2013 판의 나무)
                child = _ref(value)
                if child is not None and child not in listed:
                    children.append(child)
        if slide is not None:
            order.append((slide, skipped))
        elif not (legacy and node in roots):
            order.append((0, skipped))  # 슬라이드를 가리키지 않는 마디
        stack.extend(reversed(children))
    return order


def _key_storage(mtype: int, payload: bytes) -> Optional[int]:
    """글상자(형 2011)·자리표시자(형 7·12)의 글 저장소 — 쪽 번호 자리와 그 밖의 개체(그림·선 …)는 None."""
    if mtype in KN_PLACEHOLDER_TYPES:
        shape: Optional[bytes] = None
        for number, wire, value in fields(payload):
            if number == 1 and wire == 2:  # super(TSWP.ShapeInfoArchive)
                shape = bytes(value)  # type: ignore[arg-type]
            elif number == 2 and wire == 0 and value == SLIDE_NUMBER_KIND:
                return None
        if shape is None:
            return None
        payload = shape
    elif mtype != SHAPE_INFO:
        return None
    found = _refs(payload, 4) or _refs(payload, 2)  # owned_storage(지금 판) · containedStorage(2013 판)
    return found[0] if found else None


def _key_text(doc: _KeyDoc, ident: Optional[int]) -> str:
    item = doc.objects.get(ident) if ident is not None else None
    if item is None or item[0] not in STORAGE_TYPES:
        return ""
    return storage_text(item[1])[1]


def _note_lines(paras: List[str]) -> List[str]:
    """노트 문단 → 줄 — 파워포인트 읽기와 같게 줄마다 나누고, 앞의 「발표자 노트:」 표시는 뗀다."""
    lines: List[str] = []
    for para in paras:
        for line in para.split("\n"):
            line = _NOTE_LABEL_RE.sub("", line.strip())
            if line:
                lines.append(line)
    return lines


def _key_slide(doc: _KeyDoc, payload: bytes, skipped: bool) -> _KeySlide:
    """KN.SlideArchive → 보이는 그리기 개체 차례의 글 덩어리 + 발표자 노트."""
    z_order = _refs(payload, 42)  # drawables_z_order(지금 판 — 7번과 같은 차례로 확인)
    placed = set(z_order)
    drawables = z_order + [ident for ident in _refs(payload, 7) if ident not in placed]  # owned_drawables
    slide = _KeySlide(skipped=skipped)
    seen: Set[int] = set()
    stack = list(reversed(drawables))
    while stack:
        ident = stack.pop()
        if ident in seen:
            continue
        seen.add(ident)
        item = doc.objects.get(ident)
        if item is None:
            continue  # 그림·영상처럼 담지 않은 개체
        mtype, body = item
        if mtype == GROUP:
            stack.extend(reversed(_refs(body, 2)))  # children
        elif mtype == TABLE_INFO:
            slide.tables = True
        else:
            paras = paragraphs(_key_text(doc, _key_storage(mtype, body)))
            if paras:
                slide.blocks.append(paras)
    for note_id in _refs(payload, 27)[:1]:  # note
        note = doc.objects.get(note_id)
        if note is not None and note[0] == KN_NOTE:
            for storage_id in _refs(note[1], 1)[:1]:  # containedStorage
                slide.notes = _note_lines(paragraphs(_key_text(doc, storage_id)))
    return slide


def _file_number_order(item: Tuple[str, List[Tuple[int, int]]]) -> Tuple[List[int], str]:
    base = posixpath.basename(item[0].replace("\\", "/"))
    return [int(n) for n in re.findall(r"\d+", base)], base


def _key_by_files(doc: _KeyDoc) -> List[_KeySlide]:
    """순서 정보가 없을 때 — Slide*.iwa 조각을 이름의 번호 순서로(Slide.iwa 가 맨 앞)."""
    slides: List[_KeySlide] = []
    for _name, listed in sorted(doc.slide_files, key=_file_number_order):
        try:
            found = [ident for ident, mtype in listed if mtype in KN_SLIDE_TYPES]
            if found:
                slides.append(_key_slide(doc, doc.objects[found[0]][1], False))
                continue
            slide = _KeySlide()  # 슬라이드 개체를 모르는 형식 — 조각 안의 글을 차례대로
            for ident, mtype in listed:
                if mtype in STORAGE_TYPES:
                    kind, text = storage_text(doc.objects[ident][1])
                    if kind == NOTE:
                        slide.notes.extend(_note_lines(paragraphs(text)))
                    elif paragraphs(text):
                        slide.blocks.append(paragraphs(text))
        except IwaFormatError:
            slide = _KeySlide(missing=True)
        if slide.blocks or slide.notes or slide.missing:
            slides.append(slide)
    return slides


def _block_key(block: List[str]) -> str:
    return " ".join(" ".join(block).split())


def _is_page_number(key: str) -> bool:
    """「7 / 14」처럼 쪽 번호만 든 글 — 앞 수가 뒤 수보다 크면(「3/2」) 쪽 번호가 아니다."""
    match = _PAGE_NUMBER_RE.fullmatch(key)
    return bool(match) and 1 <= int(match.group(1)) <= int(match.group(2))


def _footer_keys(slides: List[_KeySlide]) -> Set[str]:
    """세 장 이상이면서 절반 넘는 슬라이드에 똑같이 되풀이되는 짧은 글(꼬리말)."""
    counts: Dict[str, int] = {}
    for slide in slides:
        for key in {_block_key(block) for block in slide.blocks}:
            if key and len(key) <= FOOTER_MAX_CHARS and not _is_page_number(key):
                counts[key] = counts.get(key, 0) + 1
    need = max(FOOTER_MIN_SLIDES, len(slides) // 2 + 1)
    return {key for key, count in counts.items() if count >= need}


def _key_compose(slides: List[_KeySlide]) -> Tuple[str, List[str]]:
    """슬라이드들 → 파워포인트 읽기와 같은 모양의 글 + 경고. 어느 슬라이드에도 글·노트가 없으면 빈 글."""
    footers = _footer_keys(slides)
    footer_texts: Dict[str, str] = {}  # 처음 나온 차례 그대로
    chunks: List[str] = []
    empty = 0
    has_text = False
    for number, slide in enumerate(slides, 1):
        heading = f"## 슬라이드 {number}" + (" (건너뛴 슬라이드)" if slide.skipped else "")
        if slide.missing:
            chunks.append(heading + "\n\n(이 슬라이드는 읽지 못했습니다)")
            continue
        paras: List[str] = []
        for block in slide.blocks:
            key = _block_key(block)
            if _is_page_number(key):
                continue
            if key in footers:
                footer_texts.setdefault(key, "\n".join(block))
                continue
            paras.extend(block)
        if not paras:
            empty += 1
        has_text = has_text or bool(paras) or bool(slide.notes)
        notes = "\n".join(f"> 발표자 노트: {line}" for line in slide.notes)
        chunks.append("\n\n".join(piece for piece in (heading, "\n\n".join(paras) or "(글자 없음)", notes) if piece))
    if footer_texts:
        chunks.append("## 모든 슬라이드 꼬리말\n\n" + "\n\n".join(footer_texts.values()))
        has_text = True
    if not has_text:
        return "", []
    warnings: List[str] = []
    if len(slides) >= 2 and empty * 2 >= len(slides):
        warnings.append(f"keynote_no_text: 슬라이드 {len(slides)}장 가운데 {empty}장에는 읽을 글자가 없습니다 — 그림 속 "
                        "글자는 읽지 못합니다. 필요하면 키노트에서 '파일 → 다음으로 내보내기 → PDF…'로 저장해 가져오시면 "
                        "글자 인식으로 읽을 수 있습니다.")
    return _finish("\n\n".join(chunks).replace(OBJECT_CHAR, "")), warnings


def _read_key_iwa(parts: _Parts) -> Tuple[str, List[str]]:
    doc = _key_index(parts)
    warnings: List[str] = []
    try:
        order = _key_order(doc)
    except IwaFormatError:
        order = []
    slides: List[_KeySlide] = []
    for slide_id, skipped in order:
        item = doc.objects.get(slide_id)
        try:
            if item is None or item[0] not in KN_SLIDE_TYPES:
                raise IwaFormatError("슬라이드 개체가 없습니다")
            slides.append(_key_slide(doc, item[1], skipped))
        except IwaFormatError:
            slides.append(_KeySlide(skipped=skipped, missing=True))
    if all(slide.missing for slide in slides):  # 차례를 못 정했거나, 정한 차례의 슬라이드를 하나도 못 찾음
        by_files = _key_by_files(doc)
        if by_files and not all(slide.missing for slide in by_files):
            slides = by_files
            warnings.append(KEY_ORDER_WARNING)
    missing = sum(1 for slide in slides if slide.missing)
    if slides and missing == len(slides):
        raise _fail(KEY_KIND, "슬라이드 부분(Index/Slide-*.iwa)이 손상되었거나 아직 모르는 형식입니다")
    if missing:
        warnings.append(f"keynote_missing: 슬라이드 {missing}장의 내용을 찾지 못했습니다(「이 슬라이드는 읽지 못했습니다」로 "
                        "표시) — 파일 일부가 손상되었을 수 있습니다.")
    text, notes = _key_compose(slides)
    warnings.extend(notes)
    if any(slide.tables for slide in slides):
        warnings.append(KEY_TABLES_WARNING)
    return text, warnings


# ── 키노트 '09 (index.apxl) ─────────────────────────────────────────────
_APXL_SKIP = {"sticky-note", "sticky-notes", "slide-number-placeholder"}  # 메모(검토 의견)·쪽 번호 자리
_APXL_TEXT_PARTS = ("title-placeholder", "body-placeholder", "object-placeholder", "page")
_APXL_SKIP_ATTRS = {"hidden", "ishidden", "skipped", "isskipped", "skip"}


def _apxl_storages(el) -> Iterator[ET.Element]:
    """el 아래의 sf:text-storage — 메모·쪽 번호 자리 안으로는 들어가지 않는다."""
    for child in el:
        name = _ln(child.tag)
        if name in _APXL_SKIP:
            continue
        if name == "text-storage":
            yield child
        else:
            yield from _apxl_storages(child)


def _read_apxl09(name: str, data: bytes) -> Tuple[str, List[str]]:
    if name.endswith(".gz"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
                data = handle.read(MAX_MEMBER_BYTES + 1)
        except (OSError, EOFError, zlib.error) as exc:
            raise _fail(KEY_KIND, f"문서 안 '{name}' 부분이 손상되었습니다") from exc
        if len(data) > MAX_MEMBER_BYTES:
            raise _too_big(name, KEY_KIND)
    data = _xml_bytes(data)
    if _ENTITY_RE.search(data):
        raise _fail(KEY_KIND, "문서 안 'index.apxl' 부분에 안전하지 않은 XML 정의(엔티티 선언)가 있어 읽지 않았습니다")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise _fail(KEY_KIND, f"문서 안 'index.apxl' 부분의 XML 구조가 깨져 있습니다({exc})") from exc
    slide_list = next((el for el in root.iter() if _ln(el.tag) == "slide-list"), None)
    elements = [el for el in (slide_list if slide_list is not None else []) if _ln(el.tag) == "slide"]
    if not elements:
        raise _fail(KEY_KIND, "옛 키노트('09) 문서 안에서 슬라이드를 찾지 못했습니다")
    slides: List[_KeySlide] = []
    for element in elements:
        skipped = any(_ln(key).lower() in _APXL_SKIP_ATTRS and (value or "").strip().lower() in ("true", "1", "yes")
                      for key, value in element.attrib.items())
        slide = _KeySlide(skipped=skipped)
        for child in element:
            part = _ln(child.tag)
            if part == "notes":
                paras: List[str] = []
                _xml_collect(child, paras, [])
                slide.notes = _note_lines(paras)
            elif part in _APXL_TEXT_PARTS:
                for storage in _apxl_storages(child):
                    paras = []
                    _xml_collect(storage, paras, [])
                    if paras:
                        slide.blocks.append(paras)
        slides.append(slide)
    return _key_compose(slides)


# ── 키노트 입구 ───────────────────────────────────────────────────────────
def _read_key(path: Path) -> Tuple[str, str, List[str]]:
    parts = _gather(path, KEY_KIND)
    if parts.iwa:
        text, warnings = _read_key_iwa(parts)
        if text.strip() or parts.xml is None:
            return text, "keynote-iwa", warnings
    if parts.xml is not None:
        text, warnings = _read_apxl09(*parts.xml)
        return text, "keynote-xml09", warnings
    if parts.encrypted:
        raise _fail(KEY_KIND, "암호가 걸린 문서입니다")
    if parts.preview:
        return "", "keynote-preview", []  # 글은 호출하는 쪽이 미리보기 PDF 로 읽는다
    raise _fail(KEY_KIND, "키노트 문서 안에서 글이 든 부분(Index)을 찾지 못했습니다")


def read_keynote(path: Path) -> Tuple[str, str, List[str]]:
    """키노트 문서 → (글, 방식, 경고). 방식 — keynote-iwa · keynote-xml09 · keynote-preview(글 없음, 미리보기 PDF 만).

    글은 파워포인트 읽기(doc_readers.read_pptx)와 같은 모양이다 — 머리말의 「키노트 읽는 형식」.
    """
    path = Path(path)
    try:
        return _read_key(path)
    except DocumentReadError:
        raise
    except FileNotFoundError as exc:
        raise DocumentReadError(f"파일을 찾을 수 없습니다({path.name}). 파일이 옮겨졌거나 이름이 "
                                "바뀌지 않았는지 확인해 주세요.") from exc
    except PermissionError as exc:
        raise _fail(KEY_KIND, "파일을 열 권한이 없습니다(다른 프로그램에서 열려 있으면 닫고 다시 시도해 주세요)") from exc
    except MemoryError as exc:
        raise _fail(KEY_KIND, "파일이 너무 커서 메모리가 부족합니다") from exc
    except Exception as exc:  # noqa: BLE001 — 목회자 화면에 파이썬 오류 대신 안내를 보인다
        detail = (str(exc).strip().splitlines() or [""])[0][:160]
        name = type(exc).__name__
        raise _fail(KEY_KIND, f"예상하지 못한 문제가 생겼습니다({name}{': ' + detail if detail else ''})") from exc
