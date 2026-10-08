import { useState } from "react";
import type { CalendarApproval, CalendarEvent } from "../types";
import Badge from "../components/Badge";

function toLocalDateTime(value: string) {
  const date = new Date(value);
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const calendarDateFormatter = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

function calendarDateKey(value: string | Date) {
  const parts = calendarDateFormatter.formatToParts(new Date(value));
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

function eventsOverlap(first: CalendarEvent, second: CalendarEvent) {
  return new Date(first.start_at) < new Date(second.end_at)
    && new Date(first.end_at) > new Date(second.start_at);
}

function eventConflicts(
  event: CalendarEvent,
  events: CalendarEvent[],
  excludedEventId?: string | null,
) {
  return events.filter((item) =>
    item.event_id !== excludedEventId && eventsOverlap(event, item)
  );
}

function calendarTimeRange(event: CalendarEvent) {
  const formatTime = (value: string) => new Date(value).toLocaleTimeString(
    "zh-CN",
    { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Shanghai" },
  );
  const end = calendarDateKey(event.start_at) === calendarDateKey(event.end_at)
    ? formatTime(event.end_at)
    : new Date(event.end_at).toLocaleString(
      "zh-CN",
      { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Shanghai" },
    );
  return `${formatTime(event.start_at)}–${end}`;
}

function approvalConflicts(
  task: CalendarApproval,
  approvals: CalendarApproval[],
  events: CalendarEvent[],
) {
  if (task.action === "delete") return [];
  const approvedConflicts = eventConflicts(task.event, events, task.event_id);
  const pendingConflicts = approvals
    .filter((other) => other.task_id !== task.task_id && other.action !== "delete")
    .filter((other) => eventsOverlap(task.event, other.event));
  return [...approvedConflicts, ...pendingConflicts.map((item) => item.event)];
}

function SelectedCalendarEvent({ event, events }: { event: CalendarEvent; events: CalendarEvent[] }) {
  const conflicts = eventConflicts(event, events, event.event_id);
  return (
    <div
      className={conflicts.length > 0 ? "calendar-selected-event-conflict" : ""}
      key={event.event_id ?? event.start_at}
    >
      <span className="calendar-event-time">{calendarTimeRange(event)}</span>
      <div>
        <strong>
          {event.title}
          <Badge tone={conflicts.length > 0 ? "danger" : "success"}>
            {conflicts.length > 0 ? "已批准 · 有冲突" : "已批准"}
          </Badge>
        </strong>
        <p>{event.description || "暂无备注"}</p>
        {conflicts.length > 0 && (
          <small>与“{conflicts.map((item) => item.title).join("、")}”时间重叠</small>
        )}
      </div>
    </div>
  );
}

function SelectedCalendarApproval({
  task,
  approvals,
  events,
  actionName,
}: {
  task: CalendarApproval;
  approvals: CalendarApproval[];
  events: CalendarEvent[];
  actionName: string;
}) {
  const conflicts = approvalConflicts(task, approvals, events);
  return (
    <div
      className={conflicts.length > 0
        ? "calendar-selected-event-conflict"
        : "calendar-selected-event-pending"}
      key={task.task_id}
    >
      <span className="calendar-event-time">{calendarTimeRange(task.event)}</span>
      <div>
        <strong>
          {task.event.title}
          <Badge tone={conflicts.length > 0 ? "danger" : "warning"}>
            {conflicts.length > 0 ? "待审批 · 有冲突" : actionName}
          </Badge>
        </strong>
        <p>{task.event.description || "暂无备注"}</p>
        {conflicts.length > 0 && (
          <small>
            与“{conflicts.map((item) => item.title).join("、")}”时间重叠，请先修改时间。
          </small>
        )}
      </div>
    </div>
  );
}

function CalendarMonthView({ events, approvals }: { events: CalendarEvent[]; approvals: CalendarApproval[] }) {
  const now = new Date();
  const [monthCursor, setMonthCursor] = useState(
    () => new Date(now.getFullYear(), now.getMonth(), 1),
  );
  const [selectedDate, setSelectedDate] = useState(() => calendarDateKey(now));
  const year = monthCursor.getFullYear();
  const month = monthCursor.getMonth();
  const leadingDays = (new Date(year, month, 1).getDay() + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const cells: Array<number | null> = [
    ...Array.from({ length: leadingDays }, () => null),
    ...Array.from({ length: daysInMonth }, (_, index) => index + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);

  const dayKey = (day: number) =>
    `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  const eventsByDate = events.reduce<Record<string, CalendarEvent[]>>((grouped, event) => {
    const key = calendarDateKey(event.start_at);
    grouped[key] = [...(grouped[key] ?? []), event];
    return grouped;
  }, {});
  const approvalsByDate = approvals.reduce<Record<string, CalendarApproval[]>>((grouped, task) => {
    const key = calendarDateKey(task.event.start_at);
    grouped[key] = [...(grouped[key] ?? []), task];
    return grouped;
  }, {});
  const selectedEvents = eventsByDate[selectedDate] ?? [];
  const selectedApprovals = approvalsByDate[selectedDate] ?? [];
  const today = calendarDateKey(now);
  const actionNames = { create: "待创建", update: "待修改", delete: "待删除" };

  function moveMonth(offset: number) {
    const next = new Date(year, month + offset, 1);
    setMonthCursor(next);
    setSelectedDate(
      `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, "0")}-01`,
    );
  }

  function returnToday() {
    setMonthCursor(new Date(now.getFullYear(), now.getMonth(), 1));
    setSelectedDate(today);
  }

  return <article className="panel calendar-month-panel">
    <div className="calendar-toolbar">
      <div><h2>{year} 年 {month + 1} 月</h2><p>蓝色为已批准日程，橙色为待审批建议，红色表示时间冲突。</p></div>
      <div className="calendar-navigation">
        <button className="secondary" onClick={() => moveMonth(-1)}>上个月</button>
        <button className="secondary" onClick={returnToday}>今天</button>
        <button className="secondary" onClick={() => moveMonth(1)}>下个月</button>
      </div>
    </div>
    <div className="calendar-legend"><span><i className="approved" />已批准</span><span><i className="pending" />待审批</span><span><i className="conflict" />待审批冲突</span></div>
    <div className="calendar-weekdays" aria-hidden="true">
      {["一", "二", "三", "四", "五", "六", "日"].map((weekday) => <span key={weekday}>周{weekday}</span>)}
    </div>
    <div className="calendar-month-grid">
      {cells.map((day, index) => {
        if (day === null) return <div className="calendar-day calendar-day-empty" key={`empty-${index}`} />;
        const key = dayKey(day);
        const dayEvents = eventsByDate[key] ?? [];
        const dayApprovals = approvalsByDate[key] ?? [];
        const approvedConflict = dayEvents.some((event) => eventConflicts(event, events, event.event_id).length > 0);
        const pendingConflict = dayApprovals.some((task) => approvalConflicts(task, approvals, events).length > 0);
        return <button
          className={`calendar-day ${key === selectedDate ? "calendar-day-selected" : ""} ${key === today ? "calendar-day-today" : ""} ${approvedConflict ? "calendar-day-conflict" : ""} ${pendingConflict ? "calendar-day-pending-conflict" : ""}`}
          key={key}
          onClick={() => setSelectedDate(key)}
          aria-label={`${key}，${dayEvents.length} 项已批准，${dayApprovals.length} 项待审批${approvedConflict || pendingConflict ? "，存在冲突" : ""}`}
        >
          <span className="calendar-day-number">{day}</span>
          <span className="calendar-day-markers">
            {dayEvents.slice(0, 1).map((event) => <span className="calendar-day-event-label" key={event.event_id ?? `${event.title}-${event.start_at}`}>{event.title}</span>)}
            {dayApprovals.slice(0, 1).map((task) => <span className={`calendar-day-event-label calendar-day-pending-label ${approvalConflicts(task, approvals, events).length > 0 ? "calendar-day-pending-label-conflict" : ""}`} key={task.task_id}>{actionNames[task.action]}：{task.event.title}</span>)}
            {dayEvents.length + dayApprovals.length > 2 && <span className="calendar-day-more">还有 {dayEvents.length + dayApprovals.length - 2} 项</span>}
          </span>
        </button>;
      })}
    </div>
    <div className="calendar-selected-day">
      <div className="section-heading"><div><h3>{selectedDate} 的安排</h3><p>{selectedEvents.length} 项已批准 · {selectedApprovals.length} 项待审批</p></div></div>
      {selectedEvents.length === 0 && selectedApprovals.length === 0 && <div className="empty compact-empty">当天没有安排或建议</div>}
      <div className="calendar-selected-events">
        {selectedEvents.map((event) => (
          <SelectedCalendarEvent event={event} events={events} key={event.event_id ?? event.start_at} />
        ))}
        {selectedApprovals.map((task) => (
          <SelectedCalendarApproval
            task={task}
            approvals={approvals}
            events={events}
            actionName={actionNames[task.action]}
            key={task.task_id}
          />
        ))}
      </div>
    </div>
  </article>;
}

type FreeSlot = { start_at: string; end_at: string };
type CalendarAction = "create" | "update" | "delete";
const calendarActionNames: Record<CalendarAction, string> = {
  create: "创建日程",
  update: "修改日程",
  delete: "删除日程",
};

function FreeSlotFinder({
  initialStart,
  onFind,
  onSelect,
}: {
  initialStart: Date;
  onFind: (start: string, end: string, durationMinutes: number) => Promise<FreeSlot[]>;
  onSelect: (slot: FreeSlot) => void;
}) {
  const [windowStart, setWindowStart] = useState(toLocalDateTime(initialStart.toISOString()));
  const [windowEnd, setWindowEnd] = useState(
    toLocalDateTime(new Date(initialStart.getTime() + 8 * 3600000).toISOString()),
  );
  const [durationMinutes, setDurationMinutes] = useState(60);
  const [freeSlots, setFreeSlots] = useState<FreeSlot[]>([]);
  const [searched, setSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function find() {
    setLoading(true);
    setError("");
    setSearched(false);
    try {
      setFreeSlots(await onFind(
        new Date(windowStart).toISOString(),
        new Date(windowEnd).toISOString(),
        durationMinutes,
      ));
      setSearched(true);
    } catch (reason) {
      setFreeSlots([]);
      setError(reason instanceof Error ? reason.message : "空闲时段查询失败");
    } finally {
      setLoading(false);
    }
  }

  const invalid = !windowStart || !windowEnd || windowEnd <= windowStart
    || durationMinutes < 15 || durationMinutes > 480;
  return (
    <article className="panel">
      <div className="section-heading">
        <div>
          <h2>查找空闲时段</h2>
          <p>查询已批准日程之间可安排的时间；选中时段会填入新建申请。</p>
        </div>
      </div>
      <div className="calendar-time-grid">
        <label>
          查询开始
          <input
            data-testid="free-slot-start"
            type="datetime-local"
            value={windowStart}
            onChange={(event) => setWindowStart(event.target.value)}
          />
        </label>
        <label>
          查询结束
          <input
            data-testid="free-slot-end"
            type="datetime-local"
            value={windowEnd}
            onChange={(event) => setWindowEnd(event.target.value)}
          />
        </label>
      </div>
      <label>
        所需时长（分钟）
        <input
          data-testid="free-slot-duration"
          type="number"
          min={15}
          max={480}
          value={durationMinutes}
          onChange={(event) => setDurationMinutes(Number(event.target.value))}
        />
      </label>
      <div className="actions">
        <button
          data-testid="find-free-slots"
          className="secondary"
          disabled={loading || invalid}
          onClick={() => void find()}
        >
          {loading ? "正在查询…" : "查询空闲时段"}
        </button>
      </div>
      {error && <div className="alert" role="alert">{error}</div>}
      {searched && freeSlots.length === 0 && (
        <div aria-live="polite">这段时间内没有符合时长的空闲时段。</div>
      )}
      {searched && freeSlots.length > 0 && (
        <div aria-live="polite">
          <p>找到 {freeSlots.length} 个可用时段（每段空闲区间的最早时间）：</p>
          <div className="actions">
            {freeSlots.map((slot) => (
              <button
                data-testid="free-slot-option"
                className="secondary"
                key={slot.start_at}
                onClick={() => onSelect(slot)}
              >
                {new Date(slot.start_at).toLocaleString("zh-CN", { hour12: false })} 起 · 使用此时段
              </button>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}

function CalendarApprovalSection({
  approvals,
  busy,
  editedEvent,
  setEdits,
  onDecide,
}: {
  approvals: CalendarApproval[];
  busy: boolean;
  editedEvent: (task: CalendarApproval) => CalendarEvent;
  setEdits: React.Dispatch<React.SetStateAction<Record<string, CalendarEvent>>>;
  onDecide: (taskId: string, decision: "approve" | "reject", event?: CalendarEvent) => Promise<void>;
}) {
  if (approvals.length === 0) return null;
  return (
    <article className="panel">
      <div className="section-heading">
        <div><h2>待审批的日程操作</h2><p>邮件建议和手动操作都不会直接写入日历，请逐条确认。</p></div>
        <Badge tone="warning">{approvals.length} 项</Badge>
      </div>
      <div className="calendar-approval-list">
        {approvals.map((task) => {
          const event = editedEvent(task);
          const editable = task.action !== "delete";
          const update = (change: Partial<CalendarEvent>) => setEdits((current) => ({
            ...current,
            [task.task_id]: { ...event, ...change },
          }));
          return (
            <div className="calendar-approval" key={task.task_id}>
              <div className="calendar-approval-title">
                <Badge tone="warning">{calendarActionNames[task.action]}</Badge>
                {task.source_thread_id && <span>来自邮件处理</span>}
              </div>
              {editable ? (
                <>
                  <label>标题<input value={event.title} onChange={(change) => update({ title: change.target.value })} /></label>
                  <div className="calendar-time-grid">
                    <label>开始时间<input type="datetime-local" value={toLocalDateTime(event.start_at)} onChange={(change) => update({ start_at: new Date(change.target.value).toISOString() })} /></label>
                    <label>结束时间<input type="datetime-local" value={toLocalDateTime(event.end_at)} onChange={(change) => update({ end_at: new Date(change.target.value).toISOString() })} /></label>
                  </div>
                </>
              ) : (
                <div className="calendar-delete-preview">
                  <strong>{event.title}</strong>
                  <span>{new Date(event.start_at).toLocaleString("zh-CN", { hour12: false })}</span>
                </div>
              )}
              <div className="actions">
                <button className="secondary danger" disabled={busy} onClick={() => void onDecide(task.task_id, "reject")}>拒绝</button>
                <button className="primary" disabled={busy || !event.title.trim()} onClick={() => void onDecide(task.task_id, "approve", editable ? event : undefined)}>
                  批准{calendarActionNames[task.action]}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </article>
  );
}

function CalendarCreateForm({
  title,
  setTitle,
  startAt,
  setStartAt,
  endAt,
  setEndAt,
  description,
  setDescription,
  busy,
  onPropose,
}: {
  title: string;
  setTitle: (value: string) => void;
  startAt: string;
  setStartAt: (value: string) => void;
  endAt: string;
  setEndAt: (value: string) => void;
  description: string;
  setDescription: (value: string) => void;
  busy: boolean;
  onPropose: (action: CalendarAction, event?: CalendarEvent, eventId?: string) => Promise<void>;
}) {
  async function submit() {
    await onPropose("create", {
      title: title.trim(),
      start_at: new Date(startAt).toISOString(),
      end_at: new Date(endAt).toISOString(),
      timezone: "Asia/Shanghai",
      attendees: [],
      description,
    });
    setTitle("");
    setDescription("");
  }
  return (
    <article className="panel">
      <div className="section-heading">
        <div><h2>新建日程申请</h2><p>提交后先进入上方审批区，批准后才会真正创建。</p></div>
        <Badge tone="info">MockCalendar</Badge>
      </div>
      <label>日程标题<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="例如：项目周会" /></label>
      <div className="calendar-time-grid">
        <label>开始时间<input data-testid="new-event-start" type="datetime-local" value={startAt} onChange={(event) => setStartAt(event.target.value)} /></label>
        <label>结束时间<input data-testid="new-event-end" type="datetime-local" value={endAt} onChange={(event) => setEndAt(event.target.value)} /></label>
      </div>
      <label>备注（可选）<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
      <div className="actions"><button className="primary" disabled={busy || !title.trim() || !startAt || !endAt} onClick={() => void submit()}>提交创建申请</button></div>
    </article>
  );
}

function CalendarEventsSection({
  events,
  busy,
  onPropose,
}: {
  events: CalendarEvent[];
  busy: boolean;
  onPropose: (action: CalendarAction, event?: CalendarEvent, eventId?: string) => Promise<void>;
}) {
  const [eventEdits, setEventEdits] = useState<Record<string, CalendarEvent>>({});
  const [editingEventId, setEditingEventId] = useState("");
  return (
    <article className="panel">
      <div className="section-heading">
        <div><h2>已批准的日程</h2><p>当前由本地 MockCalendar 执行，后续可替换为飞书日历。</p></div>
        <Badge tone="success">{events.length} 项</Badge>
      </div>
      {events.length === 0 ? <div className="empty compact-empty">还没有已创建的日程</div> : (
        <div className="calendar-event-grid">
          {events.map((event) => {
            const eventId = event.event_id ?? "";
            const editing = editingEventId === eventId;
            const draft = eventEdits[eventId] ?? event;
            const update = (change: Partial<CalendarEvent>) => setEventEdits((current) => ({
              ...current,
              [eventId]: { ...draft, ...change },
            }));
            return (
              <div className={`calendar-event ${editing ? "calendar-event-editing" : ""}`} key={eventId}>
                {editing ? (
                  <div className="calendar-event-editor">
                    <label>标题<input value={draft.title} onChange={(change) => update({ title: change.target.value })} /></label>
                    <label>开始<input type="datetime-local" value={toLocalDateTime(draft.start_at)} onChange={(change) => update({ start_at: new Date(change.target.value).toISOString() })} /></label>
                    <label>结束<input type="datetime-local" value={toLocalDateTime(draft.end_at)} onChange={(change) => update({ end_at: new Date(change.target.value).toISOString() })} /></label>
                  </div>
                ) : (
                  <div>
                    <strong>{event.title}</strong>
                    <span>{new Date(event.start_at).toLocaleString("zh-CN", { hour12: false })}</span>
                    <span>至 {new Date(event.end_at).toLocaleString("zh-CN", { hour12: false })}</span>
                  </div>
                )}
                <div className="calendar-event-actions">
                  {editing ? (
                    <>
                      <button className="secondary" disabled={busy} onClick={() => setEditingEventId("")}>取消</button>
                      <button className="primary" disabled={busy || !draft.title.trim()} onClick={async () => { await onPropose("update", draft, eventId); setEditingEventId(""); }}>提交修改申请</button>
                    </>
                  ) : (
                    <>
                      <button className="secondary" disabled={busy} onClick={() => { setEventEdits((current) => ({ ...current, [eventId]: event })); setEditingEventId(eventId); }}>修改</button>
                      <button className="secondary danger" disabled={busy} onClick={() => void onPropose("delete", undefined, eventId)}>申请删除</button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </article>
  );
}

export default function CalendarPanel({
  approvals,
  events,
  busy,
  onFindFreeSlots,
  onPropose,
  onDecide,
}: {
  approvals: CalendarApproval[];
  events: CalendarEvent[];
  busy: boolean;
  onFindFreeSlots: (start: string, end: string, durationMinutes: number) => Promise<Array<{ start_at: string; end_at: string }>>;
  onPropose: (action: "create" | "update" | "delete", event?: CalendarEvent, eventId?: string) => Promise<void>;
  onDecide: (taskId: string, decision: "approve" | "reject", event?: CalendarEvent) => Promise<void>;
}) {
  const initialStart = new Date(Date.now() + 3600000);
  initialStart.setMinutes(0, 0, 0);
  const [title, setTitle] = useState("");
  const [startAt, setStartAt] = useState(toLocalDateTime(initialStart.toISOString()));
  const [endAt, setEndAt] = useState(toLocalDateTime(new Date(initialStart.getTime() + 3600000).toISOString()));
  const [description, setDescription] = useState("");
  const [edits, setEdits] = useState<Record<string, CalendarEvent>>({});

  function editedEvent(task: CalendarApproval) {
    return edits[task.task_id] ?? task.event;
  }

  const displayedApprovals = approvals.map((task) => ({ ...task, event: editedEvent(task) }));
  const approvalHasConflict = displayedApprovals.some((task) =>
    approvalConflicts(task, displayedApprovals, events).length > 0
  );

  return (
    <section className="calendar-page-layout">
      <div className="calendar-main-column">
        <CalendarMonthView events={events} approvals={displayedApprovals} />
        <CalendarEventsSection events={events} busy={busy} onPropose={onPropose} />
      </div>
      <aside className="calendar-side-column">
        {approvalHasConflict && (
          <div className="alert calendar-conflict-warning">
            待审批日程与现有安排时间重叠。请先修改时间；后端也会阻止冲突日程写入。
          </div>
        )}
        <CalendarApprovalSection
          approvals={approvals}
          busy={busy}
          editedEvent={editedEvent}
          setEdits={setEdits}
          onDecide={onDecide}
        />
        <FreeSlotFinder
          initialStart={initialStart}
          onFind={onFindFreeSlots}
          onSelect={(slot) => {
            setStartAt(toLocalDateTime(slot.start_at));
            setEndAt(toLocalDateTime(slot.end_at));
          }}
        />
        <CalendarCreateForm
          title={title}
          setTitle={setTitle}
          startAt={startAt}
          setStartAt={setStartAt}
          endAt={endAt}
          setEndAt={setEndAt}
          description={description}
          setDescription={setDescription}
          busy={busy}
          onPropose={onPropose}
        />
      </aside>
    </section>
  );
}
