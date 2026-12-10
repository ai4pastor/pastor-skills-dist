# Onboarding Prompt (자료 정리)

목표: **자료를 어디서 가져와, 볼트 어디에 넣을지**만 여쭤 설정을 완성한다. 분류표·볼트는 이미 있으면 그대로 쓴다.

## 진행 원칙

- 한 번에 한 질문만. 답을 받으면 그 자리에서 확인하고 다음으로 넘어간다.
- **빈칸을 타이핑하게 두지 않는다.** 컴퓨터와 볼트를 먼저 훑어 후보를 번호로 제시한다(선택지로 여쭙기).
- 원고·노트·분류표는 **읽기만** 한다. 설정 파일을 쓰기 전 미리보기를 보여 주고 승인을 받는다.
- **분류표·템플릿 노트는 열지 않는다** — `cat`·`head`·Read 로 보거나 출력하지 않는다. WORD 생성기 템플릿에는 OpenAI 키가 들어 있다
  (`find_word_template.py` 의 `do_not_open`). 값은 스크립트 출력만 쓰고, 못 읽으면 여쭙는다.
- 분류의 기준은 그분의 **WORD 속성값 대시보드 전체**다. 자료는 무엇이든 될 수 있어 설교용으로 좁힌 목록을 쓰지 않고,
  값은 표지(📩·🏷️·🔖·📝)까지 글자 그대로 넣는다 — 그래야 자료·조각의 분류가 대시보드·값 노트와 이어진다.
- 호칭: 분류표의 D축이 Doctrine(목회자·크리스천)이면 「목사님」, Discipline(일반·학생·연구자)이면 이름 없이 높임말(필요하면 「선생님」).

## 먼저 — 이미 있는 설정 확인

```bash
python3 scripts/paths.py --ensure
python3 scripts/config_loader.py "{config}" --brief      # config_exists 가 true 일 때 (허용 목록은 개수만)
```

- 설정이 있고 `vault.path`·분류(`classification.use_word`)가 채워져 있으면 → **질문 1~3만**(1-1 이름 규칙 포함) 하고 확인으로 간다(설교 정리 설정을 함께 쓴다).
  다만 분류 목록이 대시보드 전체인지 먼저 본다 — 설교 정리(1.8.1 까지)가 저장한 목록은 설교용으로 좁거나(World 몇 개 · Outcome 「설교」 하나)
  표지가 빠져 있어, 그대로 쓰면 공문·강의안도 설교로 분류된다:

  ```bash
  python3 scripts/parse_word_source.py "{볼트}/{classification.source_note}" --fill-config "{config}"
  ```

  `source_note` 가 비었으면 `python3 scripts/find_word_template.py "{볼트}"` 의 `recommended`(대시보드)를 쓴다.
  `status: preview` 면 그 `summary` 를 질문 6 미리보기의 「분류」 줄에 넣고, 「OK 저장」 때 함께 맞춘다. `unchanged` 면 그대로 둔다.
  출력에 `double_marker` 가 있으면 그 `note` 를 그대로 전한다 — 분류표 값 앞에 이모지가 두 번 붙은 값(「🏷️ 📜 설교」)이 있다는 뜻이다. 값은 분류표 글자 그대로 쓴다(값 노트와 이어지도록 — 이모지를 떼지 않는다).
- 설정이 없으면 → 질문 0(볼트)·질문 4(분류표)까지 함께 한다.

---

## 질문 0. (설정이 없을 때) 옵시디언 볼트가 어디에 있나요?

```bash
python3 scripts/find_sources.py --vaults
```

후보를 번호로 제시한다. 못 찾으면 「옵시디언에서 볼트 이름 오른쪽 클릭 → Reveal in Finder(윈도우: 탐색기에서 보기)」로 확인하는 법을 한 줄 알린다.
경로를 받으면 곧바로 `python3 scripts/suggest_folders.py "{볼트}"` — 폴더 후보(`material_folders`·`fragment_folders`)와 분류 정본(`word_notes`)이 한 번에 나온다.

## 질문 1. 정리할 자료는 어디에 있나요?

```bash
python3 scripts/find_sources.py --materials
```

구글 드라이브·원드라이브·드롭박스·iCloud·문서·다운로드까지 훑은 폴더 후보(형식별 개수·최근 수정일 — 강의·자료·독서·보고서 같은 이름을 먼저)를 제시한다.
한 번만 쓰는 파일이면 「파일을 이 창에 끌어다 놓으셔도 됩니다」라고 알리고 경로를 받는다 — 그 경우 `materials.sources` 는 비워 둔다.
이어서 `python3 scripts/scan_inputs.py "{자료 폴더}" --mode material` → 형식별 개수, 설치가 필요한 도구(`ask_install` — PDF 약 8MB,
사진·스캔은 글자 인식), 못 읽는 형식(`manual_only`), 클라우드에서 아직 내려오지 않은 파일(`note_online_only`)을 알린다.
설치는 그 문구로 **한 번** 여쭙고 승인 뒤에만.

