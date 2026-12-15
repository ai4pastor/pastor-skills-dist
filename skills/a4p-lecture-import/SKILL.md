---
name: a4p-lecture-import
description: 내가 한 강의의 강의안(키노트 .key · 파워포인트 · 한글 .hwp/.hwpx · 워드 · 애플 Pages · PDF · 녹취록 .txt/.md 등)을 Obsidian에 정리한다. 강의안 원문을 그대로 보존한 강의 노트 1개 + 한 생각짜리 강의 조각 N개를 만들고, WORD 분류(W·O·R·D)와 태그를 붙인다. 쌓인 강의 조각으로 주제·대상·길이에 맞춘 새 강의안 초안도 짠다(조각 링크 + 단원별 시간 + 빈틈). 목회자(D = Doctrine)와 일반 수강생(D = Discipline) 모두 자기 WORD 분류표를 그대로 쓴다. 견본 한 편을 먼저 보여 틀을 승인받고, 쓰기 전 자동 검토에서 걸린 조각은 다시 승인받는다. 트리거 — "/a4p-lecture-import", "강의 정리해줘", "강의안 정리해줘", "강의 조각으로 나눠줘", "강의안 옵시디언에 넣어줘", "이 주제로 N분 강의안 짜줘", "강의 조각으로 강의안 만들어줘". 남에게 받은 강의 자료·세미나 자료집은 자료 정리(a4p-material-import)가 맡는다.
---

# a4p-lecture-import

> **보이는 글은 첫 줄부터 모두 한국어로 쓴다.** 도구를 부르기 전후의 짧은 진행 설명까지 한국어다 —
> 예) 「강의 정리 설정이 아직 없어 첫 설정을 시작하겠습니다.」(✗ "Config doesn't exist → first setup.")
> 파일 경로 · 명령 · 설정 이름만 원문 그대로 둔다.

내가 한 강의를 Obsidian에 **같은 틀**로 쌓는다 — 강의 노트(강의안 원문 보존 + 조각 링크) 1개와 강의 조각(한 생각 = 한 노트) N개.
쌓인 조각으로 새 강의안 초안을 짠다(C). 설교 원고는 「설교 정리」(`pastor-sermon-basic`), 남에게 받은 자료는 「자료 정리」(`a4p-material-import`)가 맡는다.
세 스킬은 같은 설정 파일을 함께 쓴다.

**호칭**: 분류표의 D축이 Doctrine(목회자·크리스천)이면 「목사님」, Discipline(일반·학생·연구자)이면 이름 없이 높임말.

## 핵심 원칙 (절대 위반 금지)

1. 원본 파일은 절대 수정·이동·삭제하지 않는다. 기존 Obsidian 노트는 절대 덮어쓰지 않는다.
2. 실제 쓰기 전 항상 미리보기를 보여주고, 명시적 승인 전에는 vault에 파일을 만들지 않는다.
3. 분류값은 config 허용 목록(= 그 사람의 WORD 대시보드의 값 **전체**) 안에서만, **표지(📩·🏷️·🔖·📝)까지 글자 그대로** 고른다.
   목록에 없는 값은 만들지 않는다.
4. tags는 한 단어 한국어, 띄어쓰기 금지. frontmatter는 YAML 표준 파서로 다루지 않는다.
5. 저장 경로는 `scripts/paths.py` 출력을 쓴다. 변환은 스크립트가 한다 — 파일을 모델이 해석하지 않는다(토큰 절약).
6. **견본 한 편 → 틀 승인 → 나머지.** 자동 검토의 「고칠 것」은 목록을 보여 드리고 다시 승인받는다.
7. **보이는 글은 모두 한국어로, 보여 드릴 것은 화면에 보이게.** 도구 사이의 짧은 진행 설명까지 한국어로 쓴다.
   설정·견본·검토 미리보기는 답변 글이나 선택 창의 미리보기 칸에 넣는다 — 스크립트 출력은 화면에서 접혀 보이지 않으므로
   그것만으로 「보여 드렸다」고 치지 않는다. 파일 이름·성경 약어·숫자는 스크립트 출력에서 글자 그대로 옮긴다.
8. **분류표·템플릿 노트는 스크립트로만 읽는다.** `cat`·`head`·Read 로 열거나 출력하지 않는다 — WORD 생성기 템플릿에는
   OpenAI 키가 들어 있다(`find_word_template.py` 의 `do_not_open`). 스크립트가 값을 못 읽으면 여쭙는다.
