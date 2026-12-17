# pastor-skills

목회자를 위한 Claude Code 스킬입니다. 설교와 외부 자료를 Obsidian에 정리하고, 설교 준비를 돕고,
설교 영상으로 유튜브 쇼츠를 만들고, 심방 노트를 심방 관리 플러그인에 연결합니다.
목회자가 아닌 수강생도 자기 WORD 분류표로 자료 정리를 쓰실 수 있습니다.

## 설치하기

Claude Code를 열고 **이 주소를 붙여넣고 "이거 설치해 줘"** 라고 하시면 됩니다.

```text
https://github.com/ai4pastor/pastor-skills-dist
```

Claude가 알아서 설치해 드립니다. 명령어를 외우실 필요 없습니다.

<details>
<summary>직접 명령을 입력하고 싶으신 경우</summary>

```text
/plugin marketplace add https://github.com/ai4pastor/pastor-skills-dist
```

```text
/plugin install pastor-skills@ai4pastor
```

주소는 https 로 시작하는 전체 주소를 그대로 쓰세요. 짧은 주소(`ai4pastor/pastor-skills-dist`)는
SSH 키가 없는 컴퓨터에서 오래 멈출 수 있습니다.

</details>

설치가 끝나면 `/` 를 입력했을 때 목록에 `pastor-skills:pastor-sermon-basic` 이 보입니다.

## 무엇이 설치되나요

| 스킬 | 하는 일 |
|---|---|
| `pastor-sermon-basic` | **여기서 시작하세요.** 폴더 위치 몇 개만 답하면 설교를 Obsidian 노트로 정리합니다. 파일명 규칙은 목사님 파일을 읽어 알아서 맞춥니다. 한글·워드·애플 Pages·PDF 원고를 읽습니다. |
| `a4p-material-import` | 설교가 아닌 **외부 자료**(받은 강의 자료·책·논문·PDF·한글·워드·파워포인트·엑셀 등)를 원문 노트 + 조각 노트로 정리합니다. 목회자 분류표(D = Doctrine)와 일반 수강생 분류표(D = Discipline)를 스스로 알아보고, 조각마다 분류와 태그를 붙입니다. |
| `a4p-lecture-import` | 내가 한 **강의안**(키노트·파워포인트·한글·워드·PDF·녹취록)을 원문 강의 노트 + **한 생각짜리 강의 조각**으로 쌓습니다. 발표자 노트까지 읽고, 시연·실습 순서는 🛠️ 조각으로 남깁니다. 쌓인 조각으로 주제·대상·길이에 맞춘 **새 강의안 초안**도 짭니다(조각 링크 · 단원별 시간 · 「빈틈」 표시). |
| `pastor-sermon-lab` | 본문 연구 노트, 설교 초안 진단, 완성 설교 보강 자료를 만듭니다. |
| `pastor-devotion` | 설교 한 편을 성도들이 월~금 매일 붙드는 **5일 묵상 HTML 한 장**으로 만듭니다. 넘기는 슬라이드 7종과 **손으로 만지는 묵상 6종**(말씀 읽기·암송 카드·거룩한 읽기·복습 퀴즈·묵상 노트·여정 지도 — 색 3가지씩, 목사님 설교로 미리 비교)이 있고, 매일 설교 원문 발췌("주일 말씀 중에서")가 들어갑니다. 카톡에 파일만 올리면 폰·PC 어디서든 열립니다. |
| `pastor-shorts` | 설교 영상(유튜브 주소나 영상 파일)에서 쇼츠로 쓸 만한 1분과 한 흐름의 5~10분을 골라 **세로 쇼츠**와 **가로 하이라이트 영상**으로 만듭니다. 대본은 컴퓨터 안에서 만들고(외부 유료 서비스 없음), 군더더기 말·긴 쉼을 정리하고, 말하는 낱말을 따라 차오르는 교정 자막과 시작·끝 화면을 입힙니다. 디자인은 쇼츠 5형식(액자·말씀카드·큰글자·질문·한문장)과 하이라이트 2형식(방송·노트) × 색 3가지 가운데 고릅니다. 업로드는 목사님이 직접 하십니다. |
| `pastor-visit-import` | 이미 쓰고 계신 **심방 노트·성도 노트를 지우거나 다시 쓰지 않고** 심방 관리 플러그인(a4p-pastoral-visit)이 읽는 모양으로 다듬습니다. 헤딩 이름을 맞추고(`### 대화내용` → `## 📝 대화내용`), 빠진 프론트매터(`type`·`성도`·`날짜`)를 더하고, 성도 노트에 심방 기록과 임베드를 붙입니다. 바꾸기 전 diff 를 보여 드리고 승인 뒤에만 쓰며, 원본은 백업됩니다. |

