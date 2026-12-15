---
name: pastor-sermon-basic
description: 설교 파일(한글 .hwp/.hwpx · 워드 .docx · 애플 Pages .pages · PDF · .md/.txt 등)을 Obsidian에 정리하는 가장 간단한 방법. 원고가 구글 드라이브·원드라이브·iCloud(Pages 폴더 포함)에 있어도 찾아서 가져오고, 설교 구분(대예배·수요·새벽)을 물어 나눠 준다. 원고 파일 이름이 제각각이어도 노트 이름은 한 틀(날짜_구분_제목_본문)로 맞춰 내 파일 예시로 먼저 보여 준다. 견본 한 편을 먼저 보여 드리고, 조각마다 분류·태그를 빠짐없이 붙인 뒤 자동 검토까지 거쳐 저장한다. 트리거 — "/pastor-sermon-basic", "설교 정리해줘", "설교 옵시디언에 넣어줘", "설교 임포트 쉽게".
---

# pastor-sermon-basic

> **목사님께 보이는 글은 첫 줄부터 모두 한국어로 쓴다.** 도구를 부르기 전후의 짧은 진행 설명까지 한국어다 —
> 예) 「설정 파일이 아직 없어 첫 설정을 시작하겠습니다.」(✗ "Config doesn't exist → first setup.")
> 파일 경로 · 명령 · 설정 이름만 원문 그대로 둔다.

설교를 Obsidian에 정리하는 **가장 간단한 경로**다. 목사님은 **내 설교가 있는 폴더**부터 고르시고, 스킬이 원고를 읽어 정리된 모양을
보여 드리면 확인하신다. 파일명 규칙·분류 방식·저장 형식은 스킬이 컴퓨터와 볼트를 읽어 추론하고 **확인만 받는다** —
단, **노트 이름 규칙은 내 파일 예시로 보여 드리고 고르게 한다**(원고 이름이 제각각이어도 노트 이름은 한 틀로).

만들어지는 것:

- 메인 설교 노트 1개 — 원본 설교문 전체 보존 + 조각별 요약 링크
- 설교 조각 노트 N개 — 논지·해석·예화·적용 단위, 예화는 `💡`. **메인 노트와 같은 틀(W·O·R·D·태그)**
- 성경구절 전부 `[[요3_16]]` 형태로 링크 (성경구절 플러그인의 구절 노트 이름과 같다)

## 핵심 원칙 (절대 위반 금지)

1. 원본 설교 파일은 절대 수정·이동·삭제하지 않는다. 기존 Obsidian 노트는 절대 덮어쓰지 않는다.
2. 실제 쓰기 전 항상 미리보기를 먼저 보여주고, 목사님이 명시적으로 승인하기 전에는 vault에 파일을 만들지 않는다.
3. 분류값은 config 허용 목록(= 목사님 WORD 대시보드의 값 전체) 안에서만, **표지(📩·🏷️·🔖·📝)까지 글자 그대로** 고른다.
   목록에 없는 값은 비슷해 보여도 만들지 않는다. 글자가 다르면 대시보드·값 노트와 이어지지 않는다.
4. tags는 한 단어 한국어, 띄어쓰기 금지. frontmatter는 YAML 표준 파서로 다루지 않는다(`"[[...]]"` 파괴).
5. 저장 경로는 산문에서 추측하지 말고 `scripts/paths.py` 출력을 쓴다.
6. **견본 한 편 → 틀 승인 → 나머지.** 자동 검토에서 「고칠 것」이 나오면 목록을 보여 드리고 다시 승인받는다.
7. **목사님께 보이는 글은 모두 한국어로, 보여 드릴 것은 화면에 보이게.** 도구 사이의 짧은 진행 설명까지 한국어로 쓴다.
   설정·견본·검토 미리보기는 답변 글이나 선택 창의 미리보기 칸에 넣는다 — 스크립트 출력은 화면에서 접혀 보이지 않으므로
   그것만으로 「보여 드렸다」고 치지 않는다. 파일 이름·성경 약어·숫자는 스크립트 출력에서 글자 그대로 옮긴다.
8. **분류표·템플릿 노트는 스크립트로만 읽는다.** `cat`·`head`·Read 로 열거나 출력하지 않는다 — WORD 생성기 템플릿에는
   OpenAI 키가 들어 있다(`find_word_template.py` 의 `do_not_open`). 스크립트가 값을 못 읽으면 목사님께 여쭙는다.