9. **스크립트는 실행만 하고 소스는 열지 않는다.** `scripts/*.py` 를 `cat`·`sed`·`grep`·Read 로 읽어 검토 기준·제목 길이 같은 규칙을 미리 맞추려 하지 않는다 — 규칙은 `prompts/` 문서에 있고, 걸리는 것은 `review` 출력의 `message`·`fix` 가 알려 준다(소스를 읽으면 시간과 토큰이 크게 늘어난다).
10. **강의안·자료 파일은 Read 로 열지 않는다.** 키노트·파워포인트·PDF·사진·한글·워드의 글자는 `scripts/extract_text.py` 가 뽑는다 —
    PDF를 Read 로 열면 쪽마다 그림으로 들어가 토큰이 크게 늘고, 그 그림은 대화에 남아 도구를 부를 때마다 다시 읽힌다.
    글자를 못 뽑은 파일(스캔본 · 깨진 파일)은 직접 열어 읽으려 하지 말고 건너뛰어, 보고에 이유와 함께 남긴다.

## 명령: `/a4p-lecture-import [파일 또는 폴더]` · 「이 주제로 N분 강의안 짜줘」

```bash
python3 scripts/paths.py --ensure
```

출력의 `config`·`fragments_dir`·`word_dir`를 `{config}`·`{fragments_dir}`·`{word_dir}`로 쓴다. 이전 실행의 청크 파일이
남아 있으면 새 정리 전에 비운다(끊긴 정리를 이어서 하는 경우면 그대로 둔다).

- 요청이 **새 강의안 짜기**(주제·대상·길이로 강의안을 만들어 달라)면 → **C**.
- 설정이 없거나 `lectures.main_folder`·`fragment_folder`가 비어 있으면 **A. 첫 설정**, 아니면 **B. 강의 정리**.

## A. 첫 설정 (한 번만)

`prompts/onboarding.md`를 그대로 따른다 — 설교 정리·자료 정리 설정이 있으면 강의안 위치 → **노트 이름 규칙**(문서 제목 ·
파일 이름 · 날짜_제목 — 내 파일 예시) → 강의 노트 폴더 → 강의 조각 폴더 → 강의 분류(Outcome·Route·조각 World) → 확인.
설정이 없으면 그 문서가 `prompts/onboarding_new.md`(볼트·분류표)로 먼저 안내한다. 저장 뒤 강의안 한 편으로 B-3(견본)까지 보여 드린다.

## B. 강의 정리

### B-1. 준비 확인

```bash
python3 scripts/config_loader.py "{config}" --brief      # 허용 목록은 개수만 — 목록은 B-4 에서 --word-list
python3 scripts/scan_inputs.py "{입력 경로}" --config "{config}" --mode lecture
```

키노트·파워포인트·한글·워드·Pages·엑셀·CSV·ODT·EPUB·HTML·RTF는 **설치 없이** 읽는다(옛 워드 .doc 은 맥만 — 윈도우는 .docx로 저장 안내).
PDF는 처음 한 번 도구(약 8MB), 사진·스캔 문서는 글자 인식 도구가 필요하다 — `ask_install` 문구로 여쭙고 승인 뒤
`python3 scripts/ensure_tools.py --install pdf`(또는 `ocr`). `skipped`·`manual_only`는 이유와 함께 보고한다.

분류를 쓰는 설정이면 분류 목록이 대시보드 전체인지 본다(설교 정리가 저장한 목록은 1.8.1 까지 설교용으로 좁고 표지가 빠져 있었다):

```bash
python3 scripts/parse_word_source.py "{볼트}/{classification.source_note}" --fill-config "{config}"
```

`source_note` 가 비었으면 `python3 scripts/find_word_template.py "{볼트}"` 의 `recommended`. `status: preview` 면 `summary` 를 보여 드리고
「분류표 전체로 맞출까요?」 → 승인 뒤 같은 명령에 `--approve WRITE`. `unchanged` 면 그대로 진행한다.
출력에 `double_marker` 가 있으면 그 `note` 를 그대로 전한다 — 분류표 값 앞에 이모지가 두 번 붙은 값(「🏷️ 📜 설교」)이다. 값은 바꾸지 않는다(값 노트와 이어지도록 분류표 글자 그대로). 이번 대화에서 이미 전했으면 다시 전하지 않는다.

### B-2. 추출 (스크립트)

```bash
python3 scripts/extract_text.py "{파일 경로}" --brief
```

