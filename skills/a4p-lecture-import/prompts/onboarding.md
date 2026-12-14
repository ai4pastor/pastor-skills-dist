# Onboarding Prompt (강의 정리)

목표: **강의안을 어디서 가져와, 볼트 어디에 어떤 분류로 쌓을지**만 여쭤 설정을 완성한다.
설교 정리·자료 정리와 같은 설정 파일을 쓰므로, 볼트·분류표가 이미 있으면 그대로 쓴다.

## 진행 원칙

- 한 번에 한 질문만. 답을 받으면 그 자리에서 확인하고 다음으로 넘어간다.
- **빈칸을 타이핑하게 두지 않는다.** 컴퓨터와 볼트를 먼저 훑어 후보를 번호로 제시한다(선택지로 여쭙기).
- 강의안·노트·분류표는 **읽기만** 한다. 설정 파일을 쓰기 전 미리보기를 보여 주고 승인을 받는다.
- **분류표·템플릿 노트는 열지 않는다** — `cat`·`head`·Read 로 보거나 출력하지 않는다. WORD 생성기 템플릿에는 OpenAI 키가 들어 있다
  (`find_word_template.py` 의 `do_not_open`). 값은 스크립트 출력만 쓰고, 못 읽으면 여쭙는다.
- 분류값은 그분의 **WORD 속성값 대시보드 글자 그대로**(표지 📩·🏷️·🔖·📝 포함) 쓴다.
- 호칭: 분류표의 D축이 Doctrine(목회자·크리스천)이면 「목사님」, Discipline(일반·학생·연구자)이면 이름 없이 높임말(필요하면 「선생님」).

## 먼저 — 이미 있는 설정 확인

```bash
python3 scripts/paths.py --ensure
python3 scripts/config_loader.py "{config}" --brief      # config_exists 가 true 일 때 (허용 목록은 개수만)
```

- 설정이 있고 `vault.path`가 채워져 있으면(설교 정리·자료 정리를 이미 쓰시는 분) → **이 문서의 질문 1~5만** 한다.
- 설정이 없으면 → `prompts/onboarding_new.md`(볼트·분류표)를 먼저 따른 뒤 이 문서의 질문 1로 돌아온다. 저장은 질문 5에서 한 번에 한다.

---

## 질문 1. 강의안은 어디에 있나요?

```bash
python3 scripts/find_sources.py --lectures
```

구글 드라이브·원드라이브·드롭박스·iCloud(키노트 폴더 포함)·문서·다운로드까지 훑은 폴더 후보(형식별 개수·최근 수정일 —
강의·강의안·교안·세미나 같은 이름을 먼저)를 제시한다.
한 번만 쓰는 파일이면 「파일을 이 창에 끌어다 놓으셔도 됩니다」라고 알리고 경로를 받는다 — 그 경우 `lectures.sources` 는 비워 둔다.
이어서 `python3 scripts/scan_inputs.py "{강의안 폴더}" --mode lecture` → 형식별 개수(키노트·파워포인트·한글·워드·Pages·PDF·녹취록),
설치가 필요한 도구(`ask_install` — PDF 약 8MB, 사진·스캔은 글자 인식), 못 읽는 형식(`manual_only`),
클라우드에서 아직 내려오지 않은 파일(`note_online_only`)을 알린다. 설치는 그 문구로 **한 번** 여쭙고 승인 뒤에만.

## 질문 1-1. 강의 노트 이름을 어떻게 정할까요?

원본 파일 이름은 그대로 두고, 볼트에 만드는 **강의 노트 이름만** 정한다. 내 강의안으로 예시를 먼저 만든다
(파일 하나만 받았으면 그 파일 경로를 넣는다):

```bash
python3 scripts/guess_naming.py "{강의안 폴더}" --mode lecture
```

```text
강의 노트 이름을 어떻게 정할까요? (내 강의안으로 만든 예시입니다)

  1) 문서 제목(첫 슬라이드)으로   teacher.key → 교사 교육 — 공과는 질문에서 시작한다.md
  2) 파일 이름 그대로            teacher.key → teacher.md
  3) 날짜_제목                  teacher.key → 261214_교사 교육 — 공과는 질문에서 시작한다.md   (날짜: 파일 이름, 없으면 파일 날짜)
```

- 예시는 `name_examples[].names` 에서 글자 그대로 — 파일마다 한 줄씩 세 가지를 나란히 보여 준다(두세 개).
- 추천은 `recommended`(첫 번째에 「(추천)」)와 그 까닭 `why`. 같은 제목으로 여러 번 하는 강의가 많으면 「날짜_제목」이 구별에 좋다고 한 줄 덧붙인다.
- 고른 값은 `options[고른 이름]` 의 세 설정(`lectures.title_source` · `lectures.main_note_pattern` · `lectures.date_fallback`)을 그대로 넣는다.
  문서 제목을 못 읽은 강의안은 파일 이름으로 채워진다.

## 질문 2. 정리한 강의 노트는 볼트 어느 폴더에 넣을까요?

```bash
python3 scripts/suggest_folders.py "{볼트}" --mode lecture
```

`lecture_folders` 후보를 번호로 제시하고, 새로 만들 자리는 `lecture_new.main`(`path`·`why` — 볼트의 있는 번호 뒤에 붙인 이름)을 함께 권한다.
출력에 `note_lecture` 가 있으면 그대로 전한다. → `lectures.main_folder`
강의 노트 = 강의안 원문을 그대로 보존한 노트 1개 + 조각 링크 목록. 새 강의안 초안도 기본으로 이 폴더에 둔다.

