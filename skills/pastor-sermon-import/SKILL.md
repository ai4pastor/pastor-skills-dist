---
name: pastor-sermon-import
description: 목회자의 기존 설교 파일(한글 .hwp/.hwpx · 워드 .docx · PDF · .md/.txt 등)을 개인 Obsidian vault에 메인 설교 노트 + 설교 조각 노트 + 성경구절 링크 + WORD 분류로 정리하는 스킬(세밀 설정판). 조각마다 W·O·R·D·태그를 모두 붙이고, 견본 한 편을 먼저 보여 틀을 승인받은 뒤 나머지를 같은 틀로 만들며, 쓰기 전 자동 검토에서 걸린 조각은 다시 승인받는다. 원고가 구글 드라이브·원드라이브에 있어도 찾아서 가져오고, 설교 구분(대예배·수요·새벽)별로 나눠 준다. 트리거 — "/pastor-sermon-setup", "/pastor-sermon-import [경로]", "설교 옵시디언으로 정리해줘", "설교 import".
---

# pastor-sermon-import

> **목사님께 보이는 글은 첫 줄부터 모두 한국어로 쓴다.** 도구를 부르기 전후의 짧은 진행 설명까지 한국어다 —
> 예) 「설정 파일이 아직 없어 첫 설정을 시작하겠습니다.」(✗ "Config doesn't exist → first setup.")
> 파일 경로 · 명령 · 설정 이름만 원문 그대로 둔다.

목사님이 가진 설교 원고를 자기 Obsidian vault에 맞게 정리하는 스킬이다.
한 편마다 메인 설교 노트 1개 + 의미 단위로 나눈 설교 조각 노트 N개가 **같은 틀**로 분류·연결된다.

## 핵심 원칙 (절대 위반 금지)

1. 원본 설교 파일은 절대 수정·이동·삭제하지 않는다.
2. 기존 Obsidian 노트는 절대 덮어쓰지 않는다.
3. 실제 쓰기 전 항상 미리보기를 먼저 보여준다. 목사님이 명시적으로 승인하기 전에는 vault에 파일을 만들지 않는다.
4. WORD/doctrine 값은 **config 허용 목록 안에서만** 고른다. 목록에 없는 값은 비슷해 보여도 새로 만들지 않는다.
5. tags는 한 단어 한국어, **띄어쓰기 금지**.
6. frontmatter는 YAML 표준 파서로 다루지 않는다 — `"[[...]]"` 값이 파괴된다. 스크립트가 만드는 형식을 그대로 쓴다.
7. 저장 경로는 문장에서 추측하지 말고 `scripts/paths.py`가 알려주는 값을 쓴다 (Step 0).
8. **조각도 메인 노트와 같은 틀** — 조각마다 W·O·R·D·tags 를 모두 붙인다. 모델은 D·tags 만 정하고 나머지는 스크립트가 채운다.
9. **견본 한 편 → 틀 승인 → 나머지.** 여러 편을 정리할 때 첫 편으로 실제 노트 모양을 먼저 보여 드린다.
10. **자동 검토에서 「고칠 것」이 나오면 쓰지 않는다.** 목록을 보여 드리고 다시 승인받은 뒤 걸린 조각만 고친다.
11. **목사님께 보이는 글은 모두 한국어로, 보여 드릴 것은 화면에 보이게.** 도구 사이의 짧은 진행 설명까지 한국어로 쓴다.
    설정·견본·검토 미리보기는 답변 글이나 선택 창의 미리보기 칸에 넣는다 — 스크립트 출력은 화면에서 접혀 보이지 않으므로
    그것만으로 「보여 드렸다」고 치지 않는다. 파일 이름·성경 약어·숫자는 스크립트 출력에서 글자 그대로 옮긴다.
12. **스크립트는 실행만 하고 소스는 열지 않는다.** `scripts/*.py` 를 `cat`·`sed`·`grep`·Read 로 읽어 검토 기준·제목 길이 같은 규칙을 미리 맞추려 하지 않는다 — 규칙은 `prompts/` 문서에 있고, 걸리는 것은 `review` 출력의 `message`·`fix` 가 알려 준다(소스를 읽으면 시간과 토큰이 크게 늘어난다).

## 명령 1: `/pastor-sermon-setup` — 최초 설정

목사님 환경을 인터뷰하고 설정 파일을 만든다. `prompts/onboarding.md`를 따라 **한 번에 한 질문씩** 진행한다.