`--brief`는 길이·앞부분만 돌려준다(본문 전체를 미리 읽지 않는다). `warnings`는 그대로 전한다.
키노트·파워포인트는 슬라이드마다 `## 슬라이드 N` 머리와 `> 발표자 노트:` 줄로 나온다.
- **긴 강의안**(`long: true`, 2만 자 넘음 — 긴 녹취록·교재)은 분석 전에 선택지로 여쭙는다:
  「원문만 넣기 — 조각 없이 원문과 분류만(토큰 아주 적음)」 / 「골라서 분석 — 장 목록에서 고른 장만 조각으로」 / 「전체 분석 — 장마다 차례로(오래 걸림)」.
  장 목록은 `python3 scripts/extract_text.py "{파일}" --outline`, 한 장의 본문은 `--part N`.
  「원문만 넣기」면 조각 목록을 빈 배열(`[]`)로 저장하고, 분류는 `--brief`의 앞부분과 제목으로 정한다.
- 짧은 강의안은 `python3 scripts/extract_text.py "{파일}"`로 본문 전체를 받아 분석한다.

### B-3. 견본 한 편 — 「이 틀로 할까요?」

여러 편이면 **첫 편만** 끝까지 분석해 모양을 먼저 보여 드린다(한 편이면 이것이 곧 마지막 승인이다).

1. 첫 편을 B-4 ②대로 분석해 `{fragments_dir}/chunk-01.json` **파일 하나**에 저장한다(조각과 분류를 함께 — B-4 ③ 형식).
2. ```bash
   python3 scripts/build_notes.py "{첫 편 경로}" --mode lecture --config "{config}" --chunks "{fragments_dir}" --show-form --review
   ```
3. `form_preview`(강의 노트 + 조각 2개의 실제 모양)와 `review` 결과를 보여 드리고 선택지로 여쭙는다:
   「이 틀로 나머지 진행」 / 「조각을 고치고 싶다」 / 「분류·태그를 고치고 싶다」.
   고칠 점은 **나만의 규칙**(`custom_rules`)에 그 말씀대로 적고 견본을 다시 만든다(스킬 파일은 고치지 않는다).

### B-4. 나머지 분석 (5편까지 한 묶음)

**도구는 적게 부른다** — 도구를 부를 때마다 앞 대화 전체를 다시 읽어 토큰이 는다. 묶음마다 추출은 한 명령,
저장은 파일 하나, 제목 대조와 미리보기는 한 명령으로 한다. 편마다 따로 추출하거나 파일을 나눠 쓰지 않는다.

남은 강의안을 5편까지 한 묶음으로(chunk-02, 03, …). 질문 없이 `10/50편 정리 중…` 한 줄만 알린다.

**① 추출** — 묶음의 강의안을 한 명령으로 함께 뽑는다(B-2 캐시를 쓴다 · 긴 강의안은 B-2 대로):
`for f in "{강의안 1}" "{강의안 2}"; do python3 scripts/extract_text.py "$f"; done`

**② 분석 (한 편에 한 번)** — 본문을 **한 번만** 읽고 함께 만든다:
- `prompts/split_lecture.md` 규칙 그대로 조각 분해(💡 사례 · 🛠️ 실습·도구 판별 · 「본 강의 적용:」 짝 · 조각마다 World 1개 · 끝에 슬라이드 위치)
- 분류를 쓰면 `prompts/word_classify.md` 규칙 그대로 강의안 전체 분류(D축 뜻은 `classification.d_axis`).
  Route 는 이미 한 강의면 「완료」, 준비 중인 강의안이면 「작업」 성격 값 — 사용자가 「준비 중」이라고 했거나 강의안에 그렇게 드러날 때만
  그 편의 `word.route` 에 「작업」 값을 넣는다(넣지 않으면 설정의 기본 Route). Outcome 은 설정 `lectures.outcome` 이 있으면 스크립트가 넣는다.
- 분류 목록은 `python3 scripts/config_loader.py "{config}" --word-list` 로 **세션에 한 번만** 본다(대시보드 묶음째 몇 줄 — 대분류 > 소분류 · D 절). 설정 파일·분류표·JSON 을 통째로 열지 않는다(토큰 절약).
  값은 그 목록의 글자 그대로 — 앞 표지(📩·🏷️·📝·🔖)는 적지 않아도 저장할 때 대시보드 글자로 붙는다.
  규칙 문서 두 개와 분류 목록은 첫 분석 때 **한 명령으로** 함께 읽는다(`cat` 두 개 + `--word-list`).
