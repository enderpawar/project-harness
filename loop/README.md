# 24시간 지속 개선 루프

사용자 개입 없이 개선할 일을 찾고, 승인받고, 고치고, 검증해 커밋하는 일을 정해진 시간 동안 반복합니다. 첫 구현과 판정은 [HARNESS.md](../HARNESS.md)로 하고, 이후의 개선을 이 루프에 맡깁니다. HARNESS.md의 "작업 전체에서 수정 1회"는 여기서 **회차마다 1회**로 적용됩니다.

```mermaid
flowchart LR
    P["01 설계<br/>Astra"] --> A{"승인 위임<br/>Opus"}
    A -->|승인| B["02 회귀 테스트<br/>별도 Astra"]
    A -. 거절 .-> P
    B --> I["02 구현<br/>Sonnet"]
    I --> M["03 통합<br/>Opus"]
    M --> C["04 필수 검사<br/>실행기"]
    C -->|통과| R["04 독립 리뷰<br/>별도 Opus"]
    R -->|차단 없음| J{"04 판정<br/>Astra"}
    J -->|90점 이상| K["커밋"]
    C -. 실패 .-> F["05 수정 1회<br/>Sonnet"]
    R -. 차단 .-> F
    J -. 75~90점 .-> F
    F --> M
    F -. 재실패 .-> D["폐기<br/>패치 보관"]
    J -. 75점 미만 .-> D
    K --> P
    D --> P
```

- **역할:** HARNESS.md의 배정을 그대로 씁니다. Astra는 omp로 실행하며 읽기와 검색 도구만 받습니다. 회귀 테스트는 내용만 돌려주고 실행기가 테스트 폴더에 저장한 뒤, 수정 전 코드에서 먼저 실행해 결과를 남깁니다.
- **대체와 복귀:** Claude와 Codex 중 한쪽이 한도에 걸리거나 오류가 나면 다른 쪽이 구현과 리뷰까지 그 단계를 대신합니다. 한도는 초기화 시각에, 오류는 30분 뒤에 원래 모델로 돌아갑니다. `status`에 쉬는 이유와 회차별 실제 담당이 나오고, 커밋에도 담당이 남습니다.
- **단계별 압축:** 단계마다 새 프로세스로 시작해 필요한 기록만 받습니다. 오래 돌아도 문맥이 쌓이지 않습니다. 한 단계가 길어지면 Claude Code 자동 압축이 60%에서 작동합니다.
- **승인 위임:** 계획을 만들지 않은 Opus 세션이 사용자 대신 승인합니다. 배포, 과금, 실서비스 접근, push, 검사 완화는 승인으로도 풀리지 않습니다.
- **고정된 증거:** 검사와 리뷰를 받은 파일 내용(git tree)이 커밋과 다르면 멈춥니다. 통과한 테스트 수가 직전 커밋보다 줄면 실패로 처리합니다.
- **사용 한도:** 5시간 한도 90%, 주간 한도 80%에서 그 모델을 쉬게 합니다. 둘 다 막혔을 때만 먼저 풀리는 시각까지 기다렸다가 같은 단계부터 이어갑니다. 주간 20%는 사용자 몫으로 남깁니다.
- **복구:** 프로세스가 죽거나 재부팅해도 다시 시작합니다. 끝나지 않은 변경은 패치로 보관하고 마지막 커밋부터 진행합니다.

## 준비

Linux(systemd), Python 3.12 이상, git, 로그인된 Claude Code, Codex CLI, omp(OpenAI Codex 로그인)가 필요합니다. 로그아웃 뒤에도 돌리려면 `loginctl enable-linger`를 한 번 실행합니다.

1. 루프 전용 worktree와 브랜치를 만들고 의존성을 설치합니다. **직접 작업하는 폴더를 지정하지 마세요.** 실패한 변경은 `git reset --hard`로 지웁니다. 시작할 때 커밋하지 않은 변경이 있으면 건드리지 않고 멈춥니다.
2. 상태 폴더(예: `~/.local/state/harness-loop/my-project`)에 [example](./example)의 `config.json`과 `check`를 복사해 고칩니다. 에이전트가 검사를 바꾸지 못하게 worktree 밖에 두고, 경로에 공백을 넣지 않습니다.
3. `check <이름>`이 모두 통과하는지 확인합니다. 기준 검사가 실패하면 루프가 시작되지 않습니다.