0. `python3 scripts/paths.py --ensure` — 출력의 `config` 값이 아래의 `{config}`다.
1. `prompts/onboarding.md`의 질문 순서대로 인터뷰한다. 묻기 전에 후보를 만든다:
   - `python3 scripts/find_sources.py --vaults` / `python3 scripts/find_sources.py` — 볼트와 **설교 원고 폴더**(클라우드 포함) 후보
   - `python3 scripts/suggest_folders.py "{볼트}"` — 저장 폴더·분류 정본·설교 템플릿 후보
   - `python3 scripts/find_word_template.py "{볼트}"` — 템플릿 폴더·900번대 세팅 폴더에서 분류 정본 찾기
   - `python3 scripts/guess_naming.py "{설교 폴더}"` — 설교 구분·날짜·파일명 규칙 추론(이름 꼴 묶음 · 설교 아닌 파일 ·
     날짜 없는 원고 · 노트 이름 예시 — `--labels` · `--date-fallback` · `--default-kind` 로 다시)
   - `python3 scripts/scan_inputs.py "{설교 폴더}"` → `ask_install` 이 있으면 그 문구로 한 번 여쭙고 승인 뒤 `python3 scripts/ensure_tools.py --install {형식}`
   - **분류 노트**가 있으면 `python3 scripts/parse_word_source.py "{노트 경로}" --sermon-only` — 설교용 값과 함께
     **`d_axis`(D축이 Doctrine 인지 Discipline 인지)**를 돌려준다. 그 노트는 수정하지 않는다.
   - 분류표에서 **강의 표준 프리셋**을 고르면 `data/word_preset.a4p.json`을 읽어 허용 목록을 채운다(고른 뒤에만).
2. 답변으로 config JSON을 구성한다(`examples/config.example.json`과 같은 형식). D축이 Discipline 이면 `bible.enabled: false` 로 둔다.
3. 완성된 config 미리보기를 보여주고 "OK 저장" 승인을 받아 `{config}`에 저장한다.
4. `python3 scripts/config_loader.py "{config}" --brief`로 유효성을 확인한다(허용 목록은 개수만).
5. 설교 한 편으로 아래 Step 3(견본)까지 보여 드린다.

터미널에 익숙한 목사님이라면 `python3 scripts/setup_profile.py` 대화형 위저드를 대신 안내해도 된다.

## 명령 2: `/pastor-sermon-import [파일 또는 폴더]` — 정리

### Step 0. 경로 확인 (항상 먼저)

```bash
python3 scripts/paths.py --ensure
```

출력의 `config`·`fragments_dir`·`word_dir`를 이후 `{config}`·`{fragments_dir}`·`{word_dir}`로 쓴다.
`{fragments_dir}`·`{word_dir}`에 이전 실행의 청크 파일이 남아 있으면 새 정리를 시작하기 전에 비운다
(끊긴 정리를 이어서 하는 경우면 그대로 둔다).

### Step 1. 준비 확인

```bash
python3 scripts/config_loader.py "{config}" --brief      # 허용 목록은 개수만 — 목록은 Step 4 에서 --word-list
python3 scripts/scan_inputs.py "{입력 경로}" --config "{config}"
```

- config가 없으면 정리를 진행하지 말고 `/pastor-sermon-setup`을 먼저 안내한다.
- 읽는 형식: 한글 `.hwp`·`.hwpx`, 워드 `.docx`, `.pdf`, `.md`, `.txt` (+ `.rtf`·`.odt`·`.doc`(맥) 등).
  한글·워드는 **설치 없이** 읽는다. PDF만 처음 한 번 도구(약 8MB)가 필요하다 — `ask_install` 이 있으면 그 문구로 여쭙고
  승인 뒤 `python3 scripts/ensure_tools.py --install pdf`. 스캔 PDF는 글자 인식(`--install ocr`)이 있어야 읽는다.
- `skipped`(구글 드라이브 링크 파일·워드 잠금 파일·0바이트·미지원 형식)와 `manual_only`(이 컴퓨터에서 못 읽는 형식 — 다른 형식으로 저장 안내)를 그대로 보고한다.
- `ask_undeclared`가 있으면 그 형식도 함께 가져올지 여쭙고 `input.file_types`를 늘린다.

### Step 2. 추출 (스크립트 — 토큰을 쓰지 않는다)

```bash
python3 scripts/extract_text.py "{파일 경로}"
```