## 질문 1-1. 자료 노트 이름을 어떻게 정할까요?

원본 파일 이름은 그대로 두고, 볼트에 만드는 **자료 노트 이름만** 정한다. 내 자료로 예시를 먼저 만든다
(파일 하나만 받았으면 그 파일 경로를 넣는다):

```bash
python3 scripts/guess_naming.py "{자료 폴더}" --mode material
```

```text
자료 노트 이름을 어떻게 정할까요? (내 자료로 만든 예시입니다)

  1) 문서 제목(첫 줄)으로   youth.pptx → 청소년부 수련회 — 빛과 소금.md
  2) 파일 이름 그대로       youth.pptx → youth.md
  3) 날짜_제목             youth.pptx → 261202_청소년부 수련회 — 빛과 소금.md   (날짜: 파일 이름, 없으면 파일 날짜)
```

- 예시는 `name_examples[].names` 에서 글자 그대로 — 파일마다 한 줄씩 세 가지를 나란히 보여 준다(두세 개).
- 추천은 `recommended`(첫 번째에 「(추천)」)와 그 까닭 `why` — 파일 이름이 영어·번호 위주면 문서 제목, 이미 제목이 잘 적혀 있으면 파일 이름.
- `note` 가 있는 예시(스캔 PDF 등)는 「도구를 설치한 뒤에 문서 제목을 읽습니다 — 지금은 파일 이름」이라고 함께 적는다.
- 고른 값은 `options[고른 이름]` 의 세 설정(`materials.title_source` · `materials.main_note_pattern` · `materials.date_fallback`)을 그대로 넣는다.
  문서 제목을 못 읽은 자료는 파일 이름으로 채워진다.

## 질문 2. 정리한 자료 노트는 볼트 어느 폴더에 넣을까요?

`suggest_folders.py` 의 `material_folders` 후보를 번호로 제시한다(없으면 새 폴더 이름을 권한다 — 예: `자료`). → `materials.main_folder`
자료 노트 = 원문을 그대로 보존한 노트 1개 + 조각 링크 목록.

## 질문 3. 자료 조각(재사용할 작은 메모)은 어느 폴더에 넣을까요?

`fragment_folders` 후보를 제시한다. 설교 정리 설정(`output.fragment_folder`)이 있으면 그 폴더와는 **따로 두기를 권한다**
(설교 조각과 섞이면 찾기 어렵다) — 설교 정리를 쓰지 않는 분께는 설교 조각 이야기를 하지 않는다. → `materials.fragment_folder`

## 질문 4. (분류가 아직 없을 때) 분류(WORD)를 쓰시나요?

```bash
python3 scripts/find_word_template.py "{볼트}"        # word_notes 가 비었거나 1번이 템플릿일 때
python3 scripts/parse_word_source.py "{볼트}/{recommended}" --material --brief    # 값 목록 대신 개수·추천·D축
```

- 1번 후보는 `find_word_template.py` 의 `recommended`(대시보드가 있으면 늘 대시보드 — 인박스·910 PKM 어디에 있든)다.
  `kind: template`(전자동 템플릿)은 대시보드가 없을 때만 쓴다. `value_notes.folders` 가 있으면 「값 노트 {count}개가 「{path}」에 있어
  자료의 분류가 그 노트들로 이어집니다」라고 한 줄 알린다.
- 허용 목록은 분류표 **전체**다(`counts` — World N · Outcome N · Route N · D N). 「OK 저장」 뒤 `--fill-config` 로 넣는다(질문 6).
- 출력에 `double_marker` 가 있으면 그 `note` 를 그대로 전한다 — 분류표 값 앞에 이모지가 두 번 붙은 값(「🏷️ 📜 설교」)이 있다는 뜻이다. 값은 분류표 글자 그대로 쓴다(값 노트와 이어지도록 — 이모지를 떼지 않는다).
- 출력의 `d_axis` 로 분류표의 D축을 알 수 있다 — `분류표의 D축을 「Discipline — 주제 분류」로 읽었습니다` 처럼 한 줄로 확인받는다.
  `Doctrine` → 신학·신앙 주제 / `Discipline` → 주제·학습·연구 키워드. 빈 값이면 `d_axis.ask` 로 한 번 여쭙는다.