설교 한 편에서 만들어지는 것 — 원본이 그대로 보존된 메인 노트 1개,
논지·해석·예화·적용 단위로 나뉜 설교 조각 노트 여러 개(예화는 `💡` 표시),
조각마다 분류(WORD)와 태그, 그리고 설교에 나온 모든 성경구절 링크(`[[요3_16]]`).
여러 편을 정리할 때는 **견본 한 편**을 먼저 보여 드리고, 그 틀로 나머지를 만든 뒤
**자동 검토**에서 걸린 조각은 다시 여쭤보고 고칩니다.

이렇게 말씀하시면 됩니다.

- 설교 정리 — "설교 정리해줘"
- 외부 자료 정리 — "자료 정리해줘" (받은 강의 자료·책·PDF·한글·워드·파워포인트·엑셀)
- 강의 정리 — "강의 정리해줘" · 새 강의안 — "교사 대상으로 40분 강의안 짜줘"
- 5일 묵상 — "이 설교로 5일 묵상 만들어줘"
- 쇼츠 — "이 설교 영상으로 쇼츠 만들어줘"
- 심방 노트 연결 — "심방 노트 플러그인 형식으로 바꿔줘"

한글·워드·애플 Pages·파워포인트·엑셀 파일은 추가 설치 없이 읽습니다. PDF는 처음 한 번 작은 도구(약 8MB)를,
사진·스캔 문서는 글자 인식 도구를 Claude가 여쭤보고 설치합니다(스킬 전용 폴더 — 시스템은 건드리지 않음).
쇼츠는 처음 한 번 영상 도구를 설치합니다(약 1GB + 음성 인식 모델 약 1.5GB).

## 쓰는 법

설치 후 Claude Code에 이렇게 말씀하시면 됩니다.

```text
설교 정리해줘
```

처음 한 번은 일곱 가지를 하나씩 여쭤봅니다 — 볼트 위치, 설교 원고 위치, 설교 구분,
정리된 노트를 넣을 폴더, 조각을 넣을 폴더, 분류(WORD)를 쓰는지, 그리고 설정 확인.
찾아 놓은 후보 중에 고르시면 됩니다. **파일명 규칙은 여쭤보지 않습니다.** 목사님 설교 파일을 먼저 읽어 보고
"이렇게 읽었습니다, 맞습니까?" 하고 확인만 받습니다.

외부 자료는 `자료 정리해줘` — 설교 정리 설정이 있으면 자료 위치와 넣을 폴더만 여쭤봅니다.

## 안심하셔도 되는 것

- 원본 파일을 수정·이동·삭제하지 않습니다.
- 이미 있는 노트를 덮어쓰지 않습니다. 같은 이름이 있으면 멈추고 물어봅니다.
- 노트를 만들기 전에 항상 미리보기를 보여주고 승인을 받습니다. 견본 한 편으로 모양부터 확인하십니다.
- 쓰기 전 자동 검토에서 부족한 조각(분류 누락·예화 표시 등)이 나오면 다시 여쭤봅니다.
- 대량 정리가 중간에 끊겨도 처음부터 다시 하지 않습니다 — 이어서 정리합니다.