JSON의 `text`가 분석할 본문이다. 원본은 읽기 전용이고, 결과는 캐시되어 이후 단계가 다시 변환하지 않는다.
`warnings`는 그대로 전한다 — `scanned_pdf`·`short_text`·`broken_chars`는 그냥 넘기면 빈(또는 깨진) 노트가 된다는 신호다.
`long: true`(2만 자 넘음)면 분석 전에 여쭙는다 — 「장별로 나눠 분석」 / 「원문만 넣기(조각 없이)」.

### Step 3. 견본 한 편 — 「이 틀로 할까요?」 ★

여러 편을 정리할 때는 **첫 편만** 끝까지 분석해 실제 노트 모양을 먼저 보여 드린다(한 편이면 이것이 곧 마지막 승인이다).

1. 첫 편을 Step 4 ②대로 분석해 `{fragments_dir}/chunk-01.json` **파일 하나**에 저장한다(조각과 분류를 함께 — Step 4 ③ 형식).
2. 그 파일 하나로 미리보기를 돌린다:
   ```bash
   python3 scripts/build_notes.py "{첫 편 경로}" --config "{config}" --chunks "{fragments_dir}" --show-form --review
   ```
3. `form_preview`(메인 노트 + 조각 2개의 실제 모양)와 `review`(자동 검토) 결과를 보여 드리고 선택지로 여쭙는다:
   「이 틀로 나머지 진행」 / 「조각을 고치고 싶다」 / 「분류·태그를 고치고 싶다」.
   고치고 싶다고 하시면 그 말씀을 **나만의 규칙**(Step 0 출력의 `custom_rules` 파일)에 적어 드리고 견본을 다시 만든다 —
   스킬 파일은 고치지 않는다(업데이트해도 규칙이 남는다).

### Step 4. 나머지 분석 (5편씩 묶어서)

남은 원고를 **5편 안팎의 묶음**으로 나눠 묶음마다 ①~④를 처리한다(chunk-02, 03, …). 묶음이 끝나면 결과가 파일로
저장돼 있으니 그 원고들은 잊고 다음 묶음으로 — 질문 없이 `10/50편 정리 중…` 한 줄만 알린다.

**도구는 적게 부른다** — 도구를 부를 때마다 앞 대화 전체를 다시 읽어 토큰이 는다. 묶음마다 추출은 한 명령,
저장은 파일 하나, 제목 대조와 미리보기는 한 명령으로 한다.

**① 추출** — 묶음의 원고를 한 명령으로 함께 뽑는다(Step 2 캐시를 쓴다):
`for f in "{원고 1}" "{원고 2}"; do python3 scripts/extract_text.py "$f"; done`

**② 분석 (한 편에 한 번)** — 본문을 **한 번만** 읽고 함께 만든다:
- `prompts/split_fragments.md` 규칙 그대로 조각 분해 — 💡 예화 판별·「본 설교 적용:」 짝 포함
- `use_word: true`면 `prompts/word_classify.md` 규칙 그대로 설교 전체 분류(D축 뜻은 `classification.d_axis`)
- 분류 목록은 `python3 scripts/config_loader.py "{config}" --word-list` 로 **세션에 한 번만** 본다(대시보드 묶음째 몇 줄 — 대분류 > 소분류 · D 절). 설정 파일·분류표·JSON 을 통째로 열지 않는다(토큰 절약).
  값은 그 목록의 글자 그대로 — 앞 표지(📩·🏷️·📝·🔖)는 적지 않아도 저장할 때 대시보드 글자로 붙는다.
- `custom_rules_exists: true`면 그 파일을 먼저 읽고 문체·구성 규칙 위에 덧입힌다.

**③ 저장** — `{fragments_dir}/chunk-NN.json` **파일 하나**(조각과 분류를 함께):

```json
{
  "{입력 파일명 또는 절대경로}": {
    "fragments": [
      {
        "title": "명제형 조각 제목",
        "kind": "argument|exposition|illustration|application|doctrine",
        "bullets": ["본문 근거가 있는 개조식 글머리"],
        "doctrine": ["허용 목록 안의 값 0~3개"],
        "tags": ["한단어태그 3~8개"]
      }
    ],
    "word": { "world": ["1개"], "outcome": ["1개"], "route": ["1개"], "doctrine": ["3~6개 또는 빈 배열"], "tags": ["3~8개"] }
  }
}
```

조각의 W·O·R 은 넣지 않는다 — 스크립트가 조각용 World·메인 노트의 O·R 로 채운다. `use_word: false`면 `word` 는 뺀다.
(옛 방식 — 조각 `{fragments_dir}` · 분류 `{word_dir}` 두 파일을 `--fragments`·`--word` 로 — 도 그대로 동작한다.)