9. **스크립트는 실행만 하고 소스는 열지 않는다.** `scripts/*.py` 를 `cat`·`sed`·`grep`·Read 로 읽어 검토 기준·제목 길이 같은 규칙을 미리 맞추려 하지 않는다 — 규칙은 `prompts/` 문서에 있고, 걸리는 것은 `review` 출력의 `message`·`fix` 가 알려 준다(소스를 읽으면 시간과 토큰이 크게 늘어난다).
10. **원고 파일은 Read 로 열지 않는다.** PDF·사진·한글·워드 원고의 글자는 `scripts/extract_text.py` 가 뽑는다 —
    PDF를 Read 로 열면 쪽마다 그림으로 들어가 토큰이 크게 늘고, 그 그림은 대화에 남아 도구를 부를 때마다 다시 읽힌다.
    글자를 못 뽑은 파일(스캔본 · 깨진 파일)은 직접 열어 읽으려 하지 말고 건너뛰어, 보고에 이유와 함께 남긴다.

## 명령: `/pastor-sermon-basic [설교 파일 또는 폴더]`

```bash
python3 scripts/paths.py --ensure
```

출력의 `config`·`fragments_dir`·`word_dir`를 이후 `{config}`·`{fragments_dir}`·`{word_dir}`로 쓴다.
`config_exists`가 `false`면 **A. 첫 설정**, `true`면 **B. 정리**부터 진행한다. 설정이 있어도 목사님이
「설정 다시」를 말씀하시면 A 를 처음부터 진행한다(저장 전 미리보기에서 지금 설정과 달라지는 값을 함께 보여 드린다).
`{fragments_dir}`·`{word_dir}`에 이전 실행의 청크 파일이 남아 있으면 새 정리를 시작하기 전에 비운다
(끊긴 정리를 이어서 하는 경우면 그대로 둔다).

---

## A. 첫 설정 (한 번만)

`prompts/onboarding.md`를 읽고 **그대로** 진행한다 — 한 번에 한 단계, 후보를 번호로 제시한다(빈칸을 타이핑하게 두지 않는다).
순서: **STEP 1** 설교 폴더(클라우드 포함) → **2** 분석 결과 확인(형식 · 이름 꼴 묶음 · 날짜 없는 원고) → **3** 어떤 설교인가
(구분 · 설교 아닌 파일) → **4 노트 이름 규칙 ⭐**(한 글자 추천 · 내 파일 예시) → **5** 볼트 → **6 노트 형식 ⭐**(구분마다 폴더 추천 ·
설교구분 속성 · 조각 폴더) → **7** 분류(WORD — D축 Doctrine/Discipline 확인 포함) → **8** 설정 미리보기(이름 예시 포함) 「OK 저장」 →
**9** 견본. 저장 뒤 `python3 scripts/config_loader.py "{config}" --brief`로 확인하고, 설교 한 편으로 B-3(견본)까지 보여 드린다.

---

## B. 설교 정리

### B-1. 준비 확인

```bash
python3 scripts/config_loader.py "{config}" --brief      # 허용 목록은 개수만 — 목록은 B-4 에서 --word-list
python3 scripts/scan_inputs.py "{입력 경로}" --config "{config}"
```

한글·워드·애플 Pages는 설치 없이 읽는다(Pages는 폴더로 저장된 꾸러미도 문서 하나로 본다). PDF는 처음 한 번 도구(약 8MB)가 필요하다 — `ask_install` 이 있으면 그 문구로
여쭙고 승인 뒤 `python3 scripts/ensure_tools.py --install pdf`. 건너뛴 파일(`skipped`·`manual_only`)은 이유와 함께 보고에 남긴다.
**스캔 PDF**(글자가 그림으로만 든 PDF)는 `scan_inputs` 가 미리 센다(`scanned_pdfs` · 그 파일에 `scanned: true`).
`ask_ocr` 이 있으면 그 문구로 **한 번만** 여쭙는다 — 「글자 인식 설치(추천)」 → 승인 뒤 `python3 scripts/ensure_tools.py --install ocr` /
「스캔본은 건너뛰기」 → `scanned: true` 파일을 이번 정리에서 빼고 보고의 「읽지 못한 파일」에 이유와 함께 남긴다.
`note_scanned` 는 그대로 전한다. `scanned_check: pdf_tool_missing` 이면 PDF 도구를 설치한 뒤 위 `scan_inputs` 명령을 한 번 더 돌린다.
`ask_undeclared` 가 있으면(설정의 형식 목록에 없는 형식이 폴더에 있다 — 예: 형식 목록을 직접 고친 설정에 Pages 원고)
그 문구로 한 번 여쭙고, 승인하시면 `{config}` 의 `input.file_types` 배열에 그 형식만 더한 뒤
`python3 scripts/config_loader.py "{config}" --brief` 로 확인한다(다른 값은 건드리지 않는다).

