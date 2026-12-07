#!/usr/bin/env python3
"""사진·스캔 PDF 의 글자를 읽는다 (선택 기능 — 필요할 때만 설치).

    맥      : 애플 Vision (ocrmac)        — macOS 에 들어 있는 글자 인식, 한국어 지원
    윈도우  : Windows.Media.Ocr (winocr) — 윈도우에 들어 있는 글자 인식,
              「한국어 광학 문자 인식」 언어 기능이 깔려 있어야 한다

두 엔진 모두 컴퓨터 안에서만 돈다 — 원고를 밖으로 보내지 않는다.
설치는 `ensure_tools.py --install ocr` 가 스킬 전용 폴더에만 한다(승인 뒤).
"""
from __future__ import annotations

from pathlib import Path
import platform
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ensure_tools import activate_pylibs, module_available  # noqa: E402

# 페이지를 그림으로 바꿀 때의 배율 — 72dpi × 2.8 ≈ 200dpi (실측: 이보다 낮으면 작은 글씨를 놓친다)
RENDER_SCALE = 2.8
# 스캔 PDF 는 쪽수가 많으면 오래 걸린다 — 이 쪽수를 넘으면 앞부분만 읽고 알린다
MAX_OCR_PAGES = 60

MAC = platform.system() == "Darwin"
WINDOWS = platform.system() == "Windows"

KOREAN_LANGUAGE_GUIDE = (
    "윈도우의 한국어 글자 인식 기능이 없습니다. 설정 → 시간 및 언어 → 언어 및 지역 → 한국어 → "
    "언어 옵션 → 「광학 문자 인식」을 설치한 뒤 다시 시도해 주세요."
)


def engine_name() -> str:
    if MAC:
        return "ocrmac"
    if WINDOWS:
        return "winocr"
    return ""


def available() -> bool:
    """이 컴퓨터에서 글자 인식을 바로 쓸 수 있는가 (설치 여부만 본다)."""
    name = engine_name()
    return bool(name) and module_available(name) and module_available("PIL")


def unavailable_reason() -> str:
    if not engine_name():
        return "이 운영체제에서는 사진 속 글자 읽기를 지원하지 않습니다."
    return ("사진·스캔 문서의 글자를 읽으려면 글자 인식 도구가 필요합니다. "
            "스킬 전용 폴더에만 설치합니다: python3 scripts/ensure_tools.py --install ocr")


def _vision_lines(image) -> list[str]:
    from ocrmac import ocrmac  # type: ignore[import-not-found]

    found = ocrmac.OCR(image, language_preference=["ko-KR", "en-US"],
                       recognition_level="accurate").recognize()
    # Vision 의 상자 좌표는 아래에서 위로 잰다 — 위 → 아래, 왼쪽 → 오른쪽 순으로 맞춘다
    found = sorted(found, key=lambda r: (-round(r[2][1] + r[2][3], 2), r[2][0]))
    return [str(r[0]) for r in found if str(r[0]).strip()]


def _windows_lines(image) -> list[str]:
    import winocr  # type: ignore[import-not-found]

    try:
        result = winocr.recognize_pil_sync(image, "ko")
    except Exception as exc:  # noqa: BLE001 - 언어 기능이 없을 때 WinRT 가 여러 형태로 실패한다
        raise RuntimeError(f"{KOREAN_LANGUAGE_GUIDE} (원인: {exc})") from exc
    lines = result.get("lines") if isinstance(result, dict) else None
    if lines:
        return [str(line.get("text", "")) for line in lines if str(line.get("text", "")).strip()]
    text = result.get("text", "") if isinstance(result, dict) else str(result or "")
    return [ln for ln in str(text).splitlines() if ln.strip()]


def ocr_pil(image) -> str:
    """PIL 이미지 한 장 → 글자 (줄 단위)."""
    image = image.convert("RGB")
    if MAC:
        return "\n".join(_vision_lines(image))
    if WINDOWS:
        return "\n".join(_windows_lines(image))
    raise RuntimeError(unavailable_reason())


def ocr_image_file(path: Path) -> tuple[str, str]:
    """사진 파일 → (글자, 방법). 원본은 읽기만 한다."""
    if not available():
        raise RuntimeError(unavailable_reason())
    activate_pylibs()
    from PIL import Image  # type: ignore[import-not-found]

    # 경로 대신 바이트로 연다 — 한글 사용자 이름이 든 경로를 네이티브 라이브러리가 못 읽는 일을 피한다
    import io
    with Image.open(io.BytesIO(path.read_bytes())) as image:
        text = ocr_pil(image)
    return text, f"ocr-{engine_name()}"


def ocr_pdf(data: bytes, page_count: int) -> tuple[str, str, list[str]]:
    """스캔 PDF(바이트) → (글자, 방법, 경고). pypdfium2 로 쪽을 그림으로 바꿔 읽는다."""
    if not available():
        raise RuntimeError(unavailable_reason())
    activate_pylibs()
    import pypdfium2 as pdfium  # type: ignore[import-not-found]

    warnings: list[str] = []
    pdf = pdfium.PdfDocument(data)
    try:
        total = len(pdf)
        limit = min(total, MAX_OCR_PAGES)
        if total > limit:
            warnings.append(f"ocr_truncated: 스캔 문서가 {total}쪽이라 앞 {limit}쪽만 글자를 읽었습니다.")
        pages: list[str] = []
        for index in range(limit):
            page = pdf[index]
            try:
                image = page.render(scale=RENDER_SCALE).to_pil()
                pages.append(ocr_pil(image))
            finally:
                page.close()
    finally:
        pdf.close()
    return "\n\n".join(p for p in pages if p.strip()), f"ocr-{engine_name()}", warnings