## 질문 3. 강의 조각(다시 쓸 한 생각짜리 메모)은 어느 폴더에 넣을까요?

`lecture_fragment_folders` 후보와 새 자리 `lecture_new.fragment` 를 제시한다(질문 2의 출력 그대로 — 다시 돌리지 않는다). 설교 조각(`output.fragment_folder`)·자료 조각(`materials.fragment_folder`) 폴더가 있으면
그 폴더들과는 **따로 두기를 권한다**(새 강의안을 짤 때 강의 조각만 골라 보기 쉽다). 설정에 없는 쪽 이야기는 하지 않는다. → `lectures.fragment_folder`

## 질문 4. (분류를 쓰시면) 강의 분류를 이렇게 할까요?

설정의 `classification.use_word` 가 꺼져 있으면 이 질문을 건너뛴다.

```bash
python3 scripts/parse_word_source.py "{볼트}/{classification.source_note}" --lecture --brief
```

`source_note` 가 비었으면 `python3 scripts/find_word_template.py "{볼트}"` 의 `recommended`. 출력의 `lecture_subset` 을 한 화면에 보여 드리고 고르게 한다 —
Outcome = `lecture_subset.outcome.recommended` · Route = `lecture_subset.route.recommended` · 조각 World = `lecture_subset.world.fragment_recommended`
(`lecture_subset.world.note` 가 있으면 함께). `lecture_subset.ask` 가 있으면 그 문구로 여쭙는다:

```text
강의 분류를 이렇게 하겠습니다. (분류표 글자 그대로)

  강의 노트 Outcome   {「강의」가 든 값 — 없으면 「모델이 강의마다 고름」}
  진행 단계(Route)    이미 한 강의 = {「완료」 성격 값}   ← 기본
                      준비 중인 강의안이면 정리할 때 「작업」으로 바꿔 드립니다
  조각 World          {「강의 조각」이 든 값 — 없으면 「조각 내용에 맞게 그때그때」}
```

- 선택지: 「이대로(추천)」 / 「조각 World 는 조각 내용에 맞게」 / 「Route 기본을 작업으로」.
- 분류표에 「강의」 성격 Outcome 이 없으면(크리스천·일반·학생 분류표) 「WORD 생성기에서 Outcome 에 「강의」를 더해 다시 받으셔도 됩니다 —
  지금은 강의마다 가까운 값으로 고르겠습니다」라고 한 줄 알린다. 값을 새로 만들지 않는다.
- 출력에 `double_marker` 가 있으면 그 `note` 를 그대로 전한다(값은 분류표 글자 그대로 — 이모지를 떼지 않는다).
→ `lectures.outcome` · `lectures.route` · `lectures.fragment_world`

## 질문 5. 이렇게 설정할까요?

아래 미리보기는 **화면에 보이게** 한다 — 답변 글에 그대로 쓰거나, 선택 창으로 물을 때는 미리보기 칸에 넣는다.
스크립트 출력은 화면에서 접혀 보이지 않으므로, 그것만 보여 주고 「위 미리보기대로 저장할까요?」라고 묻지 않는다.

```text
이렇게 설정하겠습니다.

  볼트            {vault}
  강의안 위치      {sources 또는 「그때그때 파일로」}  ({형식별 개수})
  노트 이름        {문서 제목 / 파일 이름 / 날짜_제목}   예) {name_examples[0] 의 고른 이름}
  강의 노트        {lectures.main_folder}   (새 강의안 초안도 여기)
  강의 조각        {lectures.fragment_folder}
  분류            Outcome {값} · Route {값} · 조각 World {값 또는 「조각마다」}
  성경구절 링크     {켬 / 끔 — 설교 정리 설정을 따름}
  같은 이름 노트    멈추고 물어봅니다

저장할까요? 저장하려면 "OK 저장"이라고 답해 주세요.
```

**묻지 않고 정하는 값**: `lectures.file_types`(기본 목록 — 키노트·파워포인트·한글·워드·Pages·PDF·MD·TXT 등) ·
`lectures.draft_folder: ""`(비면 강의 노트 폴더). 설교 정리·자료 정리의 값(`input`·`output`·`materials`·`sermon_kinds`·`naming`)은 건드리지 않는다.

**설정 파일 쓰기** — 「OK 저장」을 받은 뒤 한 명령으로 쓴다(스크립트 소스를 열어 설정 모양을 찾지 않는다 — 아래가 전부다):
- 설정이 있으면 그 파일을 파이썬 한 번으로 열어 `lectures.*` 값만 바꿔 다시 쓴다(다른 값과 분류 목록은 건드리지 않는다):
  `lectures.sources`(폴더를 고르셨으면 `["폴더"]`, 그때그때면 `[]`) · `lectures.main_folder` · `lectures.fragment_folder` ·
  질문 1-1 의 세 값(`lectures.title_source` · `lectures.main_note_pattern` · `lectures.date_fallback`) ·
  질문 4 의 `lectures.outcome` · `lectures.route` · `lectures.fragment_world`.
- 설정이 없으면 `prompts/onboarding_new.md` 의 「설정 파일 쓰기」대로 기본 설정에서 시작해 위 값과 볼트·분류 값을 함께 쓴다.

저장 뒤 `python3 scripts/config_loader.py "{config}" --brief` 로 확인하고, 강의안 한 편으로 SKILL.md B-3(견본)까지 보여 드린다.
