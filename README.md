# Project Harness

![AI 개발과 통합, 품질 검증과 독립 리뷰, CI/CD와 운영 복구의 3단 워크플로우](./docs/workflow.png)

[이미지 확대](./docs/workflow.png) · [Mermaid 원본](./docs/workflow.mmd)

[**HARNESS.md**](./HARNESS.md)를 기획서와 함께 Codex 또는 Claude Code에 첨부하면 프로젝트별 계획과 검증 기준을 만듭니다. 별도 실행기나 모드 선택은 필요 없습니다.

## 시작하기

작업할 프로젝트를 열고 기획서 또는 목표를 전달하세요.

> 첨부한 HARNESS.md와 기획서로 프로젝트를 시작해줘. 기능별 완료 조건과 검증 계획을 작성해줘.

구현까지 진행하려면 다음 요청을 덧붙이세요.

> 첫 기능을 구현하고 테스트한 뒤 검토 결과까지 정리해줘.

기획만 확정한 단계에서는 `.harness/<작업명>/`에 네 문서가 생깁니다. 같은 작업을 재개하면 기존 문서와 실제 변경을 대조하고, 빠진 문서를 보완합니다.

| 문서 | 기록하는 내용 |
| --- | --- |
| PLAN.md | 요구사항, 기능별 담당과 의존 관계, 구현 순서와 Mermaid 흐름 |
| REVIEW.md | 필수 검사와 기대 결과, 독립 리뷰, 채점 근거와 수정 이력 |
| RISK.md | 위험과 영향 범위, 중단 조건, 복구 방법과 확인 절차 |
| STATE.md | 마지막으로 끝낸 단계와 증거, 수정 횟수, 다음 행동. 작업을 재개할 때 먼저 읽는 파일 |

## 3단 워크플로우

병렬 구현이 끝나면 같은 버전에서 검사와 독립 리뷰를 진행합니다. **품질 평가를 통과해도 운영 배포는 별도로 판단합니다.** 실제 승격에는 검토된 커밋, 스테이징에서 검증한 산출물, 환경 권한과 운영 지표가 필요합니다.

| 구간 | 완료 조건 | 다음 구간에 전달할 근거 |
| --- | --- | --- |
| 1단 · AI 개발과 통합 | 기능과 회귀 테스트를 통합하고 로컬 빌드 확인 | 변경 파일, 버전, 테스트와 체크포인트 |
| 2단 · 검증과 독립 리뷰 | 필수 검사와 독립 리뷰 통과, 90점 이상. 릴리스 후보 확정 시 저장소 정책 충족 | 검사·리뷰 근거, 승인 기록, 후보 커밋 SHA |
| 3단 · CI/CD와 운영 복구 | 동일 산출물을 검증하고 단계별 관찰을 거쳐 전체 배포 확인 | 배포 ID, digest, 스모크 결과, 운영 지표, 필요 시 복구 기록 |