- `custom_rules_exists: true`면 그 파일을 먼저 읽고 덧입힌다.

**③ 저장** — `{fragments_dir}/chunk-NN.json` **파일 하나**(조각과 분류를 함께):

```json
{
  "{입력 파일명}": {
    "fragments": [
      {
        "title": "명제형 조각 제목",
        "kind": "argument|exposition|application|illustration|practice|quote|doctrine",
        "bullets": ["강의안 근거가 있는 개조식 글머리 (슬라이드 N)"],
        "world": ["허용 목록 값 1개 — 조각 내용에 맞게(설정에 조각 World 가 있으면 이 칸은 빼기)"],
        "doctrine": ["허용 목록 값 0~3개"],
        "tags": ["한단어태그 3~8개"]
      }
    ],
    "word": { "world": ["1개"], "outcome": ["1개"], "route": ["준비 중인 강의안일 때만 「작업」 값 1개 — 아니면 빼기"], "doctrine": ["3~6개 또는 빈 배열"], "tags": ["3~8개"] }
  }
}
```

조각의 O·R 은 넣지 않는다 — 스크립트가 강의 노트 값으로 채운다. 분류를 쓰지 않으면 `word` 는 뺀다.
`word.route` 를 빼면 설정의 기본 Route(`lectures.route` — 보통 「완료」)가 들어가고, 설정에도 없으면 「완료」 성격 값을 직접 넣는다.
Outcome 은 설정 `lectures.outcome` 이 있으면 그 값으로 고정된다.

**④ 제목 대조 + 미리보기 (한 명령)** — 저장한 청크의 제목을 기존 강의 조각과 대조하고 바로 B-5 미리보기까지:

```bash
python3 scripts/list_fragments.py --mode lecture --config "{config}" --match-file "{fragments_dir}/chunk-NN.json" --extra "{fragments_dir}" \
  && python3 scripts/build_notes.py "{입력 경로}" --mode lecture --config "{config}" --chunks "{fragments_dir}" --resume --review
```

의미가 같은 기존 제목이 있으면 **그 제목을 글자 그대로** 쓰도록 그 조각만 청크에서 고친다(같은 생각이 여러 강의에서 한 조각으로 이어진다).
고칠 것이 없으면 그대로 B-5 로.

### B-5. 미리보기 + 자동 검토

```bash
python3 scripts/build_notes.py "{입력 경로}" --mode lecture --config "{config}" --chunks "{fragments_dir}" --resume --review
```

- 보여 드릴 것: 만들어질 파일 수, 충돌, 건너뜀, 재개로 건너뜀, 기존 조각에 이어 붙는 것, 경고.
- **강의안별 분류** — `summary.classification` 을 표로(강의 노트 · World · Outcome · Route · D). 강의 주제와 영역이 맞는지,
  Route 가 완료·작업 중 맞는 쪽인지 쓰기 전에 함께 본다.
- **`review`** — `lines`와 `items[].issues`(조각별 고칠 것·살펴볼 것)를 표로 보여 드리고 선택지로 여쭙는다:
  「걸린 조각만 고쳐 다시 검토(추천)」 / 「이대로 진행」 / 「직접 말하기」.
  고칠 때는 **걸린 조각만** 청크 JSON 에서 고치고 B-5를 다시 돌린다(강의안 전체를 다시 분석하지 않는다).
  「골라서 분석」으로 몇 장만 나눈 강의안의 `fragments-few`(조각이 적을 수 있음)는 고치지 않고 그대로 둔다 — 고르지 않은 장은 원문으로 남는다.
- 충돌이 있으면 그 강의안은 만들지 않는다는 사실을 알리고 **충돌만 건너뛰고 나머지를 진행할지** 여쭙는다.

### B-6. 승인 후 쓰기

```bash
python3 scripts/build_notes.py "{입력 경로}" --mode lecture --config "{config}" --chunks "{fragments_dir}" --resume --write --approve WRITE
```

「고칠 것」이 남아 있으면 `blocked_review`로 멈춘다 — 목록을 보고 「이대로 진행」을 고르셨을 때만 `--accept-review`.
충돌 건너뛰기를 승인받았다면 `--skip-conflicts`. 출력의 `manifest` 경로를 기억한다. 쓰기와 B-7 검증은 한 명령으로 이어 붙여도 된다(`&&`).

### B-7. 검증 (필수)

