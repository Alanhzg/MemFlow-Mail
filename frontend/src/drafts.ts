// Older approvals stored a memory note after the message body. Keep that note
// out of the editor and compare submissions with the same visible body.
export function visibleDraftBody(body: string | null | undefined): string {
  return (body ?? "").replace(/\n\n（已应用偏好：.*）\s*$/u, "");
}

export function approvalDecision(
  task: ApprovalTask,
  approved: boolean,
  draft: string,
  feedback: string,
): ApprovalDecision {
  const original = visibleDraftBody(task.request.payload.body);
  return {
    decision: approved ? "approve" : "reject",
    ...(approved && draft !== original ? { edited_draft: draft } : {}),
    ...(feedback ? { feedback } : {}),
  };
}
import type { ApprovalDecision, ApprovalTask } from "./types";