[운영 적용 가이드와 모의 배포 사례](./docs/OPERATIONS.md) · [기업 사례와 출처](#기업-사례와-적용-근거)

**기능 A · B · C · … · N**은 독립적으로 구현할 수 있는 작업을 뜻합니다. 점선 상자는 필요에 따라 추가할 수 있는 Sonnet 작업입니다. 별도 Codex Astra 세션에서 회귀 테스트를 작성하고 모든 작업이 합류한 뒤 결과를 기록하고 검증합니다.

각 단은 왼쪽에서 오른쪽으로 읽습니다. 실선은 기본 흐름이며 점선은 보완·수정·중단·복구 경로입니다. 그림의 01~06은 체크포인트를 남기는 작업 단계입니다.

- **대기 시간**을 줄이기 위해 파일과 테스트 환경을 분리할 수 있으면 구현과 테스트 작성을 동시에 진행합니다. 통합 후에는 검사와 독립 리뷰를 함께 시작하고 검토자가 검사 결과까지 대조합니다.
- **중복 실행**은 같은 통합본과 같은 조건의 유효한 증거가 있을 때만 생략합니다. 수정하면 전체 필수 검사와 독립 리뷰를 다시 수행합니다.
- **최종 판정**은 아래 표를 위에서부터 적용합니다. 점수는 100점 만점이며 반올림하기 전의 값으로 판정합니다.
- **자동 압축**은 각 세션의 사용량을 기준으로 합니다. [Codex 55% · Claude Code 60% 설정](#자동-압축-설정)을 권장합니다. 단계 완료 시에는 별도로 상태를 검증하고, 이미 압축한 뒤 변경이 없으면 중복 호출을 생략합니다.

| 판정 | 조건 | 다음 행동 |
| --- | --- | --- |
| ESCALATE | 75점 미만 또는 중단 조건 발생. 수정이 필요하지만 원인 불명, 위험, 한도 소진 중 하나에 해당할 때도 적용 | 상태 저장 후 사람의 판단 요청 |
| REVISE | 필수 검사 실패 또는 독립 리뷰 차단 의견 | 안전한 범위에서 수정 후 재검증 |
| HOLD | 필수 검사, 독립 리뷰 또는 채점 근거 미완료 | 누락 근거 보완 |
| REVISE | 필수 검사와 독립 리뷰 통과, 75점 이상 90점 미만 | 안전한 범위에서 수정 후 재검증 |
| PASS | 필수 검사와 독립 리뷰 통과, 90점 이상 | 허용된 다음 단계 진행 |

자동 수정은 두 REVISE 조건을 합쳐 작업 전체에서 최대 한 번입니다. 세션을 바꿔도 횟수를 유지합니다.

### 배포와 장애 대응

CI는 승인된 커밋에서 릴리스 산출물을 한 번 빌드합니다. 스테이징에서는 실행 상태와 실제 사용자 동작을 따로 검사합니다. 같은 산출물을 소수의 운영 트래픽에 먼저 제공하고 기존 버전과 비교합니다. 표본이 부족하면 확대를 보류하고, 장애가 확인되면 확대를 중지합니다.

사전 권한과 호환성이 확인된 경우에만 직전 정상 버전으로 자동 복귀합니다. 복구 후 헬스 체크, 스모크 테스트, 운영 지표를 다시 확인합니다. 원인이 불명확할 때만 허용된 범위에서 AI가 비식별 로그를 분석합니다.

### 작업 재개

압축 후에는 `STATE.md`부터 읽고 계획, 검사 이력, 위험 조건과 실제 변경을 확인합니다. 이전 작업에 이 파일이 없으면 기존 문서와 수정 이력에서 복원합니다. 작업 중에는 워커마다 `.harness/<작업명>/workers/<고유 작업 ID>/STATE.md`에 저장합니다. 복원할 때는 공통 기록과 자기 기록을 대조하고 실행 중인 작업을 중복으로 시작하지 않습니다. 세션 종료·인계 시에는 기록과 검증으로 마칩니다.

이 저장소는 Markdown 지침과 다이어그램을 제공합니다. CI, 환경 승인, 모니터링과 자동 롤백은 각 서비스에서 설정하고 검증해야 합니다. 모델 이름은 선호 역할을 나타냅니다. 실제 실행은 사용할 수 있는 도구와 권한에 따릅니다. 위임이 어려우면 순차 진행합니다. Markdown 자체는 파일을 감시하거나 다른 모델을 실행하지 않습니다. 운영 배포에는 별도 요청과 권한이 필요합니다.

## 24시간 지속 개선

첫 구현이 끝난 프로젝트를 사용자 개입 없이 계속 개선하려면 [지속 개선 루프](./loop/README.md)를 사용합니다. 같은 역할 배정으로 설계, 회귀 테스트, 구현, 통합, 검사, 독립 리뷰, 판정을 거친 변경만 전용 브랜치에 커밋하며, 단계마다 새 세션으로 시작해 문맥을 압축합니다. HARNESS.md만 쓸 때는 필요 없는 선택 기능입니다.

## 여러 프로젝트에서 쓰기

### 설치 스크립트 (omp · Codex · Claude Code)

[omp](https://omp.sh/)를 설치한 PC에서 한 번 실행합니다. Windows에서도 WSL 없이 `omp bash`로 동작하며, 다시 실행해도 결과가 같습니다.

```sh
git clone https://github.com/enderpawar/project-harness "$HOME/project-harness"
omp bash "$HOME/project-harness/setup/install.sh"
```

갱신할 때는 `git -C "$HOME/project-harness" pull` 후 같은 스크립트를 다시 실행합니다. 로그인 정보는 저장소에 넣지 않으므로 PC마다 omp `/login`(Anthropic, OpenAI Codex)과 `gh auth login`을 한 번 해야 합니다.

| 대상 | 설치 내용 |
| --- | --- |
| 스킬 | HARNESS.md → `~/.agents/skills/harness/SKILL.md` (omp · Codex), `~/.claude/skills/harness/SKILL.md` |
| 전역 지침 | [setup/global-block.md](./setup/global-block.md) → `~/.omp/agent/AGENTS.md`, `~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md`의 표시 구간만 교체 |
| omp 설정 | [setup/omp-settings.txt](./setup/omp-settings.txt)의 모델 역할 · 대체 모델 · 상태표시줄, [bulk 에이전트](./setup/omp/agents/bulk.md) |
| 단계별 압축 | [phase 압축 확장](./setup/omp/extensions/harness-compact.ts): todo phase(하네스 단계)가 끝나면 `/compact handoff`를 자동 실행. 진행 중인 작업을 끊지 않고 백그라운드에서 요약한 뒤 다음 턴 경계에서 적용. % 기준은 기본값(창 한도 근처)만 안전장치로 유지 |
| 자동 압축 | 아래 Codex · Claude Code 값이 없을 때만 추가 |

바꾸는 파일은 먼저 `*.bak-harness-<시각>`으로 백업합니다. Codex와 Claude Code 항목은 해당 도구 폴더가 있을 때만 적용합니다.

설치 후 프로젝트에서 **`하네스대로 ㄱㄱ`** 만 입력하면 목표를 진행 중인 `.harness/*/STATE.md` 또는 저장소의 기획서에서 찾아 설계부터 판정까지 확인 없이 진행합니다. PASS하면 `harness/<작업명>` 브랜치에 push하고 PR을 만듭니다. 사용자에게는 PASS, ESCALATE, 중단 조건, 권한 부족일 때만 돌아옵니다. omp에서 여러 턴에 걸친 긴 작업은 `/goal 하네스대로 ㄱㄱ`로 시작하면 목표를 끝낼 때까지 턴을 자동으로 이어갑니다.

### 수동 등록

스크립트 없이 등록하려면 에이전트에게 다음과 같이 요청하세요.

> 첨부한 HARNESS.md를 Codex와 Claude Code의 전역 harness 스킬로 등록해줘. 새 프로젝트에서 기획서를 첨부하거나 개발 목표를 확정하면 자동 적용되도록 두 전역 지침에 연결해줘. 기존 설정은 보존해줘.

| 환경 | 저장 위치 | 직접 호출 |
| --- | --- | --- |
| Codex | `~/.agents/skills/harness/SKILL.md` | `$harness 기획서.md` |
| Claude Code | `~/.claude/skills/harness/SKILL.md` | `/harness 기획서.md` |

다른 PC에서도 [HARNESS.md](./HARNESS.md)를 열어 **Download raw file**로 내려받고 기획서와 함께 첨부하면 됩니다.

## 자동 압축 설정

Codex는 여러 워커의 결과를 받을 공간을 45% 정도 남기고, Claude Code는 구현 중인 코드와 오류 기록을 조금 더 길게 유지하도록 정한 시작값입니다. **사용한 비율**을 기준으로 하며 실제 압축 시점은 도구가 사용량을 검사하는 시점에 따라 달라집니다. Markdown을 첨부하는 것만으로 전역 설정이 변경되지는 않습니다.

전역 등록 시 아래 요청을 함께 전달하면 됩니다.

> 각 에이전트의 기존 설정을 백업하고 HARNESS.md의 자동 압축 권장값을 적용해줘. Codex는 현재 모델의 실제 사용 가능 토큰 수로 계산해줘. 다른 설정을 보존하고 새 프로세스에서 확인해줘.

### Codex

`~/.codex/config.toml`의 첫 번째 섹션 헤더 위에 아래 키를 병합합니다. 예시는 사용 가능 토큰이 258,400개인 모델입니다.

```toml
model_auto_compact_token_limit = 142120
model_post_turn_compact_threshold_percent = 55
```

작업 중 한도는 고정 토큰 수입니다. 모델을 바꾸거나 다른 모델로 워커를 시작할 때는 `floor(사용 가능 토큰 수 × 0.55)`로 다시 계산하세요. 예를 들어 475,000개라면 261,250개입니다. 여러 모델이 같은 설정을 공유해야 한다면 가장 작은 창을 기준으로 잡으면 큰 창에서는 더 일찍 압축됩니다. 두 번째 키는 응답이 끝난 시점의 추가 검사입니다. [Codex 설정 참고](https://developers.openai.com/codex/config-reference/)

### Claude Code

`~/.claude/settings.json`의 기존 `env` 객체에 다음 키를 병합합니다.

```json
{
  "env": {
    "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "60"
  }
}
```

메인 세션과 하위 에이전트가 각각 자동 압축 창의 60%를 기준으로 동작합니다. 모델 한도 전에 압축하는 세션에서만 적용됩니다. [Claude Code 환경 변수 참고](https://code.claude.com/docs/en/env-vars#claude-autocompact-pct-override)

### 확인과 복구

1. 설정을 읽는 계정과 경로를 확인하고 기존 파일을 백업합니다. 같은 키를 두 번 추가하지 않습니다.
2. 새 Codex 프로세스의 `config/read`에서 두 값을 확인하고 Claude Code는 `claude doctor`로 설정 오류를 검사합니다. 워커가 별도 설정 경로를 사용하면 해당 경로도 확인합니다.
3. 실제 압축 여부는 각 세션의 압축 이벤트로 확인합니다. 한 번의 큰 출력으로 기준을 넘을 수 있으므로 긴 로그는 파일에 저장하고 필요한 부분만 읽습니다.
4. 문제가 생기면 변경한 키만 이전 값으로 복원하고 새 세션에서 확인합니다.

## 기업 사례와 적용 근거

각 링크는 해당 기업이 공개한 설계나 공식 문서입니다. 이 프로젝트가 선택한 모델, 75·90점 기준, 수정 1회, 단계별 Compact는 자체 운영 규칙입니다.

| 근거 | 공개된 방식 | 하네스에 반영한 결정 |
| --- | --- | --- |
| [OpenAI의 에이전트 개발 환경](https://openai.com/index/harness-engineering/) | 변경별 worktree에서 앱과 관측 환경을 격리하고 에이전트 리뷰를 수행 | 기능별 작업 영역을 분리하고 실제 UI·로그를 근거로 사용 |
| [Stripe Minions](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) | 에이전트 작업과 정해진 코드 실행을 조합하고 CI 반복 횟수를 제한 | 모델은 설계·구현·판정·예외 분석에 사용하고 정상 배포는 CI/CD가 수행 |
| [Anthropic의 에이전트 평가](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | 재현 가능한 자동 채점을 우선하고 모델·사람 평가로 보완 | 검사 실패와 증거 누락을 점수로 상쇄할 수 없게 구성 |
| [GitLab 테스트 환경](https://handbook.gitlab.com/handbook/engineering/testing/test-environments-catalog/) | 스테이징의 카나리와 기본 환경에서 핵심 흐름을 검사하고 실패 시 배포 차단 | 헬스 체크와 사용자 동작 검증을 별도로 기록 |
| [Amazon의 자동 배포](https://aws.amazon.com/builders-library/automating-safe-hands-off-deployments/) | 소규모 배포, 버전 호환성 검사, 단계별 관찰과 자동 롤백 | 복구 가능성을 확인한 뒤 제한 배포하고 복구 후 재검증 |
| [Google SRE의 카나리 평가](https://sre.google/workbook/canarying-releases/) | 신버전과 비교군 지표를 분리하고 대표성 있는 표본과 관찰 시간 확보 | 전체 평균에 가려진 회귀를 찾고 표본 부족 시 확대 보류 |
| [Stripe의 온라인 데이터 이전](https://stripe.com/blog/online-migrations) | 새 저장소에 쓰기를 병행하고 기존 데이터를 채운 뒤 비교하며 단계적으로 전환 | 스키마 확장과 삭제를 분리하고 구버전 복귀 가능성을 확인 |
| [GitHub 브랜치 보호](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) · [환경 보호](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) · [빌드 출처](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations) | 필수 검사와 승인, 환경별 보호 규칙, 산출물 출처 검증을 지원 | 커밋·산출물·배포 환경을 연결하고 실제 적용 여부를 프로젝트에서 확인 |
