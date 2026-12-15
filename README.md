# Project Harness

[**HARNESS.md**](./HARNESS.md) 한 파일에 개발 계획, Mermaid 흐름도, 위험별 검사와 평가 규칙이 들어 있습니다. Codex와 Claude Code에서 별도 설치 없이 사용합니다.

## 시작하기

작업할 프로젝트를 열고 `HARNESS.md`와 기획서를 함께 첨부하세요. 기획서가 없다면 목표를 한 문장으로 적어도 됩니다.

> 이 하네스로 첨부한 기획서의 프로젝트 구조를 잡아줘.

계획이 확정됐고 구현까지 원할 때는 다음처럼 요청하세요.

> 이 하네스로 기획서의 첫 기능부터 구현하고 테스트해줘.

프로젝트에 파일을 쓸 수 있는 세션에서 에이전트가 `.harness/<작업명>/`에 Markdown을 작성합니다. 같은 작업은 기존 계획과 평가 이력을 읽고 이어갑니다. 파일을 저장하기만 해서는 실행되지 않습니다.

## 어떤 결과가 생기나요?

| 선택 | 예시 | 생성 파일 |
| --- | --- | --- |
| soft | 빈 화면 안내 문구 수정 | PLAN.md |
| medium | 부서 필터와 차트를 연결하는 프로토타입 | PLAN.md, REVIEW.md |
| hard | 담당자별 고객사 데이터 조회 범위 제한 | PLAN.md, REVIEW.md, RISK.md |

기본값은 `auto`입니다. 명시하려면 요청 앞에 `soft`, `medium`, `hard`를 붙이세요. 고위험 작업에는 필수 검토를 유지합니다.

```mermaid
flowchart LR
    A[기획서 또는 목표] --> B{영향과 위험}
    B -->|soft| C[작업 계획]
    B -->|medium| D[계획과 평가 기준]
    B -->|hard| E[계획과 평가 기준 및 복구 절차]
    C --> F[실행할 첫 작업]
    D --> F
    E --> F
```

계획 단계에는 검사 결과와 점수를 미평가로 남깁니다. 구현 이후 에이전트가 근거와 산식을 기록하며 필수 검사가 실패하면 점수와 관계없이 통과를 차단합니다. 모델별 역할은 사용 가능한 도구에 맞게 수행합니다. 외부 모델 호출이나 배포를 실행하는 백그라운드 서비스는 포함하지 않습니다.

## 여러 프로젝트에서 계속 쓰려면

매번 첨부하는 대신 같은 [HARNESS.md](./HARNESS.md)를 에이전트에게 아래와 같이 한 번 등록해 달라고 요청할 수 있습니다.

> 첨부한 HARNESS.md를 이 PC의 Codex와 Claude Code에 전역 harness 스킬로 등록해줘. 새 프로젝트 시작 시 기획서만 전달해도 적용되도록 두 전역 지침에 연결하고 기존 설정은 보존해줘.

| 환경 | 같은 파일을 저장할 위치 | 직접 호출 |
| --- | --- | --- |
| Codex | `~/.agents/skills/harness/SKILL.md` | `$harness auto 기획서.md` |
| Claude Code | `~/.claude/skills/harness/SKILL.md` | `/harness auto 기획서.md` |

저장소에서 내려받을 때는 [HARNESS.md](./HARNESS.md)를 열고 **Download raw file**을 선택하세요. 다른 파일은 필요 없습니다.