분류를 쓰는 설정(`classification.use_word`)이면 분류표와 맞는지 한 번 본다 — 1.8.1 까지의 설정은 목록이 설교용으로 좁거나
표지가 빠져 있어(`203 대예배 설교`) 대시보드·값 노트와 이어지지 않는다:

```bash
python3 scripts/parse_word_source.py "{볼트}/{classification.source_note}" --fill-config "{config}"
```

`source_note` 가 비었으면 `python3 scripts/find_word_template.py "{볼트}"` 의 `recommended` 를 쓴다. 출력 `status` 가 `preview` 면
`summary` 를 보여 드리고 「분류표 전체로 맞출까요?」 → 승인 뒤 같은 명령에 `--approve WRITE`. `unchanged` 면 그대로 진행한다.
출력에 `double_marker` 가 있으면 그 `note` 를 그대로 전한다 — 분류표 값 앞에 이모지가 두 번 붙은 값(「🏷️ 📜 설교」)이다. 값은 바꾸지 않는다(값 노트와 이어지도록 분류표 글자 그대로). 이번 대화에서 이미 전했으면 다시 전하지 않는다.

### B-2. 추출 (스크립트)

```bash
python3 scripts/extract_text.py "{파일 경로}" --auto
```

`--auto` 는 2만 자 이하면 분석할 본문 전체(`text`)를, 넘으면 본문 대신 길이·앞부분(`head`)·장 목록(`outline`)만 준다
(`long: true` · `text_withheld: true`) — 긴 원고를 다 읽기 전에 여쭙기 위해서다. 결과는 캐시된다.
`warnings`(`scanned_pdf`·`ocr_failed`·`short_text`·`broken_chars`·`pages_tables`)는 그대로 전한다
— `pages_tables` 는 Pages 원고의 표 안 글자를 읽지 않았다는 뜻이다(표 내용이 필요하면 Pages에서 Word로 내보내 다시).
`scanned_pdf`·`ocr_failed` 원고는 분석하지 않고 건너뛴다(원칙 10) — `ocr_failed` 의 안내(윈도우 「한국어 광학 문자 인식」 기능 등)는 그대로 전한다.

**긴 원고**(`long: true`)는 분석 전에 선택지로 여쭙는다:
「원문만 넣기 — 조각 없이 원문과 분류만(토큰 아주 적음)」 / 「골라서 분석 — 장 목록에서 고른 장만 조각으로」 / 「전체 분석 — 장마다 차례로(오래 걸림)」.
한 장의 본문은 `python3 scripts/extract_text.py "{파일}" --part N`. 「원문만 넣기」면 그 원고의 `fragments` 를 빈 배열(`[]`)로
저장하고 분류는 `head` 와 제목으로 정한다 — 본문을 대화에 넣지 않아도 메인 노트에는 원문 전체가 들어간다.

### B-3. 견본 한 편 — 「이 틀로 할까요?」

여러 편이면 **첫 편만** 끝까지 분석해 모양을 먼저 보여 드린다(한 편이면 이것이 곧 마지막 승인이다).

1. 첫 편을 B-4 ②대로 분석해 `{fragments_dir}/chunk-01.json` **파일 하나**에 저장한다(조각과 분류를 함께 — B-4 ③ 형식).
2. ```bash
   python3 scripts/build_notes.py "{첫 편 경로}" --config "{config}" --chunks "{fragments_dir}" --show-form --review
   ```
3. `form_preview`(메인 노트 + 조각 2개의 실제 모양)와 `review` 결과를 보여 드리고 선택지로 여쭙는다:
   「이 틀로 나머지 진행」 / 「조각을 고치고 싶다」 / 「분류·태그를 고치고 싶다」.
   고칠 점은 **나만의 규칙**(`paths.py` 출력의 `custom_rules`)에 목사님 말씀대로 적고 견본을 다시 만든다.

### 원고가 많을 때 — 묶음마다 보조 에이전트에게