## 나만의 스킬처럼 쓰기

조각 노트의 문체나 구성이 취향과 다르면 Claude에게 이렇게 말씀해 보세요.

```text
설교 조각 문체를 바꾸고 싶어. 글머리를 더 길게 풀어 쓰고, 조각마다 요약 한 줄을 맨 위에 넣어줘.
```

Claude가 **나만의 규칙 파일**(`~/.pastor-sermon-import/custom_rules.md`)을 만들어 드립니다.
묵상자료도 마찬가지입니다 — "묵상은 항상 장년 대상, poster 시안으로 해줘"라고 하시면
묵상 전용 규칙 파일(`devotion_rules.md`)을, 쇼츠도 "항상 1번 시안, 윗줄은 우리 교회 이름으로"라고 하시면
쇼츠 규칙 파일(`shorts_rules.md`)을 만들어 드립니다.
이후 모든 정리에 그 규칙이 우선 적용되고, **플러그인을 업데이트해도 그대로 유지됩니다.**
스킬 파일을 직접 고치실 필요가 없습니다 (직접 고치면 업데이트 때 사라집니다).

**구조까지 바꾼 완전한 내 스킬**을 갖고 싶으시면 이렇게 말씀해 보세요.

```text
묵상 스킬을 내 것으로 복사해서 kim-devotion 이라는 이름으로 만들어줘. 표지에 우리 교회 이름을 넣고 Day 6(토요일)도 추가해줘.
```

Claude가 스킬을 `~/.claude/skills/kim-devotion/` 으로 복제해 드리고, 이후 `/kim-devotion` 으로
부를 수 있습니다. 단, 복제본은 이후 업데이트(버그 수정·새 시안)를 받지 못합니다 —
취향 조정이 목적이면 나만의 규칙 파일을 먼저 권해 드립니다.

자세한 사용법은 각 스킬 폴더의 `INSTALL.md` 를 보세요.

## 업데이트

Claude에게 "pastor-skills 업데이트해 줘" 라고 하시거나, 직접 입력하셔도 됩니다.

```text
/plugin marketplace update ai4pastor
/plugin update pastor-skills@ai4pastor
```

매번 입력하기 번거로우시면 한 번만 켜 두세요 — 이후 새 버전이 자동으로 반영됩니다:
`/plugin` 입력 → Marketplaces 탭 → `ai4pastor` 선택 → **Enable auto-update**.

설정 파일(`~/.pastor-sermon-import/config.json`)은 업데이트해도 그대로 유지됩니다.
1.8.7부터 설교 정리는 `pastor-sermon-basic` 하나입니다 — 예전 세밀 설정판(`pastor-sermon-import`)으로 만든 설정과 노트도
그대로 이어서 씁니다.

## 라이선스

MIT — 목사님 환경에 맞게 고쳐 쓰셔도 됩니다.

---

<!-- 아래는 이 리포를 읽는 Claude 를 위한 설치 절차입니다. -->

## 🤖 Claude 에게 — 설치를 요청받았을 때

사용자가 이 리포 주소와 함께 "설치해 줘" 라고 했다면 아래 순서로 진행하세요.
사용자는 목회자이고 터미널에 익숙하지 않을 수 있습니다. 한국어로 안내하세요.
첫 명령을 실행하기 전에 한 번 알려 주세요: "제가 명령을 실행할 때마다 영어로 허락을 묻는 창
(Do you want to proceed?)이 뜹니다. `Yes` 가 골라진 그대로 Enter를 눌러 주세요."

**1단계 — 플러그인 설치 (권장 경로)**

아래 명령은 Claude 가 직접 실행하세요 — `claude plugin` 명령은 Claude Code 세션 안의 셸에서도 됩니다.
주소는 https 전체 주소를 쓰세요. 짧은 주소(`ai4pastor/pastor-skills-dist`)는 SSH 부터 시도해서
SSH 키가 없는 컴퓨터에서 멈출 수 있습니다.