- 분류 노트가 없으면: 「WORD 생성기로 만든 대시보드를 볼트에 넣고 다시 하기(추천)」 / 「분류 없이」 중에서 고르게 한다.
  「강의 표준 분류표(`data/word_preset.a4p.json`)」는 신학 분류(Doctrine) 분류표라 설교 정리 설정이 있는 분(목회자)께만 함께 제시한다 —
  일반 자료만 정리하시는 분께는 꺼내지 않는다.
- 분류를 쓰면 함께 켠다(묻지 않는다): `use_word: true` · `route_scalar: true` · `single_world: true` · `wrap_values_in_wikilink: true` · `fragment_word: "full"`.

## 질문 5. 진행 단계(Route) 확인

`material_subset.ask` 문구 그대로 — 밖에서 새로 들여온 자료라 「입력」 성격 값을 권한다. → `materials.route`
(설정에 이미 분류가 있으면 `parse_word_source.py` 를 다시 돌리지 않고 `classification.route_values` 에서 「입력」이 든 값을 권한다.)

## 질문 6. 이렇게 설정할까요?

아래 미리보기는 **화면에 보이게** 한다 — 답변 글에 그대로 쓰거나, 선택 창으로 물을 때는 미리보기 칸에 넣는다.
스크립트 출력은 화면에서 접혀 보이지 않으므로, 그것만 보여 주고 「위 미리보기대로 저장할까요?」라고 묻지 않는다.

```text
이렇게 설정하겠습니다.

  볼트            {vault}
  자료 위치        {sources 또는 「그때그때 파일로」}  ({형식별 개수})
  노트 이름        {문서 제목 / 파일 이름 / 날짜_제목}   예) {name_examples[0] 의 고른 이름}
  자료 노트        {materials.main_folder}
  자료 조각        {materials.fragment_folder}
  분류            {대시보드 이름} 전체 — World N · Outcome N · Route N · D N (글자 그대로 · 대시보드·값 노트와 이어짐)
                  D축 Doctrine/Discipline · 진행 단계 {route}   {좁은 목록을 맞추면: (지금 설정: World 3 · Outcome 1 …)}
  조각 분류        조각마다 W·O·R·D·태그 (World 는 조각 내용에 맞게)
  성경구절 링크     {켬 / 끔 — D축이 Discipline 이면 끔}
  같은 이름 노트    멈추고 물어봅니다

저장할까요? 저장하려면 "OK 저장"이라고 답해 주세요.
```

**묻지 않고 정하는 값**: `materials.fragment_world: ""`(조각 내용에 맞게) ·
`materials.file_types`(기본 목록 — 한글·워드·PDF·파워포인트·엑셀·CSV·ODT·EPUB·HTML·RTF·DOC·MD·TXT·Pages) · `bible.enabled`(D축이 Discipline 이면 `false`).
설교 정리 설정의 다른 값(`input`·`output`·`sermon_kinds`·`naming`)은 건드리지 않는다.

**설정 파일 쓰기** — 「OK 저장」을 받은 뒤 한 명령으로 쓴다(스크립트 소스를 열어 설정 모양을 찾지 않는다 — 아래가 전부다):
- 설정이 없으면 `python3 scripts/config_loader.py`(인자 없이)가 내놓는 기본 설정에서 시작해 이 값만 채워 `{config}` 에 쓴다:
  `vault.path` · `materials.sources`(폴더를 고르셨으면 `["폴더"]`, 그때그때면 `[]`) · `materials.main_folder` · `materials.fragment_folder` ·
  질문 1-1 의 세 값(`materials.main_note_pattern` · `materials.title_source` · `materials.date_fallback`) · `materials.route` ·
  분류를 쓰면 `classification.use_word: true` · `classification.d_axis`·`d_label` · D축이 Discipline 이면 `bible.enabled: false`.
  분류 목록 네 개는 비워 둔다 — 바로 뒤 `--fill-config` 가 대시보드 전체를 넣는다.
- 설정이 있으면 그 파일을 파이썬 한 번으로 열어 위 `materials.*` 값만 바꿔 다시 쓴다(설교 정리 값과 분류 목록은 건드리지 않는다).

**분류 목록은 손으로 옮겨 적지 않는다.** 설정을 쓴 바로 뒤(또는 설정이 이미 있으면 「OK 저장」 뒤) 분류표 전체를 스크립트로 넣는다:

```bash
python3 scripts/parse_word_source.py "{볼트}/{분류표}" --fill-config "{config}" --approve WRITE
```

출력의 `summary` 를 한 줄로 알리고, `ask`(분류표에 없는 값)가 있으면 그 값만 다시 고르게 한다.
저장 뒤 `python3 scripts/config_loader.py "{config}" --brief` 로 확인하고, 자료 한 편으로 SKILL.md B-3(견본)까지 보여 드린다.