| 설정 | 내용 |
| --- | --- |
| `goal`, `context` | 모든 단계에 전달하는 목표와 먼저 읽을 문서 |
| `protected` | 바꾸면 실패로 처리할 파일이나 폴더 |
| `checks` | 필수 검사. `count`는 통과 건수를 찾는 정규식, `timeout_min`은 제한 시간 |
| `hours`, `session_cap`, `weekly_cap` | 실행 시간(기본 24, `null`이면 `stop`할 때까지)과 사용 한도 기준(기본 0.90, 0.80) |
| `codex_usage` | Codex 사용량을 `{"session": {"usedPercent", "resetsAt"}, "weekly": {...}}` JSON으로 출력하는 명령(`resetsAt`은 밀리초). Orca에서는 `orca account list --json`의 `.result.rateLimits.codex`를 씁니다. 비우거나 읽지 못하면 Codex가 한도 오류를 낼 때만 넘깁니다 |
| `test_dirs` | 회귀 테스트를 저장할 폴더와 그 테스트를 실행할 검사 이름. 비우면 테스트를 추가할 수 없습니다 |
| `models`, `alternates` | `plan`, `approve`, `tests`, `implement`, `integrate`, `review`, `judge`별 모델과, `codex`와 `claude`가 막혔을 때 대신할 모델. `omp:`는 읽기 전용 omp, `codex:`는 Codex CLI로 실행합니다 |

루프가 도는 중에도 `config.json`을 고치면 다음 회차부터 적용됩니다. 작업 폴더와 브랜치, 실행 시간은 다시 시작해야 바뀝니다.

## 실행

```sh
python3 loop/harness_loop.py start  ~/.local/state/harness-loop/my-project
python3 loop/harness_loop.py watch  ~/.local/state/harness-loop/my-project
python3 loop/harness_loop.py status ~/.local/state/harness-loop/my-project
python3 loop/harness_loop.py stop   ~/.local/state/harness-loop/my-project
```

`start`는 백그라운드 서비스로 실행되므로 화면에 아무것도 나오지 않습니다. **시작한 뒤 작업 중인 터미널이나 Orca 탭에 `watch`를 띄워 두세요.** 단계, 도구 사용, 결과가 실시간으로 나오며 닫아도 루프에는 영향이 없습니다.

기한이 끝나면 스스로 멈춥니다. 다시 `start`하면 기록을 이어받아 새로 24시간을 시작합니다. 상태 폴더의 `STATE.md`에 회차별 결과와 다음 후보가, `cycles/`에 단계별 기록과 폐기된 패치가 남습니다. 결과는 로컬 브랜치에만 커밋되므로 검토한 뒤 직접 병합하거나 push합니다.

## 한계

- 에이전트는 Claude Code의 `dontAsk` 허용 목록과 omp의 도구 목록으로 제한됩니다. omp의 읽기 도구는 작업 폴더 밖도 읽을 수 있어 지시문으로만 막습니다. 운영체제 수준의 격리는 아닙니다. Codex CLI로 대신할 때는 Codex 샌드박스가 작업 폴더 밖 쓰기와 네트워크를 막습니다. 그 안에서는 소켓을 쓰는 검사가 돌지 않으므로 실행기가 밖에서 검사해 실패를 통합 단계에 넘깁니다. 구현 단계가 작성한 테스트는 `check`를 통해 실행되므로, 비밀이 있는 컴퓨터에서는 컨테이너나 별도 계정에서 돌리는 편이 안전합니다.
- 노트북은 전원을 연결하고 덮개를 열어 두세요. 유휴 절전은 막지만 덮개를 닫아 생기는 절전은 막지 않습니다.
- 커밋은 로컬 검사와 리뷰를 통과했다는 뜻입니다. 배포 승인이나 실기기 검증을 대신하지 않습니다.

실행기 시험: `cd loop && python3 -m unittest`