남은 원고가 **10편을 넘으면** B-4 의 묶음 하나(①~④)를 보조 에이전트(Agent 도구) 하나에 맡긴다 — 본문·청크·검토 결과가
이 대화에 쌓이지 않아, 대화 창이 차서 앞에서 정한 틀을 잊는 일을 막는다. **한 번에 하나씩 차례로** 맡긴다(동시에 여러 개를
띄우지 않는다 — 사용량이 한꺼번에 몰리고 승인 창이 겹친다). 이 대화는 견본(B-3) · B-5 미리보기와 검토 승인 · B-6 쓰기 ·
B-7 검증 · B-8 보고만 한다. 10편 이하면 맡기지 않고 B-4 를 직접 한다(보조 에이전트는 띄울 때마다 규칙을 새로 읽어
적은 양에는 오히려 토큰이 더 든다). 긴 원고를 「전체 분석」할 때 장이 10개를 넘어도 장 5개씩 같은 방식으로 맡긴다
(원고 칸에 「{파일} 의 장 N~M — `--part N` 으로 읽기」).

맡길 때 아래 지시문의 `{ }` 를 채워 넘긴다(스킬 폴더 = 이 SKILL.md 가 있는 폴더):

```text
설교 정리 스킬(pastor-sermon-basic)의 묶음 분석을 맡깁니다. 명령은 스킬 폴더 {스킬 폴더} 에서 실행하세요.
설정 {config} · 조각 폴더 {fragments_dir} · 입력 경로 {입력 경로} · 이번 묶음 chunk-{NN} · 원고: {원고 경로 목록}
1) 규칙을 한 명령으로 읽는다:
   sed -n '/^### B-4\./,/^### B-5\./p' SKILL.md && cat prompts/split_fragments.md prompts/word_classify.md && python3 scripts/config_loader.py "{config}" --word-list
   (나만의 규칙 {custom_rules} 가 있으면 같은 명령 끝에 && cat "{custom_rules}")
2) 읽은 「B-4」 ①~④ 그대로 한다 — 추출은 --auto, 저장은 {fragments_dir}/chunk-{NN}.json 파일 하나, 제목 대조와 검토까지.
   검토에서 이 묶음의 조각이 걸리면 걸린 조각만 고쳐 다시 검토한다(두 번까지).
3) 지킬 것: 스크립트 소스와 원고 파일을 열지 않는다 · 목사님께 묻지 않는다 ·
   long: true 원고와 스캔본(scanned_pdf · ocr_failed)은 분석하지 말고 이름만 돌려준다.
4) 돌려줄 것(몇 줄): 저장한 파일 경로 · 편수 · 조각 수 · 남은 「고칠 것」(조각 제목과 이유 한 줄씩) · 건너뛴 원고와 이유.
   본문과 JSON 은 돌려주지 않는다.
```

돌아온 요약만 보고 다음 묶음을 맡긴다. 진행은 `15/50편 정리 중…` 한 줄로 알린다. 보조 에이전트가 건너뛴 원고(긴 원고 ·
스캔본)는 묶음이 다 끝난 뒤 이 대화에서 B-2 대로 여쭙는다.

### B-4. 나머지 분석 (5편까지 한 묶음)

**도구는 적게 부른다** — 도구를 부를 때마다 앞 대화 전체를 다시 읽어 토큰이 는다. 묶음마다 추출은 한 명령,
저장은 파일 하나, 제목 대조와 미리보기는 한 명령으로 한다. 편마다 따로 추출하거나 파일을 나눠 쓰지 않는다.

남은 원고를 5편까지 한 묶음으로(chunk-02, 03, …). 질문 없이 `10/50편 정리 중…` 한 줄만 알린다.

**① 추출** — 묶음의 원고를 한 명령으로 함께 뽑는다(B-2 캐시를 쓴다):

```bash
for f in "{원고 1}" "{원고 2}" "{원고 3}"; do python3 scripts/extract_text.py "$f" --auto; done
```

긴 원고(`long: true` — 본문 대신 앞부분만 온다)나 스캔본(`scanned_pdf`·`ocr_failed`)이 섞여 있으면 그 원고는 이 묶음에서 빼고
B-2 대로 따로 여쭙는다.

