# vendor — 스킬 안에 함께 넣은 순수 파이썬 라이브러리

설치 없이(윈도우·맥 기본 파이썬 3.9+) 한글·RTF 문서를 읽으려고 원본 그대로 넣었다.
**고치지 않는다.** 판을 바꿀 때는 원본 배포판에서 같은 파일을 통째로 다시 복사하고 이 표를 고친다.

| 폴더 | 판 | 원본 | 라이선스 | 쓰는 곳 |
|---|---|---|---|---|
| `syhwp/` | 0.0.8 | PyPI `syhwp` (github.com/sysphere/syhwp) | MIT — `LICENSES/syhwp-0.0.8-MIT.txt` | `.hwp` · `.hwpx` (표·배포용 문서 포함) |
| `olefile/` | 0.47 | PyPI `olefile` (github.com/decalage2/olefile) | BSD-2-Clause — `LICENSES/olefile-0.47-BSD-2-Clause.txt` | syhwp 가 `.hwp` 상자 구조를 읽을 때 |
| `striprtf/` | 0.0.35 | PyPI `striprtf` (github.com/joshy/striprtf) | BSD-3-Clause — `LICENSES/striprtf-0.0.35-BSD-3-Clause.txt` | `.rtf` |

넣은 파일: 각 패키지의 `.py` 파일만(문서·시험·`__main__`·타입 표시 파일 제외).
점검(2026-12-02): 네트워크·외부 명령 실행·동적 실행 코드 없음. 맥 시스템 파이썬 3.9.6 에서 컴파일·한글 시험 문서 19개 중 17개 읽기
(못 읽은 2개 = HWP 3.x 옛 형식, 암호 걸린 문서 — 둘 다 안내 문구로 처리).
