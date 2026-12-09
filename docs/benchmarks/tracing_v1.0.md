# 链路追踪说明（阶段5 S3）

> 版本：v1.0 · 2026-12-09
> 模块：`app/telemetry.py`
> 测试：`tests/test_telemetry.py`（11 项）

## 0. 定位：保留但不作为成果

**这段是本文档最重要的一节。**

OpenTelemetry 在本项目里**不是必要的**。判断依据：

- 应用是单进程、单用户、本机运行，只有一个服务
- 图只有 12 个节点，节点级耗时（`trace_events[].elapsed_ms`）已能回答"慢在哪"
- OTel 的核心价值是**跨服务串联**——本场景没有第二个服务

保留下来的唯一理由：为将来拆分为多进程 / 多服务时留一个扩展点。
为此做了两件事让代价可控：默认关闭、关闭时零开销（见 §1）。

**因此：**

- 简历中不列 OpenTelemetry 为技术栈
- 面试被问到时如实回答「主动实践，当前场景无收益，关闭态零开销」
- 若将来确实不需要，删除 `app/telemetry.py` 不影响任何业务逻辑

> 这条判断本身是可展示的工程能力：能区分"技术价值"和"当前场景的需求"。

---

## 1. 设计约束

| 约束 | 实现方式 |
|---|---|
| **默认关闭** | 未启用时 `_tracer = None`，`span()` 直接 yield，不初始化 exporter |
| **不替代 trace_events** | 两者职责分离，通过 `trace_id` 关联 |
| **属性必须脱敏** | 所有字符串属性过 `redact_sensitive` |
| **异常必须记录** | `record_exception` + `error.type`，然后原样抛出 |

## 2. 与 `trace_events` 的分工

| | `trace_events` | OTel Span |
|---|---|---|
| 服务对象 | 终端用户（审批页、执行轨迹页） | 开发者 / SRE |
| 内容 | 业务语义（分类原因、命中记忆、审批决定） | 技术时序（起止、耗时、错误码） |
| 存储 | SQLite `state_json` | OTLP → Jaeger/Tempo |
| 关联 | 每条事件带 `trace_id`（启用时） | 每个 span 携带同一 `trace_id` |

**注意**：节点 span 之间是兄弟关系而非父子，因此各自有独立 `trace_id`。需要把整次运行串起来时，应在 service 层的 `mail.run` span 上取。

## 3. Span 结构

实测一次 DRAFT 流程产生的 span（顺序即产生顺序）：

```text
mail.run                          [mail.thread_id, mail.account_id, mail.phase=triage]
├── mail.node.parse_email
├── mail.node.triage_email
├── mail.node.extract_tasks
├── mail.node.plan_actions
├── mail.node.retrieve_memory
├── mail.node.apply_memory_rules
├── mail.node.assess_priority
├── mail.node.suggest_calendar
├── mail.node.draft_reply
│   └── model.draft               [model.provider, tokens.prompt, tokens.completion]
├── mail.node.review_action       ← 在 interrupt 处结束
└── （resume 后）mail.run         [mail.phase=execute]
```

**节点 span 数量随路径变化**（实测）：

| 路径 | 节点 span | 含 model.draft |
|---|---:|---|
| DRAFT | 10 | 是 |
| ESCALATE | 8 | 否 |
| IGNORE / NOTIFY | 6 | 否 |

## 4. 审批等待的分离

这是延迟数据可信的前提：

- `mail.run`（`phase=triage`）在 `review_action` 前结束
- `resume` 后开启新的 `mail.run`（`phase=execute`）
- 两者通过同一 `trace_id` 关联，但**人工等待时间不计入任何 span**

若把整段包成一个 span，duration 会包含人工审批时间，所有延迟指标就作废了。

## 5. 验证结果

| 验收条件 | 结果 |
|---|---|
| 关闭时不产生网络连接 | ✅ socket 监听确认，唯一连接为 TestClient 内部 |
| 关闭时 `trace_events` 无 `trace_id` | ✅ 不污染既有契约快照 |
| 关闭时异常不被吞掉 | ✅ `pytest.raises` 捕获正常 |
| 启用后产生命名 span 且属性正确 | ✅ |
| 嵌套 span 共享 trace_id | ✅ |
| 属性脱敏 | ✅ `user@example.com` → `***@***` |
| 异常记录到 span 并向上抛 | ✅ `error.type` + ERROR 状态 |
| DRAFT 路径 10 个节点 span | ✅ |
| IGNORE 路径无 model span | ✅ |
| DRAFT 路径有 model.draft span | ✅ |
| OTLP 实际导出 | ✅ 本地监听收到 82 字节 |

## 6. 启用方式

```powershell
# 1. 启动 Jaeger
docker compose up -d jaeger

# 2. .env 中开启
MEMFLOW_OTEL_ENABLED=true
MEMFLOW_OTEL_ENDPOINT=http://127.0.0.1:4317

# 3. 重启后端，访问 Jaeger UI
# http://localhost:16686
```

## 7. 已知局限

1. **未接 FastAPI/httpx 自动埋点。** 当前只埋了图节点与模型调用，HTTP 层没有 `opentelemetry-instrumentation-fastapi`。原因是自动埋点会增加关闭状态下的启动依赖，先保持最小集。
2. **未测开启态的性能回归。** 计划要求"开启与关闭 p95 差异 < 5%"，但这一项需要连 Jaeger 才能测准，Docker 未运行时未验证。
3. **BatchSpanProcessor 的导出延迟。** 进程退出时若未 `force_flush`，最后一批 span 可能丢失。生产环境应注册 shutdown hook。
