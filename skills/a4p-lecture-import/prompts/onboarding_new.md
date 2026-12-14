# Onboarding Prompt — 처음 쓰시는 분 (강의 정리)

설정 파일이 아직 없을 때만 읽는다(설교 정리·자료 정리를 한 번도 설정하지 않은 분).
여기서 **볼트와 분류표**를 정한 뒤 `prompts/onboarding.md` 의 질문 1로 돌아가고, 저장은 그 문서의 질문 5에서 한 번에 한다.
진행 원칙(한 번에 한 질문 · 선택지로 · 분류표·템플릿 노트는 열지 않음 · 호칭)은 `prompts/onboarding.md` 와 같다.

## 질문 0. 옵시디언 볼트가 어디에 있나요?

```bash
python3 scripts/find_sources.py --vaults
```

후보를 번호로 제시한다. 못 찾으면 「옵시디언에서 볼트 이름 오른쪽 클릭 → Reveal in Finder(윈도우: 탐색기에서 보기)」로 확인하는 법을 한 줄 알린다.
경로를 받으면 곧바로 `python3 scripts/suggest_folders.py "{볼트}" --mode lecture` — 폴더 후보(`lecture_folders`·`lecture_fragment_folders`·새 자리 `lecture_new`)와
분류 정본(`word_notes`)이 한 번에 나온다(onboarding.md 질문 2·3에서 그대로 쓴다).

## 질문 0-1. 분류(WORD)를 쓰시나요?

```bash
python3 scripts/find_word_template.py "{볼트}"
python3 scripts/parse_word_source.py "{볼트}/{recommended}" --lecture --brief    # 값 목록 대신 개수·추천·D축
```

- 1번 후보는 `find_word_template.py` 의 `recommended`(대시보드가 있으면 늘 대시보드)다. `kind: template`(전자동 템플릿)은 대시보드가 없을 때만 쓴다.
  `value_notes.folders` 가 있으면 「값 노트 {count}개가 「{path}」에 있어 강의 노트·조각의 분류가 그 노트들로 이어집니다」라고 한 줄 알린다.
- 허용 목록은 분류표 **전체**다(`counts` — World N · Outcome N · Route N · D N). 저장 뒤 `--fill-config` 로 넣는다(아래).
- 출력에 `double_marker` 가 있으면 그 `note` 를 그대로 전한다(값은 분류표 글자 그대로 — 이모지를 떼지 않는다).
- 출력의 `d_axis` 로 분류표의 D축을 알 수 있다 — `분류표의 D축을 「Discipline — 주제 분류」로 읽었습니다` 처럼 한 줄로 확인받는다.
  `Doctrine` → 신학·신앙 주제 / `Discipline` → 주제·학습·연구 키워드. 빈 값이면 `d_axis.ask` 로 한 번 여쭙는다.
- 분류 노트가 없으면: 「WORD 생성기로 만든 대시보드를 볼트에 넣고 다시 하기(추천)」 / 「분류 없이」 중에서 고르게 한다.
- 분류를 쓰면 함께 켠다(묻지 않는다): `use_word: true` · `route_scalar: true` · `single_world: true` · `wrap_values_in_wikilink: true` · `fragment_word: "full"`.
- 성경구절 링크: D축이 Doctrine 이면 켜고(`[[요3_16]]` 꼴), Discipline 이면 끈다(`bible.enabled: false`).

## 설정 파일 쓰기 (onboarding.md 질문 5에서 「OK 저장」을 받은 뒤)

`python3 scripts/config_loader.py`(인자 없이)가 내놓는 기본 설정에서 시작해 아래 값만 채워 `{config}` 에 한 명령으로 쓴다
(스크립트 소스를 열어 설정 모양을 찾지 않는다 — 아래가 전부다):
`vault.path` · `lectures.*`(onboarding.md 질문 5의 목록) · 분류를 쓰면 `classification.use_word: true` 와 위에서 함께 켜는 값 ·
`classification.d_axis`·`d_label` · D축이 Discipline 이면 `bible.enabled: false`. 분류 목록 네 개는 비워 둔다 — 바로 뒤 명령이 대시보드 전체를 넣는다.
아래 꼴 그대로 파이썬 한 번(`python3 - <<'EOF' … EOF`)으로 쓴다 — `{…}` 자리만 정한 값으로 바꾸고, 분류를 쓰지 않으면 `classification` 줄은 뺀다:

```python
import json, os, subprocess, sys
env = dict(os.environ, PYTHONIOENCODING="utf-8")   # 윈도우에서도 한글이 깨지지 않게
cfg = json.loads(subprocess.run([sys.executable, "scripts/config_loader.py"], capture_output=True,
                                text=True, encoding="utf-8", env=env).stdout)   # 기본 설정
cfg["vault"]["path"] = r"{볼트}"
cfg["lectures"].update({"sources": [r"{강의안 폴더}"], "main_folder": "{강의 노트 폴더}", "fragment_folder": "{강의 조각 폴더}",
                        "title_source": "{…}", "main_note_pattern": "{…}", "date_fallback": "{…}",
                        "outcome": "{…}", "route": "{…}", "fragment_world": "{…}"})
cfg["classification"].update({"use_word": True, "route_scalar": True, "single_world": True, "wrap_values_in_wikilink": True,
                              "fragment_word": "full", "d_axis": "{Doctrine 또는 Discipline}", "d_label": "{d_axis 의 이름}"})
cfg["bible"]["enabled"] = {True — D축이 Discipline 이면 False}
with open(r"{config}", "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
```

이어서 분류표 전체를 넣는다:

```bash
python3 scripts/parse_word_source.py "{볼트}/{분류표}" --fill-config "{config}" --approve WRITE
```

출력의 `summary` 를 한 줄로 알리고, `ask`(분류표에 없는 값)가 있으면 그 값만 다시 고르게 한다.
