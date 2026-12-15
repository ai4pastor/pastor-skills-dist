#!/usr/bin/env python3
"""설교 원고·외부 자료 파일에서 글자를 꺼낸다 (원본은 읽기만 한다).

형식별 경로 — 앞의 것부터 쓰고, 품질 검사에 걸리면 다음 것으로 넘어간다:
- .txt / .md          utf-8 → utf-8-sig → cp949 → euc-kr
- .hwp / .hwpx        syhwp (스킬 안에 함께 넣은 순수 파이썬 — 설치 없음, 표·배포용 문서 포함)
- .docx               pandoc(있으면) → 내장 리더(표 포함)
- .pdf                pypdfium2(처음 한 번 승인 설치) → pdftotext(있으면) → pypdf(옛 설치)
                      글자가 거의 없으면(스캔본) 글자 인식(OCR, 선택 설치)
- .pptx .xlsx .csv .odt .epub .html .htm .rtf .doc   내장 리더 (doc_readers.py)
- .pages              내장 리더 (iwork_reader.py — Pages 5 이후 · Pages '09 · 옛 미리보기 PDF). 꾸러미 폴더도 문서 하나
- .key                내장 리더 (iwork_reader.py — 키노트 6 이후 · 키노트 '09). 슬라이드 차례 · 발표자 노트 · 건너뛴 슬라이드
                      표시까지 파워포인트와 같은 모양. 꾸러미 폴더(안에 Index.zip·index.apxl 이 있는 것)도 문서 하나
- 사진(.png .jpg .jpeg .tif .tiff .bmp .webp)        글자 인식(OCR, 선택 설치)

목회 현장의 원고는 워드만이 아니다. 한글과 PDF가 그만큼 많고, 클라우드에서 받은 자료는
형식이 섞여 있다. 변환은 전부 이 스크립트가 한다 — 모델이 파일을 해석하느라 토큰을 쓰지 않는다.

출력 줄이기(토큰 절약): `--brief` 길이·앞부분만 · `--auto` 2만 자 이하면 본문 전체, 넘으면 앞부분·장 목록만
(긴 원고를 다 읽기 전에 여쭙게) · `--outline` 장 목록 · `--part N` 한 장의 본문.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from config_loader import work_dir  # noqa: E402
from ensure_tools import activate_pylibs, module_available  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

TEXT_SUFFIXES = {".md", ".txt"}
HWP_SUFFIXES = {".hwp", ".hwpx"}
READER_SUFFIXES = {".docx", ".pptx", ".xlsx", ".csv", ".odt", ".epub", ".html", ".htm", ".rtf", ".doc"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
PAGES_SUFFIXES = {".pages"}
KEYNOTE_SUFFIXES = {".key"}
SUPPORTED = (TEXT_SUFFIXES | HWP_SUFFIXES | READER_SUFFIXES | IMAGE_SUFFIXES | PAGES_SUFFIXES | KEYNOTE_SUFFIXES
             | {".pdf"})
# 폴더처럼 보이지만 문서 하나인 맥 꾸러미 — 원고를 훑을 때 안으로 들어가지 않는다(안의 미리보기 그림을
# 「사진 원고」로 집지 않게). 이 가운데 .pages·.key 꾸러미만 문서 하나로 읽는다.
# .key 폴더는 키노트의 글 부분이 있어야 문서다 — 이름만 .key 인 다른 폴더(그림만 든 폴더 등)는 원고로 세지 않는다.
KEYNOTE_PACKAGE_PARTS = ("Index.zip", "Index", "index.apxl", "index.apxl.gz")
PACKAGE_SUFFIXES = {".pages", ".key", ".numbers", ".rtfd", ".app", ".bundle", ".framework", ".plugin",
                    ".photoslibrary", ".photolibrary", ".musiclibrary", ".tvlibrary", ".imovielibrary",
                    ".fcpbundle", ".logicx", ".band", ".playground", ".xcodeproj", ".xcworkspace", ".scriv",
                    ".sparsebundle"}

TEXT_ENCODINGS = ("utf-8", "utf-8-sig", "cp949", "euc-kr")
# 페이지당 이만큼도 안 나오면 글자가 없는 스캔 이미지로 본다.
SCANNED_CHARS_PER_PAGE = 20
# 한 편이 이보다 짧으면 추출이 반쯤 실패한 것으로 보고 알린다.
SHORT_TEXT_CHARS = 200
# 이보다 길면 분석 전에 목사님께 여쭙는다(장별 분석 / 원문만 넣기) — 토큰 절약.
LONG_TEXT_CHARS = 20000
# 이보다 크면 한 번에 다루지 않는다(메모리·시간).
MAX_FILE_BYTES = 200 * 1024 * 1024

VENDOR = SCRIPTS / "vendor"


def is_document_package(path: Path) -> bool:
    """폴더로 저장된 Pages·키노트 문서(꾸러미)인가 — 파일 하나처럼 다룬다."""
    suffix = path.suffix.lower()
    if suffix in PAGES_SUFFIXES:
        return path.is_dir()
    if suffix in KEYNOTE_SUFFIXES:
        return path.is_dir() and any((path / part).exists() for part in KEYNOTE_PACKAGE_PARTS)
    return False


def is_source(path: Path) -> bool:
    """읽을 원고 자리인가 — 보통 파일이거나 Pages·키노트 꾸러미 폴더."""
    return path.is_file() or is_document_package(path)


def iter_sources(root: Path):
    """root 아래의 파일과 Pages·키노트 꾸러미 폴더 — 꾸러미(.pages·.key·.rtfd …) 안으로는 들어가지 않는다.

    `Path.rglob("*")` 대신 쓴다. 꾸러미 폴더 안의 preview.jpg 가 사진 원고로, Index.zip 이 다른 문서로
    잡히는 일을 막는다. 순서는 정하지 않는다(부르는 쪽이 정렬).
    """
    root = Path(root)
    for current, dirs, files in os.walk(root):
        base = Path(current)
        keep = []
        for name in dirs:
            suffix = Path(name).suffix.lower()
            if suffix in PACKAGE_SUFFIXES:
                if is_document_package(base / name):
                    yield base / name
            else:
                keep.append(name)
        dirs[:] = keep
        for name in files:
            yield base / name


def use_vendor() -> None:
    """스킬 안에 함께 넣은 순수 파이썬 라이브러리(syhwp·olefile·striprtf)를 import 경로에 둔다."""
    path = str(VENDOR)
    if VENDOR.is_dir() and path not in sys.path:
        sys.path.insert(0, path)


def quality(text: str) -> dict:
    """변환 품질 검사 — 띄어쓰기 무너짐·깨진 글자·배포용 문구만 남은 경우를 잡는다."""
    try:
        from doc_readers import text_quality
    except ImportError:
        return {"flags": []}
    return text_quality(text)


def repair(text: str) -> str:
    """한컴 고유 글자에서 생기는 짝 없는 서로게이트를 이어 붙이고, 줄바꿈을 맞춘다."""
    try:
        from doc_readers import fix_surrogates
        text = fix_surrogates(text)
    except ImportError:
        pass
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_text_file(path: Path) -> tuple[str, str]:
    last_error = ""
    for enc in TEXT_ENCODINGS:
        try:
            return path.read_text(encoding=enc).lstrip("﻿"), enc
        except UnicodeDecodeError as exc:
            last_error = str(exc)
    raise UnicodeDecodeError("unknown", b"", 0, 1, f"failed encodings {TEXT_ENCODINGS}: {last_error}")


# ── 한글(.hwp/.hwpx) ─────────────────────────────────────────────────────────

def local_name(tag: str) -> str:
    return tag.rpartition("}")[2]


def hwpx_section_text(data: bytes) -> str:
    """OWPML 섹션 XML에서 문단 단위로 글자를 모은다 (syhwp 가 실패했을 때의 대안).

    표 안의 문단은 바깥 문단의 하위에도 들어 있다 — 바깥 문단이 표 글자까지 모으면 같은
    글이 두 번 나온다. 그래서 문단마다 **자기 바로 아래의 글자만**(안쪽 문단은 건너뛰고) 모은다.
    """
    import xml.etree.ElementTree as ET

    root = ET.fromstring(data)
    lines: list[str] = []

    def own_text(p) -> str:
        parts: list[str] = []
        stack = list(p)[::-1]
        while stack:
            node = stack.pop()
            name = local_name(node.tag)
            if name == "p":
                continue  # 안쪽 문단은 따로 센다
            if name == "t":
                parts.append("".join(node.itertext()))
                continue
            stack.extend(list(node)[::-1])
        return "".join(parts).strip()

    for element in root.iter():
        if local_name(element.tag) == "p":
            lines.append(own_text(element))
    return "\n".join(lines)


def extract_hwpx_stdlib(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        sections = sorted((n for n in names if re.search(r"section\d+\.xml$", n, re.I)),
                          key=lambda n: int(re.search(r"section(\d+)", n, re.I).group(1)))
        chunks = [hwpx_section_text(archive.read(name)) for name in sections]
        text = "\n".join(chunk for chunk in chunks if chunk.strip())
        if text.strip():
            return text, "hwpx-stdlib"
        preview = next((n for n in names if n.lower().endswith("prvtext.txt")), "")
        if preview:
            raw = archive.read(preview)
            for enc in ("utf-16", "utf-8", "cp949"):
                try:
                    return raw.decode(enc), "hwpx-preview"
                except UnicodeDecodeError:
                    continue
    raise RuntimeError("hwpx 안에서 본문을 찾지 못했습니다")


def extract_hwp_pyhwp(path: Path) -> tuple[str, str]:
    """옛 판에서 설치해 둔 pyhwp 가 있으면 마지막 대안으로만 쓴다(새로 설치하지 않는다)."""
    pylibs = activate_pylibs()
    command = shutil.which("hwp5txt")
    if not command:
        for sub, exe in (("bin", "hwp5txt"), ("Scripts", "hwp5txt.exe")):
            candidate = pylibs / sub / exe
            if candidate.exists():
                command = str(candidate)
                break
    if not command:
        raise RuntimeError("pyhwp 없음")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(pylibs), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run([command, str(path)], text=True, capture_output=True, timeout=300, env=env,
                            encoding="utf-8", errors="replace")
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout, "pyhwp"
    raise RuntimeError(f"pyhwp rc={result.returncode}")


HWP_GUIDE = ("한글에서 그 파일을 열고 '다른 이름으로 저장 → 한글 문서(*.hwpx)' 또는 "
             "'텍스트 문서(*.txt)'로 저장해 주시면 바로 읽습니다.")


def extract_hwp(path: Path) -> tuple[str, str]:
    """.hwp/.hwpx → 마크다운(표는 GFM 표). 실패하면 대안을 차례로 시도한다."""
    use_vendor()
    errors: list[str] = []
    try:
        import syhwp  # vendor
    except ImportError as exc:  # 스킬 폴더가 온전하지 않을 때
        syhwp = None
        errors.append(f"syhwp 불러오기 실패: {exc}")
    if syhwp is not None:
        try:
            return syhwp.extract_markdown(str(path)), "syhwp"
        except syhwp.EncryptedDocumentError as exc:
            raise RuntimeError("암호가 걸린 한글 문서입니다. 한글에서 암호를 풀고 다시 저장한 뒤 "
                               "가져와 주세요.") from exc
        except syhwp.UnsupportedFormatError as exc:
            head = path.read_bytes()[:32]
            if head.startswith(b"HWP Document File"):
                raise RuntimeError("아주 옛 한글 형식(HWP 3.x)이라 바로 읽지 못합니다. " + HWP_GUIDE) from exc
            errors.append(f"syhwp: {exc}")
        except Exception as exc:  # noqa: BLE001 - 깨진 파일 등 — 대안으로 넘어간다
            errors.append(f"syhwp: {type(exc).__name__}: {exc}")
    fallbacks = [extract_hwpx_stdlib] if path.suffix.lower() == ".hwpx" else [extract_hwp_pyhwp]
    for reader in fallbacks:
        try:
            return reader(path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{reader.__name__}: {exc}")
    raise RuntimeError(f"한글 파일을 읽지 못했습니다. {HWP_GUIDE}\n  시도한 방법: {' | '.join(errors)}")


# ── PDF ──────────────────────────────────────────────────────────────────────

def pdf_page_count(text: str, path: Path) -> int:
    """페이지 수 — pdftotext 는 페이지 **끝마다** 폼피드를 붙인다.

    그래서 폼피드 개수가 곧 페이지 수다. 마지막 폼피드 뒤에 글자가 남아 있을 때만
    한 쪽을 더한다. (`count + 1` 로 세면 1쪽 PDF가 2쪽이 되어 스캔본 판정이 무너진다.)
    """
    if "\f" in text:
        tail = text.rpartition("\f")[2]
        return max(1, text.count("\f") + (1 if tail.strip() else 0))
    try:
        return max(1, len(re.findall(rb"/Type\s*/Page\b", path.read_bytes())))
    except OSError:
        return 1


def pdf_pypdfium2(data: bytes) -> tuple[str, int]:
    activate_pylibs()
    import pypdfium2 as pdfium  # type: ignore[import-not-found]

    pdf = pdfium.PdfDocument(data)
    try:
        pages: list[str] = []
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                textpage = page.get_textpage()
                try:
                    pages.append(textpage.get_text_bounded() or "")
                finally:
                    textpage.close()
            finally:
                page.close()
        return "\n\n".join(pages), max(1, len(pages))
    finally:
        pdf.close()


def pdf_pdftotext(path: Path) -> tuple[str, int]:
    command = shutil.which("pdftotext")
    if not command:
        raise FileNotFoundError("pdftotext")
    # -layout 은 쓰지 않는다 — 2단 원고에서 문단 순서를 섞는다(실측).
    result = subprocess.run([command, "-enc", "UTF-8", str(path), "-"], text=True, capture_output=True,
                            timeout=300, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"pdftotext rc={result.returncode}")
    return result.stdout, pdf_page_count(result.stdout, path)


def pdf_pypdf(path: Path) -> tuple[str, int]:
    activate_pylibs()
    from pypdf import PdfReader  # type: ignore[import-not-found]

    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(pages), max(1, len(pages))


PDF_INSTALL = ("PDF를 읽는 도구(약 8MB)가 필요합니다. 스킬 전용 폴더에만 설치하고 다른 설정은 "
               "건드리지 않습니다: python3 scripts/ensure_tools.py --install pdf")


def pdf_text_ok(text: str, pages: int) -> bool:
    if len(text.strip()) / max(1, pages) < SCANNED_CHARS_PER_PAGE:
        return False
    return "spacing_collapsed" not in quality(text).get("flags", [])


def extract_pdf(path: Path) -> tuple[str, str, int, list[str]]:
    """PDF → (글자, 방법, 쪽수, 경고). 도구를 차례로 써 보고 품질이 맞는 첫 결과를 쓴다."""
    data = path.read_bytes()
    attempts: list[tuple[str, str, int]] = []
    errors: list[str] = []
    runners = (
        ("pypdfium2", lambda: pdf_pypdfium2(data)),
        ("pdftotext", lambda: pdf_pdftotext(path)),
        ("pypdf", lambda: pdf_pypdf(path)),
    )
    for method, runner in runners:
        try:
            text, pages = runner()
        except (ImportError, FileNotFoundError):
            continue  # 그 도구가 이 컴퓨터에 없다
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{method}: {type(exc).__name__}: {exc}")
            continue
        attempts.append((text.replace("\f", "\n"), method, pages))
        if pdf_text_ok(text, pages):
            return attempts[-1][0], method, pages, []
    if not attempts:
        detail = f"\n  시도한 방법: {' | '.join(errors)}" if errors else ""
        raise RuntimeError(PDF_INSTALL + detail)

    text, method, pages = max(attempts, key=lambda a: len(a[0].strip()))
    warnings: list[str] = []
    if len(text.strip()) / max(1, pages) < SCANNED_CHARS_PER_PAGE:
        # 스캔본 — 글자 인식을 쓸 수 있으면 바로 읽는다
        import ocr_engine
        if ocr_engine.available():
            try:
                ocr_text, ocr_method, ocr_warnings = ocr_engine.ocr_pdf(data, pages)
            except Exception as exc:  # noqa: BLE001 - 윈도우에 한국어 글자 인식 기능이 없을 때 등
                # 추출 전체를 오류로 멈추지 않는다 — 스캔본 경고와 함께 이유를 알리고 그 파일만 건너뛰게 한다.
                warnings.append(f"ocr_failed: 글자 인식이 실패했습니다 — {exc}")
            else:
                if len(ocr_text.strip()) > len(text.strip()):
                    return ocr_text, ocr_method, pages, ocr_warnings + [
                        "ocr_used: 스캔 문서라 글자 인식으로 읽었습니다 — 고유명사·숫자를 한 번 확인해 주세요."]
        warnings.append(f"scanned_pdf: 글자가 거의 없습니다({pages}쪽에 {len(text.strip())}자). 스캔 이미지 "
                        f"PDF로 보입니다. {ocr_engine.unavailable_reason() if not ocr_engine.available() else ''}"
                        .strip())
    elif "spacing_collapsed" in quality(text).get("flags", []):
        warnings.append("spacing_collapsed: 띄어쓰기가 거의 사라진 채로 읽혔습니다. "
                        + ("PDF 도구를 설치하면 나아질 수 있습니다: python3 scripts/ensure_tools.py --install pdf"
                           if method != "pypdfium2" else "원본 문서 파일(.hwp/.docx)이 있으면 그것을 쓰는 편이 낫습니다."))
    return text, method, pages, warnings


# ── Pages ──────────────────────────────────────────────────────────────────────

def extract_pages(path: Path) -> tuple[str, str, list[str]]:
    """Pages → (글자, 방법, 경고). 글이 없고 옛 미리보기 PDF 가 있으면 그것을 PDF 경로로 읽는다."""
    from iwork_reader import preview_pdf, read_pages

    text, method, warnings = read_pages(path)
    if text.strip():
        return text, method, warnings
    data = preview_pdf(path)
    if not data:
        return text, method, warnings
    # 미리보기 PDF 는 캐시 폴더에 내용 이름으로 둔다(지우지 않는다 — 같은 원고면 다시 쓴다).
    copy = cache_dir() / "pages-preview" / f"{hashlib.sha256(data).hexdigest()}.pdf"
    if not copy.is_file():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    pdf_text, pdf_method, _pages, pdf_warnings = extract_pdf(copy)
    return pdf_text, f"pages-preview-pdf:{pdf_method}", warnings + pdf_warnings + [
        "pages_preview: Pages 문서 안의 미리보기 PDF로 읽었습니다 — 줄 나눔이 원고와 다를 수 있습니다."]


PAGES_GUIDE = ("Pages에서 열어 '파일 → 다음으로 내보내기 → Word…'로 저장해 가져오세요. 원고가 그림으로 들어 있으면 "
               "'… → PDF…'로 저장하시면 글자 인식으로 읽을 수 있습니다.")


# ── 키노트 ─────────────────────────────────────────────────────────────────────

def extract_keynote(path: Path) -> tuple[str, str, list[str]]:
    """키노트 → (글자, 방법, 경고). 글이 없고 옛 미리보기 PDF 가 있으면 그것을 PDF 경로로 읽는다."""
    from iwork_reader import preview_pdf, read_keynote

    text, method, warnings = read_keynote(path)
    if text.strip():
        return text, method, warnings
    data = preview_pdf(path)
    if not data:
        return text, method, warnings
    copy = cache_dir() / "keynote-preview" / f"{hashlib.sha256(data).hexdigest()}.pdf"
    if not copy.is_file():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    pdf_text, pdf_method, _pages, pdf_warnings = extract_pdf(copy)
    return pdf_text, f"keynote-preview-pdf:{pdf_method}", warnings + pdf_warnings + [
        "keynote_preview: 키노트 문서 안의 미리보기 PDF로 읽었습니다 — 슬라이드 나눔·줄 나눔이 원본과 다를 수 있습니다."]


KEYNOTE_GUIDE = ("키노트에서 열어 '파일 → 다음으로 내보내기 → PowerPoint…'로 저장해 가져오세요. 슬라이드 글이 그림 속에 "
                 "있으면 '… → PDF…'로 저장하시면 글자 인식으로 읽을 수 있습니다.")


# ── 그 밖의 형식 ──────────────────────────────────────────────────────────────

def extract_docx(path: Path) -> tuple[str, str]:
    pandoc = shutil.which("pandoc")
    if pandoc and not os.environ.get("PASTOR_IMPORT_NO_PANDOC"):
        # pandoc 출력은 항상 UTF-8 — 한국어 윈도우 기본값(cp949)으로 읽으면 UnicodeDecodeError 로 멈춘다.
        result = subprocess.run([pandoc, "-t", "gfm", "--wrap=none", str(path)], text=True, capture_output=True,
                                encoding="utf-8", errors="replace", timeout=300)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout, "pandoc-gfm"
    from doc_readers import read_docx
    return read_docx(path)


def extract_with_reader(path: Path) -> tuple[str, str]:
    try:
        from doc_readers import READERS
    except ImportError as exc:
        raise RuntimeError("스킬 파일 일부(doc_readers.py)가 없습니다. 플러그인을 업데이트해 주세요.") from exc
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise ValueError(f"unsupported file type: {path.suffix.lower()}")
    return reader(path)


def extract(path: Path) -> dict[str, object]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"unsupported file type: {suffix}")
    # 키노트는 그림·영상 때문에 커도 글 부분(Index)은 작다 — 크기 상한은 iwork_reader 가 부분마다 지킨다.
    if suffix not in KEYNOTE_SUFFIXES and path.stat().st_size > MAX_FILE_BYTES:
        raise RuntimeError(f"파일이 너무 큽니다({path.stat().st_size // (1024 * 1024)}MB). "
                           "장별로 나눈 파일로 가져와 주세요.")
    warnings: list[str] = []
    pages = 0

    if suffix in TEXT_SUFFIXES:
        text, method = read_text_file(path)
    elif suffix in HWP_SUFFIXES:
        text, method = extract_hwp(path)
        if method == "hwpx-preview":
            warnings.append("미리보기 텍스트만 읽었습니다 — 본문이 잘렸을 수 있습니다. "
                            "한글에서 .txt로 저장하시면 전문을 읽습니다.")
    elif suffix == ".pdf":
        text, method, pages, warnings = extract_pdf(path)
    elif suffix == ".docx":
        text, method = extract_docx(path)
    elif suffix in PAGES_SUFFIXES:
        text, method, notes = extract_pages(path)
        warnings.extend(notes)
    elif suffix in KEYNOTE_SUFFIXES:
        text, method, notes = extract_keynote(path)
        warnings.extend(notes)
    elif suffix in IMAGE_SUFFIXES:
        import ocr_engine
        text, method = ocr_engine.ocr_image_file(path)
        warnings.append("ocr_used: 사진 속 글자를 인식해 읽었습니다 — 고유명사·숫자를 한 번 확인해 주세요.")
    else:
        text, method = extract_with_reader(path)

    text = repair(text)
    if not text.strip() and suffix != ".pdf":
        # 변환기가 오류 없이 빈 글을 돌려주는 일이 있다(깨진 .doc 을 textutil 이 읽을 때 등) —
        # 그대로 두면 빈 노트가 생기므로 여기서 멈추고 다른 형식으로 저장하는 길을 알린다.
        if suffix in IMAGE_SUFFIXES:
            raise RuntimeError("사진에서 글자를 찾지 못했습니다. 글자가 선명하게 찍힌 사진인지 확인해 주세요.")
        hint = {".doc": "워드에서 열어 '다른 이름으로 저장 → Word 문서(*.docx)'로 저장해 주세요.",
                ".hwp": HWP_GUIDE, ".hwpx": HWP_GUIDE, ".pages": PAGES_GUIDE, ".key": KEYNOTE_GUIDE}.get(
            suffix, "그 파일을 만든 프로그램에서 열어 .docx 나 .txt 로 저장해 주세요.")
        raise RuntimeError(f"이 파일에서 글자를 하나도 읽지 못했습니다. {hint}")
    checked = quality(text)
    flags = checked.get("flags", [])
    if "distribution_only" in flags:
        raise RuntimeError("배포용 한글 문서의 안내 문구만 읽혔습니다. " + HWP_GUIDE)
    if "mojibake" in flags or "replacement_chars" in flags:
        warnings.append("broken_chars: 글자 일부가 깨져 읽혔습니다. 원본을 다른 형식(.docx/.hwpx/.txt)으로 "
                        "저장해 가져오시면 정확합니다.")

    stripped = len(text.strip())
    if stripped < SHORT_TEXT_CHARS and not any(w.startswith("scanned_pdf") for w in warnings):
        # 추출은 성공했는데 내용이 거의 없는 경우가 실제로 있다(그림만 있는 문서 등).
        # 빈 노트가 조용히 생기는 것을 막는다.
        warnings.append(f"short_text: 읽어낸 본문이 {stripped}자뿐입니다. "
                        "원고가 맞는지, 글이 그림·상자 안에 있지 않은지 확인해 주세요.")

    result: dict[str, object] = {
        "path": str(path),
        "name": path.name,
        "suffix": suffix,
        "method": method,
        "text": text,
        "chars": len(text),
    }
    if len(text) > LONG_TEXT_CHARS:
        result["long"] = True
    if pages:
        result["pages"] = pages
    if checked.get("space_ratio") is not None:
        result["space_ratio"] = round(float(checked["space_ratio"]), 3)
    if warnings:
        result["warnings"] = warnings
    return result


def cache_dir() -> Path:
    """추출 캐시 폴더 — 같은 원고를 dry-run·write가 다시 변환하지 않게 한다."""
    return work_dir() / "extracted"


CACHE_VERSION = "3"  # 변환 방식이 바뀌면 올린다 — 옛 변환 결과(pyhwp 등)를 다시 쓰지 않게


def cache_key(path: Path) -> str:
    """파일 **내용** 기준 키 — 원고가 한 글자라도 바뀌면 캐시가 자연히 빗나간다.

    Pages 꾸러미 폴더는 안 파일의 이름과 내용으로 잰다(그림 폴더 Data/ 와 미리보기 그림은 뺀다 — 글과 무관).
    """
    digest = hashlib.sha256(CACHE_VERSION.encode("ascii"))
    if path.is_dir():
        for item in sorted(p for p in path.rglob("*") if p.is_file()):
            rel = item.relative_to(path).as_posix()
            if rel.startswith("Data/") or rel.lower().startswith("preview"):
                continue
            digest.update(rel.encode("utf-8") + b"\0")
            with item.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(chunk)
        return digest.hexdigest()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# 도구가 없어서 덜 읽힌 결과의 표시(경고 앞머리) → 그 결과를 낫게 할 도구.
TOOL_FOR_WARNING = {"scanned_pdf": "ocr", "spacing_collapsed": "pdf"}


def tool_state() -> dict[str, bool]:
    """지금 쓸 수 있는 선택 도구 — 글자 인식(ocr)·PDF 도구(pdf)."""
    import ocr_engine

    return {"ocr": ocr_engine.available(), "pdf": module_available("pypdfium2")}


def stale_for_tools(cached: dict[str, object], now: dict[str, bool]) -> bool:
    """캐시를 만들 때 없던 도구가 지금은 있어서, 다시 읽으면 나아질 결과인가.

    스캔 PDF 를 글자 인식 도구 없이 읽은 결과가 대표적이다. 그대로 돌려주면 도구를 설치한 뒤에도
    설치 전의 빈 결과가 다시 나온다(2026-12-02 써 보기). 도구 상태가 적혀 있지 않은 옛 캐시는
    「그때 없었다」로 본다.
    """
    then = cached.get("_tools")
    then = then if isinstance(then, dict) else {}
    for warning in cached.get("warnings") or []:
        for prefix, tool in TOOL_FOR_WARNING.items():
            if str(warning).startswith(prefix) and now.get(tool) and not then.get(tool):
                return True
    return False


def extract_cached(path: Path, refresh: bool = False) -> dict[str, object]:
    """extract() 결과를 내용 해시로 캐시한다.

    hwp/pdf/docx 변환은 비싼 일이라, 한 번의 정리 안에서 추출·dry-run·write 가 같은 변환을
    세 번 반복하지 않도록 여기서 한 번만 한다. 실패한 추출은 캐시하지 않는다 — 도구를
    설치하고 다시 돌리면 곧바로 재시도된다. 도구가 없어서 덜 읽힌 결과(스캔 PDF 등)는 그때의
    도구 상태(`_tools`)를 함께 적어 두고, 그 도구가 새로 생기면 캐시를 버리고 다시 읽는다.
    """
    entry = cache_dir() / f"{cache_key(path)}.json"
    tools = tool_state()
    if not refresh and entry.is_file():
        try:
            cached = json.loads(entry.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cached = None
        if isinstance(cached, dict) and "text" in cached and not stale_for_tools(cached, tools):
            cached.pop("_tools", None)
            # 내용이 같은 파일이 다른 이름·경로로 올 수 있다 — 위치 정보만 현재 값으로.
            cached["path"] = str(path)
            cached["name"] = path.name
            cached["cache"] = "hit"
            return cached
    result = extract(path)
    # 글자 인식이 실패한 결과는 캐시하지 않는다 — 도구는 깔려 있어 `_tools` 로는 달라진 것이 안 보이므로,
    # 윈도우 「한국어 광학 문자 인식」 기능을 깐 뒤 다시 돌리면 곧바로 다시 읽어야 한다.
    if not any(str(w).startswith("ocr_failed") for w in result.get("warnings") or []):  # type: ignore[union-attr]
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_text(json.dumps({**result, "_tools": tools}, ensure_ascii=False), encoding="utf-8")
    result["cache"] = "miss"
    return result


def brief(result: dict[str, object], head_chars: int) -> dict[str, object]:
    """--brief: 본문 대신 길이·앞부분만 — 긴 자료를 분석할지 정하기 전에 토큰을 아낀다."""
    out = {k: v for k, v in result.items() if k != "text"}
    out["head"] = str(result.get("text", ""))[:head_chars]
    return out


PART_CHARS = 12000      # 제목이 없는 자료는 이만큼씩 문단 경계에서 나눈다
MIN_PART_CHARS = 3000   # 이보다 짧은 장은 앞 장에 붙인다(장이 수백 개로 쪼개지지 않게)
HEADING = re.compile(r"^#{1,2}\s+\S")


def split_parts(text: str) -> list[tuple[str, str]]:
    """긴 자료를 장 단위로 — 마크다운 제목(#·##)이 둘 이상이면 제목으로, 아니면 약 12,000자씩."""
    lines = text.splitlines(keepends=True)
    heads = [i for i, line in enumerate(lines) if HEADING.match(line)]
    raw: list[tuple[str, str]] = []
    if len(heads) >= 2:
        if heads[0] > 0 and "".join(lines[:heads[0]]).strip():
            raw.append(("(앞부분)", "".join(lines[:heads[0]])))
        for a, b in zip(heads, heads[1:] + [len(lines)]):
            raw.append((lines[a].strip().lstrip("#").strip(), "".join(lines[a:b])))
    else:
        buf: list[str] = []
        size = 0
        for line in lines:
            buf.append(line)
            size += len(line)
            if size >= PART_CHARS and not line.strip():
                raw.append((f"부분 {len(raw) + 1}", "".join(buf)))
                buf, size = [], 0
        if "".join(buf).strip():
            raw.append((f"부분 {len(raw) + 1}", "".join(buf)))
    merged: list[tuple[str, str]] = []
    for title, body in raw:
        if merged and len(merged[-1][1]) < MIN_PART_CHARS:
            merged[-1] = (merged[-1][0], merged[-1][1] + body)
        else:
            merged.append((title, body))
    return merged or [("전체", text)]


def auto_brief(result: dict[str, object], head_chars: int = 600) -> dict[str, object]:
    """--auto 의 긴 원고 쪽: 본문 대신 길이·앞부분·장 목록만.

    긴 원고(책·강의안·설교집 PDF 등)를 목사님께 여쭙기 전에 대화에 통째로 붓지 않게 한다 — 한 번 들어간 본문은
    대화에 남아 도구를 부를 때마다 다시 읽힌다. 장 목록이 함께 있어 「골라서 분석」으로 바로 갈 수 있다(`--part N`).
    """
    out = brief(result, head_chars)
    parts = split_parts(str(result.get("text", "")))
    out["outline"] = [{"part": i, "title": t[:60], "chars": len(b)} for i, (t, b) in enumerate(parts, 1)]
    out["text_withheld"] = True
    return out


def main(argv: list[str]) -> int:
    args = list(argv[1:])
    part = 0
    if "--part" in args:
        at = args.index("--part")
        try:
            part = int(args[at + 1])
        except (IndexError, ValueError):
            print("usage: extract_text.py <file> --part N", file=sys.stderr)
            return 2
        del args[at:at + 2]
    flags = {a for a in args if a.startswith("--")}
    positional = [a for a in args if not a.startswith("--")]
    if len(positional) != 1 or not flags <= {"--no-cache", "--refresh", "--brief", "--auto", "--outline"}:
        print("usage: extract_text.py <file> [--no-cache] [--refresh] [--brief | --auto] [--outline] [--part N]",
              file=sys.stderr)
        return 2
    path = Path(positional[0]).expanduser()
    if not path.exists() or not is_source(path):
        print(f"not a file: {path}", file=sys.stderr)
        return 1
    try:
        if "--no-cache" in flags:
            result = extract(path)
        else:
            result = extract_cached(path, refresh="--refresh" in flags)
        if "--outline" in flags or part:
            parts = split_parts(str(result.get("text", "")))
            if part:
                if not 1 <= part <= len(parts):
                    print(json.dumps({"status": "error", "error": f"--part 는 1~{len(parts)} 사이"}, ensure_ascii=False))
                    return 1
                title, body = parts[part - 1]
                result = {"path": str(path), "part": part, "parts": len(parts), "title": title,
                          "chars": len(body), "text": body}
            else:
                result = {"path": str(path), "chars": result.get("chars"), "parts": [
                    {"part": i, "title": t[:60], "chars": len(b)} for i, (t, b) in enumerate(parts, 1)]}
        elif "--brief" in flags:
            result = brief(result, 600)
        elif "--auto" in flags and result.get("long"):
            result = auto_brief(result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"path": str(path), "status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