**④ 제목 대조 + 미리보기 (한 명령)** — 저장한 청크의 제목을 기존 조각과 대조하고 바로 Step 5 미리보기까지:

```bash
python3 scripts/list_fragments.py --config "{config}" --match-file "{fragments_dir}/chunk-NN.json" --extra "{fragments_dir}" \
  && python3 scripts/build_notes.py "{입력 경로}" --config "{config}" --chunks "{fragments_dir}" --resume --review
```

의미가 같은 기존 제목이 있으면 **그 제목을 글자 그대로** 쓰도록 그 조각만 청크에서 고친다. 고칠 것이 없으면 그대로 Step 5 로.

### Step 5. 미리보기 + 자동 검토 ★

```bash
python3 scripts/build_notes.py "{입력 경로}" --config "{config}" --chunks "{fragments_dir}" --resume --review
```

- 보여 드릴 것: 만들어질 파일 수, 구분별 편수(`by_sermon_kind`), 충돌(`conflicts`), **병합 대상(`merges`)**, 건너뜀, 재개로 건너뜀(`resumed`), 경고.
- **`review`** — `errors`(고칠 것)·`warnings`(살펴볼 것)를 원고·조각별 표로 보여 드린다(`lines` 한 줄 요약 + `items[].issues`).
  - 고칠 것·살펴볼 것이 있으면 선택지로 여쭙는다: 「걸린 조각만 고쳐 다시 검토(추천)」 / 「이대로 진행」 / 「직접 말하기」.
  - 고칠 때는 **걸린 조각만** 청크 JSON 에서 고치고(`fix` 안내대로) Step 5를 다시 돌린다 — 원고 전체를 다시 분석하지 않는다.
    「조각이 너무 적음」처럼 원고를 다시 봐야 하는 것만 그 원고의 캐시된 본문을 다시 읽는다.
  - `status`가 `pass`가 될 때까지, 또는 목사님이 「이대로 진행」을 고르실 때까지 반복한다.
- "허용 목록 밖 값 제외" 경고는 다시 돌릴 필요 없다 — 스크립트가 이미 걸러냈다.
- 충돌이 있으면 그 설교는 만들지 않는다는 사실을 알리고, **충돌만 건너뛰고 나머지를 진행할지** 여쭙는다(승인 시 `--skip-conflicts`).
- `merges`가 있으면 파일 목록과 추가될 글머리 수를 보여주고 따로 승인받는다(기존 frontmatter 는 그대로, 새 글머리만 끝에).

### Step 6. 승인 후 쓰기

목사님이 명시적으로 승인한 경우에만:

```bash
python3 scripts/build_notes.py "{입력 경로}" --config "{config}" --chunks "{fragments_dir}" --resume \
  --write --approve WRITE
```

- 쓰기 직전에 자동 검토를 다시 돈다. 「고칠 것」이 남아 있으면 `blocked_review`로 멈춘다 —
  목사님이 그 목록을 보고 「이대로 진행」을 고르셨을 때만 `--accept-review`를 붙인다.
- 충돌 건너뛰기를 승인받았다면 `--skip-conflicts`를 붙인다. 출력의 `manifest` 경로를 기억한다.

### Step 7. 검증 (필수)

```bash
python3 scripts/verify_output.py "{manifest 경로}" --config "{config}"
```

`status`가 `blocked`면 **보고 전에 반드시 고친다** — 깨진 링크는 메인 노트의 링크를 실제 조각 파일명으로,
허용 목록 밖 값·빠진 분류 축은 허용 값으로 Edit 한 뒤 다시 돌려 `ok`를 확인한다.

### Step 8. 보고

```text
처리 완료: {N}편  ({구분별 편수})
메인 노트: {경로}
설교 조각: 신규 {A}개(💡 예화 {E}개) · 병합 {C}개(글머리 +{D}개) · 건너뜀 {B}개
자동 검토: {pass / 고친 것 X건 · 그대로 둔 것 Y건}
성경구절: {M}개 링크 · 확인 필요 {K}개
분류: {WORD 요약}
읽지 못한 파일 · 경고: {있으면 이유와 함께}
로그: {manifest 경로}

📚 한눈에 보기
  · 설교 데스크 플러그인 → 설정의 폴더에 「{메인 설교 폴더}」와 「{조각 폴더}」를 추가
  · 성경구절 플러그인 → 「설교 폴더」를 「{메인 설교 폴더}」로 — 구절마다 이 설교들이 「인용한 설교」로 보인다
```

