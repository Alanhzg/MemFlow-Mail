/**
 * 前后端类型契约检查。
 *
 * 这个文件不参与运行，只在 `tsc --noEmit` 时做编译期断言：
 * 如果后端 `app/api_models.py` 新增了字段，而 `types.ts` 没有同步声明，
 * 这里会直接编译失败并指出缺了哪个字段。
 *
 * 这正是 f8452c7 那类回归（后端加了 saved_accounts，前端类型没跟上）的防线。
 * 类型来源由 `npm run types:gen` 从 `openapi.json` 生成。
 */

import type { components } from "./api-types";
import type {
  ActionPlan,
  AgentRun,
  AgentRunPage,
  AgentState,
  ApprovalTask,
  CalendarApproval,
  CalendarEvent,
  DetectedTask,
  MailAccountStatus,
  MailMessage,
  MemoryPage,
  MemoryRecord,
  MessagePage,
  PlanStep,
  SavedMailAccount,
  SyncResult,
  TokenUsage,
  TraceEvent,
} from "./types";

type Schemas = components["schemas"];

/** 去掉 `[key: string]: unknown` 这类索引签名，只保留显式声明的字段。 */
type ExplicitKeys<T> = {
  [K in keyof T as string extends K ? never : number extends K ? never : K]: T[K];
};

/** 生成类型里有、手写类型里没有的字段。 */
type MissingFields<Hand, Gen> = Exclude<keyof ExplicitKeys<Gen>, keyof Hand>;

/** 缺字段时返回携带字段名的对象类型，让 tsc 的错误信息直接指出问题。 */
type AssertCovered<Hand, Gen> = MissingFields<Hand, Gen> extends never
  ? true
  : { 前端缺少字段: MissingFields<Hand, Gen> };

export const contractChecks = {
  savedAccount: true as AssertCovered<SavedMailAccount, Schemas["SavedMailAccountResponse"]>,
  mailAccountStatus: true as AssertCovered<MailAccountStatus, Schemas["MailAccountStatusResponse"]>,
  syncResult: true as AssertCovered<SyncResult, Schemas["MailSyncResultResponse"]>,
  mailMessage: true as AssertCovered<MailMessage, Schemas["MailMessageResponse"]>,
  messagePage: true as AssertCovered<MessagePage, Schemas["MessagePageResponse"]>,
  traceEvent: true as AssertCovered<TraceEvent, Schemas["TraceEventResponse"]>,
  detectedTask: true as AssertCovered<DetectedTask, Schemas["DetectedTaskResponse"]>,
  planStep: true as AssertCovered<PlanStep, Schemas["PlanStepResponse"]>,
  actionPlan: true as AssertCovered<ActionPlan, Schemas["ActionPlanResponse"]>,
  agentState: true as AssertCovered<AgentState, Schemas["MailAgentStateResponse"]>,
  agentRun: true as AssertCovered<AgentRun, Schemas["AgentRunResponse"]>,
  startRun: true as AssertCovered<AgentRun, Schemas["StartRunResponse"]>,
  approvalTask: true as AssertCovered<ApprovalTask, Schemas["ApprovalTaskResponse"]>,
  approvalRequest: true as AssertCovered<
    ApprovalTask["request"],
    Schemas["ApprovalRequestResponse"]
  >,
  memoryRecord: true as AssertCovered<MemoryRecord, Schemas["MemoryRecordResponse"]>,
  agentRunPage: true as AssertCovered<AgentRunPage, Schemas["AgentRunPageResponse"]>,
  memoryPage: true as AssertCovered<MemoryPage, Schemas["MemoryPageResponse"]>,
  tokenUsage: true as AssertCovered<TokenUsage, Schemas["TokenUsageResponse"]>,
  messagePageShape: true as AssertCovered<MessagePage, Schemas["MessagePageResponse"]>,
  calendarEvent: true as AssertCovered<CalendarEvent, Schemas["CalendarEventResponse"]>,
  calendarApproval: true as AssertCovered<CalendarApproval, Schemas["CalendarApprovalResponse"]>,
};