**② 분석 (한 편에 한 번)** — 본문을 **한 번만** 읽고 함께 만든다:
- `prompts/split_fragments.md` 규칙 그대로 조각 분해 — **💡 예화 판별**·「본 설교 적용:」 짝 포함
- 분류를 쓰면 `prompts/word_classify.md` 규칙 그대로 설교 전체 분류
- 분류 목록은 `python3 scripts/config_loader.py "{config}" --word-list` 로 **세션에 한 번만** 본다(대시보드 묶음째 몇 줄 — 대분류 > 소분류 · D 절). 설정 파일·분류표·JSON 을 통째로 열지 않는다(토큰 절약).
  값은 그 목록의 글자 그대로 — 앞 표지(📩·🏷️·📝·🔖)는 적지 않아도 저장할 때 대시보드 글자로 붙는다.
  규칙 문서 두 개와 분류 목록은 첫 분석 때 **한 명령으로** 함께 읽는다(`cat` 두 개 + `--word-list`).
- `custom_rules_exists: true`면 그 파일을 먼저 읽고 덧입힌다(스킬 파일은 고치지 않는다).

**③ 저장** — `{fragments_dir}/chunk-NN.json` **파일 하나**(조각과 분류를 함께):

```json
{
  "{입력 파일명}": {
    "fragments": [
      {
        "title": "명제형 조각 제목",
        "kind": "argument|exposition|illustration|application|doctrine",
        "bullets": ["본문 근거가 있는 개조식 글머리"],
        "doctrine": ["허용 목록 안의 값 0~3개"],
        "tags": ["한단어태그 3~8개"]
      }
    ],
    "word": { "world": ["1개"], "outcome": ["1개"], "route": ["1개"], "doctrine": ["3~6개"], "tags": ["3~8개"] }
  }
}
```

조각의 W·O·R 은 넣지 않는다 — 스크립트가 조각용 World·메인 노트의 O·R 로 채운다. 분류를 쓰지 않으면 `word` 는 뺀다.

**④ 제목 대조 + 미리보기 (한 명령)** — 저장한 청크의 제목을 기존 조각과 대조하고 바로 B-5 미리보기까지:

```bash
python3 scripts/list_fragments.py --config "{config}" --match-file "{fragments_dir}/chunk-NN.json" --extra "{fragments_dir}" \
  && python3 scripts/build_notes.py "{입력 경로}" --config "{config}" --chunks "{fragments_dir}" --resume --review
```

의미가 같은 기존 제목(`exact` 또는 높은 `score`)이 있으면 **그 제목을 글자 그대로** 쓰도록 그 조각만 청크에서 고친다
(한 글자만 달라도 다른 파일이 된다). 고칠 것이 없으면 그대로 B-5 로.

### B-5. 미리보기 + 자동 검토

```bash
python3 scripts/build_notes.py "{입력 경로}" --config "{config}" --chunks "{fragments_dir}" --resume --review
```

- 보여 드릴 것: 만들어질 파일 수, 구분별 편수(`by_sermon_kind`), 충돌, 건너뜀, 재개로 건너뜀,
  설교가 아니라서 뺀 파일(`excluded_sources` — 주보·광고 등, 첫 설정에서 정한 낱말), 경고.
- **`review`** — `lines`(원고별 한 줄)와 `items[].issues`(조각별 고칠 것·살펴볼 것)를 표로 보여 드리고 선택지로 여쭙는다:
  「걸린 조각만 고쳐 다시 검토(추천)」 / 「이대로 진행」 / 「직접 말하기」.
  고칠 때는 **걸린 조각만** 청크 JSON 에서 고치고 B-5를 다시 돌린다(원고 전체를 다시 분석하지 않는다).
  `status`가 `pass`가 되거나 목사님이 「이대로 진행」을 고르실 때까지.
- "허용 목록 밖 값 제외" 경고는 다시 돌릴 필요 없다 — 이미 걸러졌다.
- 충돌이 있으면 그 설교는 만들지 않는다는 사실을 알리고 **충돌만 건너뛰고 나머지를 진행할지** 여쭙는다.

### B-6. 승인 후 쓰기

```bash
python3 scripts/build_notes.py "{입력 경로}" --config "{config}" --chunks "{fragments_dir}" --resume --write --approve WRITE
```

쓰기 직전에 자동 검토가 다시 돈다. 「고칠 것」이 남아 있으면 `blocked_review`로 멈춘다 — 목사님이 그 목록을 보고
「이대로 진행」을 고르셨을 때만 `--accept-review`를 붙인다. 충돌 건너뛰기를 승인받았다면 `--skip-conflicts`.
출력의 `manifest` 경로를 기억한다. 쓰기와 B-7 검증은 한 명령으로 이어 붙여도 된다(`&&`).

