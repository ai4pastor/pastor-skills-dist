# 새 강의안 짜기 — 쌓인 조각으로 초안 한 장

> 「이 주제로 N분 강의안 짜줘」처럼 **새 강의안을 짤 때만** 읽는다. 보이는 글은 첫 줄부터 모두 한국어로 쓴다.

**호칭**: 분류표의 D축이 Doctrine(목회자·크리스천)이면 「목사님」, Discipline(일반·학생·연구자)이면 이름 없이 높임말.

- **스크립트는 실행만 하고 소스는 열지 않는다.** `scripts/*.py` 를 `cat`·`sed`·`grep`·Read 로 읽어 검사 기준·시간 계산 같은 규칙을 미리 맞추려 하지 않는다 — 규칙은 이 문서에 있고, 걸리는 것은 `preview` 출력의 `message`·`fix` 가 알려 준다(소스를 읽으면 시간과 토큰이 크게 늘어난다).
- 조각은 **링크로만** 건다(내용을 베끼지 않는다). 조각이 없는 곳은 **지어내지 않고 빈틈**으로 남긴다.
- 원본·기존 노트는 고치지 않는다. 미리보기를 보여 드리고 승인받은 뒤에만 쓴다.

경로: `python3 scripts/paths.py` 출력의 `config`·`work` 를 `{config}`·`{work}` 로 쓴다. 계획 파일은 `{work}/compose-plan.json`.

## 1. 브리프

주제·대상·길이·강조점 가운데 **말씀에 없는 것만** 한 번에 선택지로 여쭙는다(주제·대상·길이가 다 있으면 묻지 않고 2로).
- 대상: 「교회 교사 / 청년 / 성도 / 목회자」(Discipline 이면 「학생 / 동료 / 일반 청중」) · 길이: 「30분 / 40분 / 60분 / 90분」 · 강조점: 「없음 / 직접 말하기」
- 주제는 말씀 그대로 쓴다.

## 2. 조각 찾기 — search 2~3번

```bash
python3 scripts/compose_lecture.py search --config "{config}" --query "낱말 낱말 낱말"
```

- 낱말은 주제를 쪼갠 명사 3~6개. 두 번째·세 번째는 **다른 낱말**로(비슷한 말 · 하위 주제 · 대상이 겪는 고민).
- 첫 결과에 `other_scopes` 가 있으면 선택지로 여쭙는다 — 「강의 조각만(추천) / 설교·자료 조각도」. 고르시면 `--scope all` 로 다시 찾는다.
- 결과(`title`·`tags`·`doctrine`·`score`)로 고른다. 제목이 명제형이라 대개 제목으로 충분하다 — 조각 본문은 꼭 필요한 몇 장만 Read 로 연다.

## 3. 흐름 — 시간을 먼저 나눈다

- 도입(2~5분) · 단원 여럿(**한 단원 10~15분**) · 마무리(2~5분). 예: 40분 = 도입 2 + 단원 36(12·12·12) + 마무리 2.
- 단원마다 목표 시간을 **먼저** 정하고 조각을 채운다. 조각 글머리는 줄여 쓴 글이라 **글자 수로 말하는 시간을 재지 않는다**(`bullets_chars` 는 조각 크기 참고용).
- 단원 제목은 그 단원이 말하려는 것 한 줄, 대상의 눈높이로. 강조점이 있으면 그 단원을 앞이나 가운데에 둔다.

## 4. 조각 고르기

- 단원마다 1~4장. **한 조각은 한 번만** 쓴다(같은 생각의 조각이 둘이면 하나만).
- 제목은 search 결과의 `title` **글자 그대로**. 없는 조각을 지어내지 않는다.
- 모자란 곳(대상에 맞는 사례 · 실습 · 이어 주는 설명)은 `gaps` 에 「무엇을 — 왜」 한 줄로.
- `note`(선택)는 조각을 거기 두는 까닭이나 이어 말할 거리 한 줄.

## 5. 계획 저장 — `{work}/compose-plan.json`

```json
{"topic": "주제", "audience": "대상", "minutes": 40, "emphasis": "(선택)", "intro_minutes": 2, "outro_minutes": 2,
 "units": [{"heading": "단원 제목", "minutes": 12, "fragments": [{"title": "조각 제목 그대로", "note": "(선택) 한 줄"}]}],
 "gaps": ["새로 준비할 곳 — 까닭"],
 "word": {"world": ["1~2개"], "doctrine": ["0~6개"], "tags": ["3~8개"]}}
```

- 도입 + 단원 + 마무리 = `minutes`.
- 분류를 쓰는 설정이면 `python3 scripts/config_loader.py "{config}" --word-list` 를 세션에 한 번만 보고 그 글자 그대로 고른다 —
  World 강의 주제 1~2개 · D 신학 내용이면 3~6개(아니면 빈 배열) · tags 띄어쓰기 없는 한 단어 3~8개.
  Outcome(「강의」)·Route(「작업」)는 스크립트가 붙인다. preview 가 「강의」 값이 없다고 알리면 `word.outcome` 에 가장 가까운 값 1개.

## 6. 미리보기 → 승인

```bash
python3 scripts/compose_lecture.py preview --config "{config}" --plan "{work}/compose-plan.json"
```

- `status: blocked` — `issues[]` 의 `message`·`fix` 대로 계획을 고쳐 다시 preview(없는 제목은 `suggest` 에서 · 두 번 쓴 조각은 한 곳에서 빼기 · 분 합계 맞추기). 여쭐 필요 없는 것은 바로 고친다.
- `status: conflict` — 같은 이름의 초안이 이미 있다(덮어쓰지 않는다). 알려 드리고 주제·대상 글자를 바꿀지 여쭙는다.
- `status: preview` — **답변 글에** 보여 드린다: 첫 줄 「미리보기 — 단원 {summary.units}개 · 조각 {summary.fragments}개 · 빈틈 {summary.gaps}곳 · 저장할 곳: {folder}」, 이어서 `note` 를 본문 그대로. `warnings` 가 있으면 함께.
  그다음 선택지: 「이대로 저장(추천) / 단원 순서 바꾸기 / 조각 빼기·더하기」. 고치면 계획을 고쳐 다시 6.

## 7. 쓰기 · 검증 · 보고

```bash
python3 scripts/compose_lecture.py write --config "{config}" --plan "{work}/compose-plan.json" --write --approve WRITE
```

`verify.status` 가 `ok` 가 아니면 보고 전에 고친다(`verify.broken` 의 링크 · `verify.issues`). 보고:

```text
새 강의안 초안: {path}
단원 {summary.units}개 · 조각 {summary.fragments}개 · 빈틈 {summary.gaps}곳
시간: 도입 {minutes.intro} + 단원 {minutes.body} + 마무리 {minutes.outro} = {minutes.total}분
링크 검증: {verify.links}개 모두 이어짐
분류: World {word.world} · Outcome {word.outcome} · Route {word.route} · D {word.doctrine} · tags {word.tags}
빈틈: {gaps 한 줄씩}
```

초안은 Route 「작업」이다 — 다듬어 강의를 마치면 「완료」로 바꾸시면 된다.
