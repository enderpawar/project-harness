import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";

const CLOSED: Record<string, true> = { completed: true, abandoned: true };

// Compacts the main session whenever a todo phase finishes and work remains (HARNESS.md section 4:
// one phase per harness stage). Runs as `/compact handoff`: the summary is prepared in the background
// and replaces the history at the next turn boundary, so the running turn, its tool loop and its
// subagents are never aborted. Selected by the `todo.backend` setting.
export default function harnessPhaseCompact(pi: ExtensionAPI) {
	let sessionId: string | undefined;
	let finished = new Set<string>();
	let scheduled = false;

	pi.registerTodoBackend({
		id: "harness-phase-compact",
		label: "Harness phase compact",
		description: "Compacts context when a todo phase finishes, without interrupting the run",
		replace(phases, ctx) {
			const id = ctx.sessionManager.getSessionId();
			const nowFinished = new Set(
				phases
					.filter(
						phase =>
							phase.tasks.every(task => CLOSED[task.status]) &&
							phase.tasks.some(task => task.status === "completed"),
					)
					.map(phase => phase.name),
			);
			const completed = [...nowFinished].filter(name => !finished.has(name));
			// A new or resumed session only records its baseline.
			const sameSession = id === sessionId;
			sessionId = id;
			finished = nowFinished;

			const workRemains = phases.some(phase => phase.tasks.some(task => !CLOSED[task.status]));
			if (!sameSession || completed.length === 0 || !workRemains || scheduled) return;

			scheduled = true;
			const guidance =
				`todo phase '${completed.join("', '")}' 완료 지점. 진행 중인 하네스 작업이 있으면 .harness/<작업명>/STATE.md부터 다시 읽고 이어간다. ` +
				"요약에는 작업 ID, 현재 단계와 다음 행동, 확정된 계약·결정, 미해결 오류, 누적 수정 횟수, " +
				"진행 중인 백그라운드 작업 ID만 남기고 상세 내용은 .harness 문서 경로로 대신한다.";
			ctx
				.compact({ mode: "handoff", internalGuidance: guidance })
				.catch(error => {
					if (ctx.hasUI) ctx.ui.notify(`Phase compaction skipped: ${error instanceof Error ? error.message : error}`, "info");
				})
				.finally(() => {
					scheduled = false;
				});
		},
	});
}
