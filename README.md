# Project Harness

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

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#111111","primaryColor":"#1f1f1f","primaryTextColor":"#f5f5f5","primaryBorderColor":"#999999","lineColor":"#c4c4c4","textColor":"#eeeeee","clusterBkg":"#414141","clusterBorder":"#888888","edgeLabelBackground":"#272727","fontFamily":"Malgun Gothic, sans-serif","fontSize":"16px"},"flowchart":{"curve":"basis","nodeSpacing":28,"wrappingWidth":370,"rankSpacing":44,"padding":14,"subGraphTitleMargin":{"top":5,"bottom":14}}}}%%
flowchart TB
    subgraph DEV["1단 · AI 개발과 통합"]
        direction LR
        U([사용자 요청]) --> P["01 · Codex Astra 설계<br/>gpt-6.3-astra<br/>완료 기준 · 계약 · 복구 계획"]
        P --> S1["STATE.md 기록<br/>검증 후 Compact"]
        S1 --> A1["02 · Sonnet　기능 A 구현"]
        S1 --> A2["02 · Sonnet　기능 B 구현"]
        S1 --> A3["02 · Sonnet　기능 C 구현"]
        S1 --> AN["…　Sonnet　기능 N 구현"]
        S1 --> B["02 · Codex Astra<br/>gpt-6.3-astra<br/>회귀 테스트 작성"]
        A1 --> S2["전체 결과 기록<br/>검증 후 Compact"]
        A2 --> S2
        A3 --> S2
        AN --> S2
        B --> S2
        S2 --> I["03 · Opus 통합<br/>버전 고정 · 로컬 빌드"]
        I --> S3["빌드 통과 후 기록<br/>검증 후 Compact"]
    end
    subgraph QA["2단 · 검증과 독립 리뷰"]
        direction LR
        V([통합본]) --> T["04 · 필수 검사<br/>단위 · 통합 · 회귀"]
        V --> R["04 · 읽기 전용 독립 리뷰<br/>요구사항 · 변경 영향"]
        V --> K["04 · 위험별 검사<br/>보안 · 데이터 · DB 호환성"]
        T --> J{"Codex Astra<br/>gpt-6.3-astra<br/>100점 만점 평가"}
        R --> J
        K --> J
        J -->|PASS| Z["90점 이상<br/>필수 검사 · 독립 리뷰 통과<br/>기록 · 검증 후 Compact"]
        Z --> PR["PR 필수 검사 · 승인 확인<br/>검토한 변경과 병합본 대조"]
        PR -->|일치| RC(["릴리스 후보 확정<br/>커밋 SHA · 복구 버전 기록"])
        PR -. 불일치 .-> REDO["승격 중단 · 03부터 재검증"]
        J -. HOLD .-> H["검사 · 리뷰 · 근거 미완료<br/>누락 항목 보완"]
        H -. 같은 버전 .-> J
        J -. REVISE .-> F["75점 이상 90점 미만<br/>또는 필수 검사 · 리뷰 실패<br/>05 · 안전한 수정 최대 1회"]
        F -. 03 재통합 · 압축 보류 .-> V
        J -. ESCALATE .-> X(["75점 미만 또는 중단 조건<br/>수정 불가 · 재실패<br/>상태 저장 · 판단 요청"])
    end
    subgraph OPS["3단 · CI/CD와 운영 복구"]
        direction LR
        CI["06 · GitHub Actions 등<br/>CI 테스트 · 빌드<br/>digest 기록"] --> ST["스테이징 배포<br/>헬스 체크 · 스모크 테스트<br/>DB 호환성 확인"]
        ST -->|통과| AU["환경 승인 · 권한<br/>동일 digest 확인"]
        AU -->|승격| CN["카나리 · 운영 스모크 테스트<br/>오류율 · 지연 · 성공률<br/>기존 버전과 비교"]
        CN --> G{"단계별 확대<br/>지표 판정"}
        G -->|전체 정상| OK(["전체 배포 완료<br/>버전 · 지표 · 로그 보관"])
        G -. 지표 부족 .-> W["확대 보류 · 추가 관찰"]
        W -. 시간 초과 .-> ON
        G -. 이상 .-> RB["직전 정상본 자동 롤백<br/>권한 · 호환성 확인 시에만<br/>헬스 · 스모크 · 지표 재검증"]
        RB -. 불가 · 실패 .-> ON(["담당자 호출<br/>장애 대응"])
        RB -->|정상| DONE(["복구 확인<br/>장애 기록"])
        CI -. CI 실패 .-> STOP["운영 승격 중단<br/>실패 검사 · 로그 보관"]
        ST -. 검증 실패 .-> STOP
        AU -. 미충족 .-> STOP
        STOP -. 원인 불명 .-> DIAG["Codex Astra · gpt-6.3-astra<br/>비식별 로그로 원인 진단"]
    end
    DEV -->|버전이 고정된 통합본| QA
    QA -->|배포 요청 · 권한 확인<br/>정상 경로 모델 호출 없음| OPS
    style OPS fill:#414141,stroke:#888888,color:#ffffff
    classDef default fill:#1f1f1f,stroke:#999999,color:#f5f5f5
    style AN fill:#292929,stroke:#bbbbbb,stroke-dasharray:5 4,color:#f5f5f5
    style DEV fill:#414141,stroke:#888888,color:#ffffff
    style QA fill:#414141,stroke:#888888,color:#ffffff
    linkStyle default stroke:#c4c4c4,color:#eeeeee
