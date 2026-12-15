#!/usr/bin/env python3
"""설교 원본 파일을 스캔하고, 읽으려면 무엇이 필요한지 알려 준다.

    python3 scripts/scan_inputs.py <파일 또는 폴더> [--config config.json]

목회 현장의 원고 폴더는 형식이 섞여 있다 — 워드·한글·PDF·스캔본, 그리고 워드
잠금 파일이나 구글 드라이브 링크 파일처럼 설교가 아닌 것들. 어느 것을 읽을 수 있고,
어느 것은 왜 건너뛰며, 무엇을 설치해야 하는지를 한 번에 보고한다.

읽기 전용이다.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config_loader import load_config  # noqa: E402
from ensure_tools import (FORMATS, IMAGE_KEYS, activate_pylibs, check as check_tools, install_hint,  # noqa: E402
                          module_available)
from extract_text import (MAX_FILE_BYTES, SCANNED_CHARS_PER_PAGE, SUPPORTED, is_document_package,  # noqa: E402
                          is_source, iter_sources)
from note_utils import compare_key, sidecar_reason  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파이프로 실행돼도 한글·기호를 출력 (cp949 함정)
except (AttributeError, ValueError):
    pass

SKIP_LABELS = {
    "lock_file": "워드가 문서를 열어 둔 동안 만드는 임시 파일입니다",
    "mac_metadata": "macOS가 남긴 메타데이터 파일입니다",
    "hidden": "숨김 파일입니다",
    "google_stub": "구글 드라이브 링크 파일입니다 — 실제 문서가 아니라 주소 한 줄입니다. "
                   "드라이브에서 '다운로드 → Word(.docx)' 로 내려받아 주세요",
    "empty_or_cloud_placeholder": "0바이트입니다 — 클라우드에서 아직 내려오지 않았을 수 있습니다. "
                                  "파일을 한 번 열어 내려받은 뒤 다시 시도해 주세요",
    "unreadable": "파일 정보를 읽을 수 없습니다",
}


# 클라우드 「온라인 전용」 파일 — 크기는 있지만 내용이 아직 컴퓨터에 없다. 읽을 때 내려받느라 느리거나,
# 인터넷이 끊기면 못 읽는다. macOS: SF_DATALESS(구글 드라이브 스트리밍 · iCloud 저장 공간 최적화),
# 윈도우: RECALL_ON_DATA_ACCESS · RECALL_ON_OPEN · OFFLINE(원드라이브 「필요할 때 다운로드」).
MAC_DATALESS = 0x40000000
WIN_ONLINE_ONLY = 0x400000 | 0x40000 | 0x1000


def online_only(path: Path) -> bool:
    try:
        st = path.stat()
    except OSError:
        return False
    if getattr(st, "st_flags", 0) & MAC_DATALESS:
        return True
    return bool(getattr(st, "st_file_attributes", 0) & WIN_ONLINE_ONLY)


def icloud_placeholder(path: Path) -> bool:
    """iCloud 가 내려받기 전에 두는 자리표시 파일(「.설교.docx.icloud」)."""
    return path.name.startswith(".") and path.name.endswith(".icloud")


def package_size(path: Path) -> int:
    """꾸러미 폴더 안 파일 크기의 합."""
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def declared_types(config: dict | None, section: str = "input") -> set[str]:
    """설정에 적힌 가져올 형식. section = input(설교) · materials(자료) · lectures(강의)."""
    raw = ((config or {}).get(section, {}) or {}).get("file_types") or []
    return {f".{str(t).lower().lstrip('.')}" for t in raw}


def exclude_hit(path: Path, config: dict | None, section: str) -> str:
    """설교 정리 설정의 input.exclude_words(주보·광고 …)가 이름에 든 파일이면 그 낱말 — build_notes 와 같은 규칙."""
    if section != "input":
        return ""
    words = [str(w).strip() for w in ((config or {}).get("input", {}) or {}).get("exclude_words") or [] if str(w).strip()]
    stem = compare_key(path.stem).lower()
    for word in sorted(words, key=len, reverse=True):
        if compare_key(word).lower() in stem:
            return word
    return ""


# 스캔 PDF 미리 세기 — PDF 가 아주 많으면 앞의 것만 본다(시간).
SCANNED_CHECK_LIMIT = 400


def pdf_looks_scanned(path: Path) -> bool | None:
    """PDF 의 앞·가운데·끝 쪽에 글자가 거의 없으면 스캔본(True). PDF 도구가 없거나 못 열면 None.

    전체를 읽는 extract_text 의 판정(쪽당 글자 수)과 같은 기준을 표본 쪽에만 쓴다 — 표지만 그림인 PDF 를
    스캔본으로 잘못 보지 않게 앞쪽만 보지 않는다. 글자 인식 설치는 정리를 시작하기 전에 한 번만 묻기 위해서다.
    """
    try:
        import pypdfium2 as pdfium  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        # 경로 대신 바이트로 연다 — 한글 사용자 이름이 든 경로를 네이티브 라이브러리가 못 읽는 일을 피한다
        pdf = pdfium.PdfDocument(path.read_bytes())
    except Exception:  # noqa: BLE001 - 깨진·암호 PDF 는 추출 단계가 이유를 알린다
        return None
    try:
        total = len(pdf)
        if not total:
            return None
        sample = sorted({0, total // 2, total - 1})
        chars = 0
        for index in sample:
            page = pdf[index]
            try:
                textpage = page.get_textpage()
                try:
                    chars += len((textpage.get_text_bounded() or "").strip())
                finally:
                    textpage.close()
            finally:
                page.close()
        return chars / len(sample) < SCANNED_CHARS_PER_PAGE
    finally:
        pdf.close()


def check_scanned(files: list[dict[str, object]]) -> dict[str, object]:
    """PDF 가운데 스캔본을 미리 세어 `scanned: true` 를 붙이고, 글자 인식이 없으면 한 번만 물을 문구를 만든다.

    스캔본을 정리 도중에야 알면 모델이 PDF 를 그림으로 직접 열어 읽으려 하기 쉽다(쪽마다 그림 토큰).
    클라우드에만 있는 파일은 열면 내려받기가 시작되므로 보지 않는다.
    """
    rows = [r for r in files if r.get("suffix") == ".pdf" and not r.get("online_only")
            and 0 < int(r.get("size") or 0) <= MAX_FILE_BYTES]  # type: ignore[call-overload]
    if not rows:
        return {}
    activate_pylibs()
    if not module_available("pypdfium2"):
        return {"scanned_check": "pdf_tool_missing",
                "note_scanned_check": "PDF 도구를 설치한 뒤 같은 명령을 한 번 더 돌리면 스캔 PDF(글자가 그림으로만 든 PDF)가 "
                                      "몇 개인지 미리 알려 드립니다."}
    found: list[str] = []
    for row in rows[:SCANNED_CHECK_LIMIT]:
        if pdf_looks_scanned(Path(str(row["path"]))):
            row["scanned"] = True
            found.append(str(row["name"]))
    out: dict[str, object] = {"scanned_pdfs": len(found)}
    if len(rows) > SCANNED_CHECK_LIMIT:
        out["scanned_unchecked"] = len(rows) - SCANNED_CHECK_LIMIT
    if not found:
        return out
    out["scanned_examples"] = found[:5]

    import ocr_engine
    if ocr_engine.available():
        out["note_scanned"] = (f"스캔 PDF {len(found)}개는 글자 인식으로 읽습니다 — 쪽이 많으면 오래 걸리고, "
                               f"{ocr_engine.MAX_OCR_PAGES}쪽이 넘는 문서는 앞 {ocr_engine.MAX_OCR_PAGES}쪽만 읽습니다.")
    elif not ocr_engine.engine_name():
        out["note_scanned"] = (f"이 운영체제에서는 글자 인식을 할 수 없어 스캔 PDF {len(found)}개는 건너뜁니다 — "
                               "원고 파일(.hwp/.docx/.txt)이 있으면 그것을 가져와 주세요.")
    else:
        size = FORMATS["ocr"].get("size", "")
        windows = (" 윈도우에는 「한국어 광학 문자 인식」 기능도 있어야 합니다(설정 → 시간 및 언어 → 언어 및 지역 → "
                   "한국어 → 언어 옵션)." if ocr_engine.WINDOWS else "")
        out["ask_ocr"] = (f"글자가 그림으로만 들어 있는 스캔 PDF가 {len(found)}개 있습니다. 글자 인식 도구({size})를 "
                          f"스킬 전용 폴더에 설치하면 컴퓨터 안에서 읽습니다(원고를 밖으로 보내지 않습니다).{windows} "
                          "설치할까요, 이 파일들은 건너뛸까요?")
        out["ocr_install_cmd"] = install_hint(["ocr"])
    return out


def scan(path: Path, config: dict | None = None, section: str = "input") -> dict[str, object]:
    # Pages 꾸러미 폴더는 문서 하나 — 안으로 들어가지 않는다(iter_sources).
    candidates = [path] if is_source(path) else [p for p in iter_sources(path) if is_source(p)]
    declared = declared_types(config, section)
    excluded: dict[str, int] = {}

    files: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    by_suffix: dict[str, int] = {}
    undeclared: dict[str, int] = {}
    cloud_only: list[str] = []

    for p in sorted(candidates):
        suffix = p.suffix.lower()
        if icloud_placeholder(p):
            cloud_only.append(p.name[1:-len(".icloud")])
            skipped.append({"path": str(p), "name": p.name, "reason": "icloud_placeholder",
                            "note": "iCloud 에서 아직 내려오지 않은 파일입니다 — Finder 에서 「지금 다운로드」를 누른 뒤 다시 해 주세요"})
            continue
        reason = sidecar_reason(p)
        if reason:
            skipped.append({"path": str(p), "name": p.name, "reason": reason,
                            "note": SKIP_LABELS.get(reason, "")})
            continue
        if suffix not in SUPPORTED:
            skipped.append({"path": str(p), "name": p.name, "reason": "unsupported_type",
                            "note": f"{suffix or '확장자 없음'} 은 아직 읽지 못합니다. "
                                    ".hwp / .hwpx / .docx / .pdf / .txt 중 하나로 저장해 주세요"})
            continue
        if suffix == ".key" and section == "input" and suffix not in declared:
            # 설교 폴더의 키노트는 대개 설교 슬라이드다 — 원고로 가져올지 묻지 않고 1.9.0 전처럼 건너뛴다.
            skipped.append({"path": str(p), "name": p.name, "reason": "slides_not_manuscript",
                            "note": "키노트(.key)는 설교 원고로 정리하지 않습니다(설교 슬라이드). "
                                    "강의안이면 강의 정리(a4p-lecture-import)로 정리하세요"})
            continue

        word = exclude_hit(p, config, section) if not is_source(path) else ""
        if word:
            excluded[word] = excluded.get(word, 0) + 1
            continue
        by_suffix[suffix] = by_suffix.get(suffix, 0) + 1
        in_scope = (not declared) or suffix in declared
        if not in_scope:
            undeclared[suffix] = undeclared.get(suffix, 0) + 1
        try:
            size = package_size(p) if is_document_package(p) else p.stat().st_size
        except OSError:
            size = 0
        row = {"path": str(p), "name": p.name, "suffix": suffix,
               "supported": True, "in_config_scope": in_scope, "size": size}
        if online_only(p):
            row["online_only"] = True
            cloud_only.append(p.name)
        files.append(row)

    result: dict[str, object] = {
        "input": str(path),
        "count": len(files) + len(skipped),
        "supported": len(files),
        "by_suffix": dict(sorted(by_suffix.items(), key=lambda kv: -kv[1])),
        "declared_file_types": sorted(s.lstrip(".") for s in declared) if declared else [],
        "skipped": skipped,
        "files": files,
    }

    if excluded:
        result["excluded_by_words"] = excluded
        result["note_excluded"] = ("설교가 아니라서 빼기로 정한 파일 " + " · ".join(f"{w} {n}개" for w, n in excluded.items())
                                   + " 은 정리하지 않습니다(원본은 그대로).")

    if cloud_only:
        result["online_only"] = len(cloud_only)
        result["online_only_examples"] = cloud_only[:5]
        result["note_online_only"] = (f"클라우드에만 있고 컴퓨터에는 아직 내려오지 않은 파일이 {len(cloud_only)}개 있습니다. "
                                      "읽을 때 내려받느라 느릴 수 있고, 인터넷이 끊기면 못 읽습니다 — 구글 드라이브는 폴더 오른쪽 클릭 → "
                                      "「오프라인 사용 가능」, iCloud·원드라이브는 「지금 다운로드」·「항상 이 장치에 유지」를 권합니다.")

    if undeclared:
        labels = " · ".join(f"{suffix}({count}편)" for suffix, count in undeclared.items())
        result["undeclared_found"] = {suffix.lstrip("."): count for suffix, count in undeclared.items()}
        result["ask_undeclared"] = (f"설정에는 없지만 {labels} 파일이 있습니다. 이 형식도 함께 "
                                    f"가져올까요? (설정의 {section}.file_types 에 추가합니다)")

    # 실제로 발견된 형식만 도구를 점검한다 — 없는 형식 때문에 설치를 권하지 않는다.
    # 사진 형식은 글자 인식(ocr) 도구 하나로 본다.
    found = {("ocr" if s.lstrip(".") in IMAGE_KEYS else s.lstrip(".")) for s in by_suffix}
    keys = sorted(found & set(FORMATS))
    if keys:
        tools = check_tools(keys)
        info: dict[str, object] = {"formats": tools["formats"], "needs_install": tools["needs_install"],
                                   "pylibs": tools["pylibs"], "pip_available": tools["pip_available"]}
        if tools["needs_install"]:
            info["install_cmd"] = tools.get("install_cmd", "")
            result["ask_install"] = tools.get("ask", "")
        if tools.get("manual_only"):
            result["manual_only"] = tools["manual_only"]
        result["tools"] = info

    result.update(check_scanned(files))

    if not files:
        result["note"] = "읽을 수 있는 파일을 찾지 못했습니다. 건너뛴 목록(skipped)의 이유를 확인해 주세요."
    return result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="설교 원본·자료 스캔")
    parser.add_argument("input")
    parser.add_argument("--config", help="config.json 경로 (file_types 범위 판정용)")
    parser.add_argument("--mode", choices=["sermon", "material", "lecture"], default="sermon",
                        help="sermon = input.file_types, material = materials.file_types, "
                             "lecture = lectures.file_types 로 범위 판정")
    args = parser.parse_args(argv[1:])

    path = Path(args.input).expanduser()
    if not path.exists():
        print(json.dumps({"error": f"경로를 찾을 수 없습니다: {path}"}, ensure_ascii=False))
        return 1
    config = load_config(args.config) if args.config else None
    section = {"material": "materials", "lecture": "lectures"}.get(args.mode, "input")
    print(json.dumps(scan(path, config, section), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