```bash
python3 scripts/verify_output.py "{manifest 경로}" --config "{config}"
```

`blocked`면 **보고 전에 반드시 고친다**(깨진 링크 → 실제 조각 파일명, 허용 목록 밖·빠진 분류 축 → 허용 값) 뒤 다시 돌려 `ok` 확인.
`word_links.summary`(분류 링크가 대시보드 값과 같은지 · 값 노트로 이어지는지)는 보고에 그대로 옮긴다.

### B-8. 보고

```text
정리 완료: {N}편
강의 노트: {경로}
조각: 신규 {A}개(💡 사례 {E}개 · 🛠️ 실습 {P}개) · 기존 조각에 이어 붙임 {M}개 · 건너뜀 {B}개
자동 검토: {pass / 고친 것 X건 · 그대로 둔 것 Y건}
분류: {요약 — D축 이름 포함} · {word_links.summary}
읽지 못한 파일 · 경고: {있으면 이유와 함께}
로그: {manifest 경로}

🧩 다음에 — 「이 주제로 40분 강의안 짜줘」라고 하시면 쌓인 강의 조각으로 새 강의안 초안을 짭니다.
📚 한눈에 보기 — 설교 데스크 플러그인 → 설정의 폴더에 「{강의 노트 폴더}」와 「{강의 조각 폴더}」를 추가하면
                 설교·자료·강의 조각을 함께 찾을 수 있다(분류·태그로 검색)
```

## C. 새 강의안 짜기 — 쌓인 강의 조각으로

`prompts/compose.md`를 읽고 그대로 따른다(이 일을 할 때만 읽는다). 요지: 주제·대상·길이·강조점을 선택지로 받고 →
`scripts/compose_lecture.py` 로 조각을 찾고 → 도입·단원(10~15분)·마무리로 묶어 → 미리보기를 보여 드린 뒤 승인받아 초안 노트 1장을 쓴다.
조각은 **링크로만** 걸고 내용을 지어내지 않는다 — 조각이 없는 곳은 「빈틈」으로 남긴다.
강의 조각이 아직 없으면(설정의 `lectures.fragment_folder` 가 비었거나 조각 0개) 먼저 B로 강의안 몇 편을 정리하자고 안내한다.

## 제공 스크립트

- `scripts/paths.py` — 설정·작업파일 경로 · `scripts/config_loader.py` — 설정 로드·검증
- `scripts/find_sources.py --lectures` · `suggest_folders.py --mode lecture`(`lecture_folders`·`lecture_new`) · `find_word_template.py` — 볼트·강의안·폴더·분류 정본 찾기
- `scripts/parse_word_source.py` — 분류 노트 → 허용 목록 (`--lecture` → `lecture_subset` 강의용 Outcome·Route·조각 World 추천 · `d_axis` Doctrine/Discipline 판별)
- `scripts/ensure_tools.py` — 변환 도구 점검·격리 설치 (`--install pdf|ocr`) · `scripts/scan_inputs.py --mode lecture`
- `scripts/extract_text.py` — 강의안 → 글자 (`--brief` 앞부분만 · `--outline` 장 목록 · `--part N` 한 장). 키노트·Pages = `iwork_reader.py`,
  한글 = 스킬에 포함된 syhwp, 워드·파워포인트·엑셀 등 = `doc_readers.py`, PDF = pypdfium2, 사진·스캔 = `ocr_engine.py`. 품질 검사·캐시
- `scripts/guess_naming.py --mode lecture` — 강의 노트 이름 예시 세 가지(문서 제목 · 파일 이름 · 날짜_제목)를 내 강의안으로
- `scripts/extract_meta.py` · `extract_bible_refs.py` — 제목(파일 이름 또는 첫 슬라이드·첫 줄)·날짜·성경구절(켜진 설정에서만)
- `scripts/list_fragments.py --mode lecture` — 기존 강의 조각 제목 대조 · `scripts/build_notes.py --mode lecture` — 미리보기·견본·검토·쓰기
- `scripts/review_plan.py` — 쓰기 전 자동 검토 · `scripts/verify_output.py` — 결과 검증
- `scripts/compose_lecture.py` — 새 강의안 짜기(`search` 조각 찾기 · `preview` 계획 검사·미리보기 · `write --write --approve WRITE` 쓰기와 링크 검증)
- `scripts/vendor/` — 스킬 안에 함께 넣은 순수 파이썬 라이브러리(syhwp·olefile·striprtf, 라이선스 포함)
