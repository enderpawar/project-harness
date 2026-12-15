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

## 실행 흐름

모든 작업에서 필수 검사, 독립 리뷰, 복구 계획을 유지합니다. 작게 바꾸는 작업은 네 문서에 필요한 내용만 짧게 기록합니다.

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#111111","primaryColor":"#1f1f1f","primaryTextColor":"#f5f5f5","primaryBorderColor":"#999999","lineColor":"#c4c4c4","textColor":"#eeeeee","clusterBkg":"#414141","clusterBorder":"#888888","edgeLabelBackground":"#272727","fontFamily":"Malgun Gothic, sans-serif","fontSize":"16px"},"flowchart":{"curve":"basis","nodeSpacing":30,"rankSpacing":44,"padding":14,"subGraphTitleMargin":{"top":5,"bottom":14}}}}%%
flowchart TB
    subgraph DEV["설계 · 구현 · 통합"]
        direction LR
        U([사용자 요청]) --> P["01 · Codex Astra 설계<br/>gpt-6.3-astra<br/>완료 기준 · 복구 계획"]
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
        S2 --> I["03 · Opus 통합<br/>버전 고정 · 빌드"]
        I --> S3["빌드 결과 기록<br/>검증 후 Compact"]
    end
    subgraph QA["검증 · 리뷰 · 배포"]
        direction LR
        V([통합본]) --> T["04 · 필수 검사"]
        V --> R["04 · 독립 리뷰"]
        T --> J{"Codex Astra<br/>gpt-6.3-astra<br/>100점 만점 평가"}
        R --> J
        J -->|PASS| Z["90점 이상<br/>필수 검사 · 독립 리뷰 통과<br/>기록 · 검증 후 Compact"]
        Z -->|요청과 권한 확인| D["06 · CI · 스테이징<br/>통과 시 운영 배포"]
        D --> M{"운영 지표<br/>정상?"}
        M -->|예| E(["결과 기록<br/>검증 후 Compact"])
        M -. 아니요 .-> L["허용된 복구 실행<br/>운영 상태 재확인"]
        J -. HOLD .-> H["검사 · 리뷰 · 근거 미완료<br/>누락 항목 보완"]
        H -. 같은 버전 .-> J
        J -. REVISE .-> F["75점 이상 90점 미만<br/>또는 필수 검사 · 리뷰 실패<br/>05 · 안전한 수정 최대 1회"]
        F -. 03 재통합 · 압축 보류 .-> V
        J -. ESCALATE .-> X(["75점 미만 또는 중단 조건<br/>수정 불가 · 재실패<br/>상태 저장 · 판단 요청"])
    end
    DEV -->|통합본 인계| QA
    classDef default fill:#1f1f1f,stroke:#999999,color:#f5f5f5
    style AN fill:#292929,stroke:#bbbbbb,stroke-dasharray:5 4,color:#f5f5f5
    style DEV fill:#414141,stroke:#888888,color:#ffffff
    style QA fill:#414141,stroke:#888888,color:#ffffff
    linkStyle default stroke:#c4c4c4,color:#eeeeee
```

[흑백 Mermaid 원본](./docs/workflow.mmd) · [큰 이미지로 보기](./docs/workflow.png)

**기능 A · B · C · … · N**은 독립적으로 구현할 수 있는 작업을 뜻합니다. 점선 상자는 필요에 따라 추가할 수 있는 Sonnet 작업입니다. 별도 Codex Astra 세션에서 회귀 테스트를 작성하고 모든 작업이 합류한 뒤 결과를 기록하고 검증합니다.

실선은 기본 진행 경로, 점선은 근거 보완·수정·판단 요청·복구 경로입니다. 위쪽은 설계부터 빌드까지, 아래쪽은 검증부터 배포까지 왼쪽에서 오른쪽으로 읽습니다.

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

### 작업 재개

압축 후에는 `STATE.md`부터 읽고 계획, 검사 이력, 위험 조건과 실제 변경을 확인합니다. 이전 작업에 이 파일이 없으면 기존 문서와 수정 이력에서 복원합니다. 같은 세션에서 계속하고 압축 기능이 있을 때만 Compact를 호출합니다. 세션 종료·인계 시에는 기록과 검증으로 마칩니다.

모델 이름은 선호 역할을 나타냅니다. 실제 실행은 사용할 수 있는 도구와 권한에 따릅니다. 위임이 어려우면 순차 진행합니다. Markdown 자체는 파일을 감시하거나 다른 모델을 실행하지 않습니다. 운영 배포에는 별도 요청과 권한이 필요합니다.

## 여러 프로젝트에서 쓰기

이 PC에 한 번 등록하려면 에이전트에게 다음과 같이 요청하세요.

> 첨부한 HARNESS.md를 Codex와 Claude Code의 전역 harness 스킬로 등록해줘. 새 프로젝트에서 기획서를 첨부하거나 개발 목표를 확정하면 자동 적용되도록 두 전역 지침에 연결해줘. 기존 설정은 보존해줘.

| 환경 | 저장 위치 | 직접 호출 |
| --- | --- | --- |
| Codex | `~/.agents/skills/harness/SKILL.md` | `$harness 기획서.md` |
| Claude Code | `~/.claude/skills/harness/SKILL.md` | `/harness 기획서.md` |

다른 PC에서도 [HARNESS.md](./HARNESS.md)를 열어 **Download raw file**로 내려받고 기획서와 함께 첨부하면 됩니다.