### B-7. 검증 (필수)

```bash
python3 scripts/verify_output.py "{manifest 경로}" --config "{config}"
```

`status`가 `blocked`면 **보고 전에 반드시 고친다** — 깨진 링크는 실제 조각 파일명으로, 허용 목록 밖 값·빠진 분류 축은
허용 값으로 Edit 한 뒤 다시 돌려 `ok`를 확인한다. `word_links.summary`(분류 링크가 대시보드 값과 같은지 · 값 노트로
이어지는지)는 보고에 그대로 옮긴다.

### B-8. 보고

```text
정리 완료: {N}편  ({구분별 편수})
메인 노트: {경로}
설교 조각: 신규 {A}개(💡 예화 {E}개) · 건너뜀 {B}개
자동 검토: {pass / 고친 것 X건 · 그대로 둔 것 Y건}
성경구절: {M}개 링크 · 확인 필요 {K}개
분류: {요약, 분류를 쓸 때} · {word_links.summary}
뺀 파일: {설교가 아니라서 뺀 파일 수 — 주보·광고 …, 있을 때}
읽지 못한 파일 · 경고: {있으면 이유와 함께}
로그: {manifest 경로}

📚 한눈에 보기
  · 설교 데스크 플러그인 → 설정의 폴더에 「{메인 설교 폴더}」와 「{조각 폴더}」를 추가
  · 성경구절 플러그인 → 「설교 폴더」를 「{메인 설교 폴더}」로 — 구절마다 이 설교들이 「인용한 설교」로 보인다
```

빨간 링크(아직 노트가 없는 성경구절)는 정상이라는 사실을 함께 알린다.

---

## 설정을 바꾸고 싶으시면

노트 이름 규칙 · 폴더 · 분류는 「설정 다시」로 A 를 다시 하거나, 바꿀 값만 `{config}` 에서 고친다 — 바꿀 값을
미리보기로 보여 드리고 승인 뒤 고치며, `python3 scripts/config_loader.py "{config}" --brief` 로 확인한다.
같은 제목의 조각이 이미 있으면 새로 만들지 않고 그 조각에 링크만 건다(기존 노트는 덮어쓰지 않는다).

설교가 아닌 자료(강의안·책·PDF·회의록 …)는 「자료 정리」(`a4p-material-import`)를 안내한다 — 같은 설정을 함께 쓴다.

## 제공 스크립트

- `scripts/paths.py` — 설정·작업파일 경로 (모든 단계의 경로 출처)
- `scripts/find_sources.py` · `suggest_folders.py`(`--kinds` 구분별 폴더 제안) · `find_word_template.py` — 볼트·원고·폴더·분류 정본 찾기
- `scripts/guess_naming.py` — 원고 이름 꼴 묶음 · 설교 구분(표시 묶음) · 설교 아닌 파일 · 날짜 없는 원고 · **노트 이름 예시**
  (`--labels` 직접 정한 표시 글자 · `--date-fallback` · `--default-kind` 로 다시)
- `scripts/parse_word_source.py` — 분류 노트에서 허용 목록 추출 (`--sermon-only` 설교용 부분집합 · `d_axis` 판별)
- `scripts/ensure_tools.py` — 형식별 변환 도구 점검·격리 설치 (`--install pdf|ocr`)
- `scripts/scan_inputs.py`(스캔 PDF 미리 세기 · `ask_ocr`) · `extract_text.py`(`--auto` 긴 원고는 앞부분·장 목록만 · `--part N` 한 장 · 한글 = 스킬에 포함된 syhwp · 워드·파워포인트 등 = 내장 리더 · 애플 Pages = 내장 iwork_reader · PDF = pypdfium2 · 캐시) · `extract_meta.py` · `extract_bible_refs.py`
- `scripts/list_fragments.py` — 기존 조각 제목 / `--match-file`로 제목 초안별 근접 후보
- `scripts/build_notes.py` — 미리보기 · `--show-form`(견본 모양) · `--review`(자동 검토) / `--write --approve WRITE`일 때만 실제 생성
- `scripts/review_plan.py` — 쓰기 전 자동 검토 · `scripts/verify_output.py` — 결과 검증
- `scripts/config_loader.py` — 설정 로드·검증