```

[흑백 Mermaid 원본](./docs/workflow.mmd) · [큰 이미지로 보기](./docs/workflow.png)

**기능 A · B · C · … · N**은 독립적으로 구현할 수 있는 작업을 뜻합니다. 점선 상자는 필요에 따라 추가할 수 있는 Sonnet 작업입니다. 별도 Codex Astra 세션에서 회귀 테스트를 작성하고 모든 작업이 합류한 뒤 결과를 기록하고 검증합니다.

각 단은 왼쪽에서 오른쪽으로 읽습니다. 실선은 기본 흐름이며 점선은 보완·수정·중단·복구 경로입니다. 그림의 01~06은 체크포인트를 남기는 작업 단계입니다.

- **대기 시간**을 줄이기 위해 파일과 테스트 환경을 분리할 수 있으면 구현과 테스트 작성을 동시에 진행합니다. 통합 후에는 검사와 독립 리뷰를 함께 시작하고 검토자가 검사 결과까지 대조합니다.
- **중복 실행**은 같은 통합본과 같은 조건의 유효한 증거가 있을 때만 생략합니다. 수정하면 전체 필수 검사와 독립 리뷰를 다시 수행합니다.
- **최종 판정**은 아래 표를 위에서부터 적용합니다. 점수는 100점 만점이며 반올림하기 전의 값으로 판정합니다.
- **Compact**는 단계가 끝나면 `STATE.md`를 저장하고 실제 결과와 대조한 뒤 수행합니다. 디버깅과 수정 중에는 재검증 통과까지 압축을 보류합니다. 단계 도중 컨텍스트 한계가 임박하면 중간 상태를 저장하고 같은 단계로 돌아옵니다.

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

압축 후에는 `STATE.md`부터 읽고 계획, 검사 이력, 위험 조건과 실제 변경을 확인합니다. 이전 작업에 이 파일이 없으면 기존 문서와 수정 이력에서 복원합니다. 같은 세션에서 계속하고 압축 기능이 있을 때만 Compact를 호출합니다. 세션 종료·인계 시에는 기록과 검증으로 마칩니다.

이 저장소는 Markdown 지침과 다이어그램을 제공합니다. CI, 환경 승인, 모니터링과 자동 롤백은 각 서비스에서 설정하고 검증해야 합니다. 모델 이름은 선호 역할을 나타냅니다. 실제 실행은 사용할 수 있는 도구와 권한에 따릅니다. 위임이 어려우면 순차 진행합니다. Markdown 자체는 파일을 감시하거나 다른 모델을 실행하지 않습니다. 운영 배포에는 별도 요청과 권한이 필요합니다.

## 여러 프로젝트에서 쓰기

이 PC에 한 번 등록하려면 에이전트에게 다음과 같이 요청하세요.

> 첨부한 HARNESS.md를 Codex와 Claude Code의 전역 harness 스킬로 등록해줘. 새 프로젝트에서 기획서를 첨부하거나 개발 목표를 확정하면 자동 적용되도록 두 전역 지침에 연결해줘. 기존 설정은 보존해줘.

| 환경 | 저장 위치 | 직접 호출 |
| --- | --- | --- |
| Codex | `~/.agents/skills/harness/SKILL.md` | `$harness 기획서.md` |
| Claude Code | `~/.claude/skills/harness/SKILL.md` | `/harness 기획서.md` |

다른 PC에서도 [HARNESS.md](./HARNESS.md)를 열어 **Download raw file**로 내려받고 기획서와 함께 첨부하면 됩니다.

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