```bash
claude plugin marketplace add https://github.com/ai4pastor/pastor-skills-dist
claude plugin install pastor-skills@ai4pastor
claude plugin list
```

- `claude plugin list` 에 `pastor-skills@ai4pastor` 가 enabled 로 보이면 설치된 것입니다.
  이미 추가·설치돼 있다는 글(`already`)이 나와도 괜찮습니다.
- `Failed to clone marketplace repository: Command 'git' not found` 가 나오면 Git 이 없는 것입니다.
  맥은 `xcode-select --install`(설치 창에서 사용자가 「설치」), 윈도우는
  `winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements`
  (관리자 창이 뜨면 사용자가 「예」)를 안내하세요. 윈도우는 설치 뒤 PowerShell 창을 모두 닫고
  Claude Code 를 다시 켜야 Git 이 보입니다 — 같은 대화에서 다시 시도하지 마세요.
- 설치가 끝나면 Claude Code 를 다시 시작해야 스킬이 보입니다. 사용자에게 `/exit` → `claude` 를 안내하세요.

사용자가 직접 입력하고 싶어 하면 슬래시 명령도 됩니다 —
`/plugin marketplace add https://github.com/ai4pastor/pastor-skills-dist` → `/plugin install pastor-skills@ai4pastor`.

**2단계 — 위 방법이 안 될 때만 직접 설치한다**

사용자가 명령 입력을 어려워하거나, 회사·학교 네트워크로 플러그인 설치가
실패하면 아래를 실행하세요. 실행 전 무엇을 하는지 한 줄로 설명하고 승인을 받으세요.

```bash
TMP=$(mktemp -d)
git clone --depth 1 https://github.com/ai4pastor/pastor-skills-dist "$TMP/pastor-skills"
mkdir -p ~/.claude/skills
cp -R "$TMP/pastor-skills/skills/." ~/.claude/skills/
ls ~/.claude/skills/ | grep -E 'pastor-|a4p-'
```

이 폴더들(`pastor-sermon-basic`, `a4p-material-import`, `a4p-lecture-import`, `pastor-sermon-lab`, `pastor-devotion`, `pastor-shorts`, `pastor-visit-import`)이 보이면 설치된 것입니다. Claude Code를 다시 시작하면 스킬 목록에 나타납니다.

**주의: 1단계와 2단계를 모두 하지 마세요.** 같은 스킬이 두 개로 보입니다.
2단계로 설치했다가 나중에 플러그인으로 바꾸시려면 `~/.claude/skills/pastor-*` · `a4p-material-import` · `a4p-lecture-import`
폴더를 먼저 정리해야 합니다. 설정 파일(`~/.pastor-sermon-import/`)은 지우지 마세요.

**3단계 — 설치 후**

`pastor-sermon-basic` 으로 시작하도록 안내하세요. 사용자가 "설교 정리해줘" 라고
말하면 그 스킬이 폴더 위치를 물어보며 설정을 시작합니다.

설교 정리·묵상·심방 스킬은 파이썬 3 를 씁니다. 맥은 명령줄 도구에 들어 있고, **새 윈도우에는 없습니다.**
윈도우에서 `py -3 --version` 이 안 되면
`winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements`
를 안내하세요(내 계정에만 설치해 관리자 창이 뜨지 않습니다). 설치 뒤에는 창을 새로 열어야 보입니다.

한글(.hwp/.hwpx)·워드(.docx)·파워포인트·엑셀 파일은 추가 설치 없이 읽습니다(pandoc 이 있으면 워드에 먼저 씁니다).
PDF와 사진·스캔 문서는 처음 만날 때 스킬이 여쭤보고 스킬 전용 폴더에만 도구를 설치합니다.
