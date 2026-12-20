import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";

// Gives the main agent a way to compact at a harness stage boundary (HARNESS.md section 4)
// without interrupting the run: the handoff summary is prepared in the background from a
// snapshot and replaces the history at the next turn boundary, so tool loops and running
// subagents are never aborted.
export default function harnessCompact(pi: ExtensionAPI) {
	const z = pi.zod;
	let scheduled = false;

	pi.registerTool({
		name: "harness_compact",
		label: "Harness Compact",
		description:
			"Compact this session's context at a completed harness stage (HARNESS.md section 4) without interrupting work. " +
			"Call it once per completed stage, only after STATE.md has been written and checked against the actual results, " +
			"and only where HARNESS.md allows compaction for that stage. Never call it per task or todo item. " +
			"The summary is prepared in the background and applied at the next turn boundary; keep working meanwhile.",
		parameters: z.object({
			state: z.string().describe("Path of the STATE.md just written and verified"),
			stage: z.string().describe("Completed stage, e.g. '02 구현과 테스트 작성'"),
		}),
		approval: "write",
		async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
			const reply = (text: string) => ({ content: [{ type: "text" as const, text }] });
			if (ctx.agent.kind !== "main") {
				return reply("harness_compact runs only in the main session; subagents compact on their own threshold.");
			}
			if (scheduled) return reply("A stage compaction is already scheduled; it applies at the next turn boundary.");

			scheduled = true;
			const guidance =
				`하네스 ${params.stage} 완료 지점. 이후 작업은 ${params.state}부터 다시 읽고 이어간다. ` +
				"요약에는 작업 ID, 현재 단계와 다음 행동, 확정된 계약·결정, 미해결 오류, 누적 수정 횟수, " +
				"진행 중인 백그라운드 작업 ID만 남기고 상세 내용은 .harness 문서 경로로 대신한다.";
			ctx
				.compact({ mode: "handoff", internalGuidance: guidance })
				.catch(error => {
					if (ctx.hasUI) ctx.ui.notify(`harness_compact failed: ${error instanceof Error ? error.message : error}`, "warning");
				})
				.finally(() => {
					scheduled = false;
				});
			return reply(
				`Stage compaction scheduled after ${params.stage}. Keep working; after it applies, re-read ${params.state} first.`,
			);
		},
	});
}
