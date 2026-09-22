import type { AgentRun } from "../types";
import Badge from "../components/Badge";

export default function TracePanel({
  runs,
  selectedRunId,
  selectedRun,
  onSelect,
}: {
  runs: AgentRun[];
  selectedRunId: string;
  selectedRun?: AgentRun;
  onSelect: (threadId: string) => void;
}) {
  return <section className="panel">
    <div className="section-heading"><div><h2>执行轨迹</h2><p>只展示结构化节点结果，不展示模型隐藏思维链。</p></div><select value={selectedRunId} onChange={(event) => onSelect(event.target.value)}>{runs.map((run) => <option key={run.thread_id} value={run.thread_id}>{run.thread_id}</option>)}</select></div>
    {!selectedRun ? <div className="empty">尚无运行记录</div> : <>
      <div className="summary-row"><Badge tone="info">{selectedRun.classification ?? "—"}</Badge><Badge tone={selectedRun.risk_level === "high" ? "danger" : "warning"}>{selectedRun.risk_level ?? "—"}</Badge><Badge tone={selectedRun.status === "completed" ? "success" : "warning"}>{selectedRun.status}</Badge></div>
      <div className="timeline">{(selectedRun.state.trace_events ?? []).map((event, index) => <div className="timeline-item" key={event.node + "-" + index}><span>{index + 1}</span><div><strong>{event.node}</strong><small>{event.status}</small></div></div>)}</div>
      <details><summary>完整结构化状态</summary><pre>{JSON.stringify(selectedRun.state, null, 2)}</pre></details>
    </>}
  </section>;
}