빨간 링크(아직 노트가 없는 성경구절)는 정상이라는 사실을 함께 알린다.

## 설교 조각 원칙

- 조각은 논증·해석·예화·적용 단위로 나눈다. 개수는 설교 길이·내용에 비례한다(억지로 늘리거나 욱여넣지 않는다).
- 제목은 명제형, 예화는 `💡 {이야기 이름} - {핵심}`. Obsidian 금지 문자(`: ? / \ * < > | " # ^ [ ]`)를 쓰지 않는다.
- 💡 제목 ⇔ 마지막 글머리 `본 설교 적용: …` — 둘은 함께 다닌다. 명제 조각의 적용은 `→`.
- 조각 노트 속성은 메인 노트와 같은 틀: `created · modified · world · outcome · route · doctrine · tags · 성경구절`.
  W = 조각용 값, O·R = 메인 노트 값, D(0~3)·tags(3~8) = 그 조각 내용 기준. (`classification.fragment_word: "light"`면 옛 방식.)
- 메인 노트에는 `## [[조각 파일명]]` + 글머리로 연결된다. 조각 노트에는 `## [[제목]]` 헤딩을 넣지 않는다.
- 같은 제목의 조각이 이미 있으면 `fragment_collision_policy`에 따른다. `merge`는 새 글머리만 끝에 붙이고 기존 frontmatter를 그대로 둔다.

## 성경구절 원칙

- 본문의 모든 성경구절을 추출한다. 약어(`요 3:16`)와 풀어쓴 이름(`요한복음 3장 16절`) 모두 인식된다.
- 링크 형식 기본값은 `[[요3_16]]` (수강생 공통 표준 · 성경구절 플러그인의 구절 노트 이름과 같다). `bible.link_style`로 변경 가능.
- 범위 구절은 `bible.range_policy`에 따라 개별 절 확장(기본) 또는 범위 유지.
- 절 번호가 없는 표현(`시편 23편`)은 자동 링크하지 않고 "확인 필요한 성경구절"로 남긴다.
- 추출은 `scripts/extract_bible_refs.py`가 결정론적으로 한다. Claude가 임의로 링크를 만들지 않는다. `bible.enabled: false`면 하지 않는다.

## 제공 스크립트

- `scripts/paths.py` — config·작업파일 경로 (`--ensure`로 폴더 생성). 모든 단계의 경로 출처
- `scripts/config_loader.py` — config 계약 로드·검증 (없는 키는 기본값으로 자동 보충 — 옛 설정도 그대로 읽힘)
- `scripts/setup_profile.py` — 터미널 대화형 설정 위저드 (보조)
- `scripts/find_sources.py` · `suggest_folders.py` · `find_word_template.py` · `guess_naming.py` — 볼트·원고·폴더·분류 정본·파일명 규칙 찾기
- `scripts/parse_word_source.py` — 분류 노트 → 허용 목록 (`--sermon-only` 설교용 부분집합 · `d_axis` Doctrine/Discipline 판별 · `--explain`)
- `scripts/ensure_tools.py` — 형식별 변환 도구 점검·격리 설치 (`--check` / `--install pdf|ocr`)
- `scripts/scan_inputs.py` — 입력 스캔 (형식별 집계·건너뛴 이유·도구 필요 여부)
- `scripts/extract_text.py` — 원고 → 글자. 한글 = 스킬에 포함된 syhwp(설치 없음) · 워드 = pandoc(있으면)/내장 리더 · PDF = pypdfium2 → pdftotext → pypdf · 그 밖의 형식 = `doc_readers.py` · 사진·스캔 = `ocr_engine.py`. 품질 검사(띄어쓰기 무너짐·깨진 글자)와 내용 해시 캐시
- `scripts/extract_bible_refs.py` · `extract_meta.py` — 성경구절·날짜·제목·본문 추출
- `scripts/build_notes.py` — 미리보기 / `--show-form`(견본 모양) · `--review`(자동 검토) / `--write --approve WRITE`일 때만 실제 생성. 청크 폴더 입력·`--resume`·`--skip-conflicts` 지원
- `scripts/review_plan.py` — 쓰기 전 자동 검토(조각 품질·조각마다 WORD 완비·💡 짝·근거 없는 분류값)
- `scripts/verify_output.py` — manifest 기반 출력 검증
- `scripts/vendor/` — 스킬 안에 함께 넣은 순수 파이썬 라이브러리(syhwp·olefile·striprtf, 라이선스 포함)
