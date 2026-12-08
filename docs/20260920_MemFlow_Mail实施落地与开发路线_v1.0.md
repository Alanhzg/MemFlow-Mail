# **MemFlow Mail——基于 LangGraph 的分层记忆与人机协同邮件智能体**

> 文档版本：v1.0  
> 编制日期：2026-09-20  
> 用途：作为 Codex 开发、测试、迭代和项目验收的统一实施基线

---

## **1. 项目定位**

### **1.1 一句话定义**

MemFlow Mail 是一个基于 LangGraph 构建的个人邮件智能体。系统能够接入不同邮箱，自动完成邮件读取、分类、回复草拟和日程建议，并通过分层记忆持续学习用户偏好；发送邮件、创建日程等敏感操作必须经过 Human-in-the-Loop（HITL，人在回路中）审批。

### **1.2 项目目标**

项目最终需要证明以下能力：

1. 能够接入真实邮箱并稳定解析邮件。
2. 能够用 LangGraph 编排有状态、可暂停、可恢复的邮件处理流程。
3. 能够区分并管理会话、语义、情景和程序性记忆。
4. 能够根据用户的接受、修改和拒绝行为更新长期偏好。
5. 能够在执行敏感操作前触发 HITL 审批。
6. 能够展示邮件处理轨迹、记忆引用和工具调用结果。
7. 能够通过测试集评估分类效果、记忆召回、人工修改率和执行延迟。

### **1.3 简历项目名称**

推荐名称：

> **MemFlow Mail——基于 LangGraph 的分层记忆与人机协同邮件智能体**

英文名称：

> **MemFlow Mail: A Hierarchical-Memory Email Agent with LangGraph**

### **1.4 项目边界**

第一阶段不追求开发一个完整的 QQ 邮箱或 Gmail 替代品。系统只负责智能处理链路，不负责实现复杂的邮件客户端能力。

项目负责：

- 邮箱账户绑定和连接测试；
- 邮件同步、解析和去重；
- 邮件分类和风险判断；
- 回复草稿生成；
- 日历查询和日程建议；
- HITL 审批；
- 分层记忆写入、检索、更新和删除；
- 执行轨迹和评测。

第一阶段暂不负责：

- 完整复刻邮箱文件夹、联系人和反垃圾系统；
- 自动发送所有邮件；
- 大规模多租户部署；
- 百万级记忆检索；
- 多智能体协同；
- 复杂图数据库和知识图谱。

---

## **2. 用户使用流程**

### **2.1 最终用户流程**

1. 用户注册并登录 MemFlow Mail。
2. 用户选择邮箱类型并绑定邮箱。
3. 系统测试 IMAP/SMTP 或 OAuth 连接。
4. 后台同步未读邮件。
5. LangGraph 对邮件执行分类和风险判断。
6. 无须处理的邮件被标记为忽略或仅通知。
7. 需要回复的邮件进入草稿生成流程。
8. 系统检索用户偏好和相似历史案例。
9. Agent 生成带有记忆引用的回复草稿。
10. 发送邮件或创建日程前触发 HITL。
11. 用户接受、编辑、拒绝或补充反馈。
12. LangGraph 从检查点恢复执行。
13. 系统记录结果并从用户反馈中更新记忆。

### **2.2 邮件处置类型**

| 类型 | 含义 | 是否进入审批 |
|---|---|---:|
| `IGNORE` | 广告、低价值通知、无须处理 | 否 |
| `NOTIFY` | 重要但无须直接回复 | 可配置 |
| `DRAFT` | 生成回复草稿 | 是 |
| `AUTO_REPLY` | 白名单低风险自动回复 | 完善版开放 |
| `ESCALATE` | 高风险、信息不足或无法处理 | 是，转人工 |

单机 MVP 只实现 `IGNORE`、`NOTIFY`、`DRAFT` 和 `ESCALATE`，不开放真正的自动发送。

---

## **3. 分阶段总体路线**

| 阶段 | 目标 | 主要技术 | 完成标志 |
|---|---|---|---|
| 阶段0 | 建立可运行骨架 | Python、LangGraph、Mock | 一条模拟邮件走完整张图 |
| 阶段1 | 单机 MVP | SQLite、Streamlit、Mock邮箱 | 分类、草稿、审批、恢复、记忆闭环 |
| 阶段2 | 接入真实国内邮箱 | IMAP、SMTP、QQ/网易 | 可以安全读取真实邮件并经审批发送 |
| 阶段3 | 分层长期记忆 | SQLite/FTS或轻量向量库 | 语义、情景、程序性记忆可解释召回 |
| 阶段4 | 日历与完整前端 | 飞书日历、FastAPI、React/Vue | 邮件工作台、审批中心、日程操作 |
| 阶段5 | 工程化完善 | PostgreSQL、pgvector、Docker | 多账户、持久化、可观测、自动测试 |
| 阶段6 | 评测与简历交付 | Pytest、评测集、报告 | 有指标、有演示、有README和架构图 |

开发原则：只有当前阶段验收通过，才能进入下一阶段。Codex 不得在阶段1提前引入 Kafka、Neo4j、Kubernetes、Celery 等非必要组件。

---

## **4. 阶段0：最小可运行骨架**

### **4.1 目标**

不连接真实邮箱、不开发前端，只用一条模拟邮件验证 LangGraph 主流程。

### **4.2 最小节点**

```text
START
  → parse_email
  → triage_email
  → retrieve_memory
  → draft_reply
  → review_action
  → execute_mock_action
  → update_memory
  → END
```

### **4.3 最小状态定义**

```python
class MailAgentState(TypedDict, total=False):
    user_id: str
    account_id: str
    thread_id: str
    email: dict
    classification: str
    risk_level: str
    retrieved_memories: list[dict]
    draft: str
    approval: dict
    execution_result: dict
    trace_events: list[dict]
```

### **4.4 验收条件**

- `python -m app.demo`可以运行；
- 模拟邮件能够被分类；
- `DRAFT`邮件能够生成草稿；
- `review_action`能够暂停；
-传入模拟审批结果后能够恢复；
-流程结束后状态中包含完整轨迹。

---

## **5. 阶段1：Windows单机MVP**

### **5.1 推荐技术栈**

| 模块 | 技术选择 |
|---|---|
| 编程语言 | Python 3.11+ |
| Agent编排 | LangGraph |
| 模型接口 | LangChain或模型官方SDK |
| 数据库 | SQLite |
| 状态检查点 | SQLite Checkpointer或兼容持久化实现 |
| 前端 | Streamlit |
| 配置 | Pydantic Settings＋`.env` |
| 测试 | Pytest |
| 邮箱 | Mock Provider |
| 日历 | Mock Calendar Provider |

### **5.2 MVP页面**

1. **模拟收件箱**：展示内置测试邮件。
2. **邮件详情**：展示原文、分类结果、风险等级和草稿。
3. **审批中心**：接受、编辑、拒绝、提供反馈。
4. **记忆页面**：展示当前用户记忆及来源。
5. **执行轨迹**：展示节点、时间、工具结果和错误。

### **5.3 HITL闭环**

`review_action`节点调用`interrupt()`，并输出结构化审批请求：

```json
{
  "action": "send_email",
  "risk_level": "medium",
  "reason_codes": ["NEW_RECIPIENT", "SEND_EXTERNAL_MESSAGE"],
  "payload": {
    "to": "teacher@example.com",
    "subject": "Re: 项目进度",
    "body": "老师您好……"
  },
  "used_memories": ["mem_001", "mem_014"]
}
```

Streamlit读取待审批任务，提交结果后使用相同`thread_id`恢复图执行。

### **5.4 MVP验收条件**

- 页面能够选择一封模拟邮件并启动处理；
- Agent能够输出四种处置类型之一；
- 回复草稿可在页面编辑；
-批准后执行模拟发送，拒绝后不会执行；
-用户修改结果能够形成一条候选偏好记忆；
-重启应用后SQLite中的任务和记忆仍存在；
-至少包含15个Pytest测试；
-敏感信息不会写入日志。

---

## **6. 阶段2：真实邮箱接入**

### **6.1 统一邮箱接口**

```python
class MailProvider(Protocol):
    def test_connection(self) -> ConnectionResult: ...
    def fetch_messages(self, cursor: str | None) -> FetchResult: ...
    def get_message(self, external_id: str) -> MailMessage: ...
    def mark_as_read(self, external_id: str) -> None: ...
    def create_draft(self, reply: MailReply) -> str: ...
    def send_reply(self, reply: MailReply) -> SendResult: ...
```

### **6.2 Provider实现顺序**

1. `MockMailProvider`
2. `ImapSmtpMailProvider`
3. QQ邮箱配置
4. 网易163/126配置
5. `GmailProvider`
6. Outlook Provider（可选）

QQ、网易共享`ImapSmtpMailProvider`，仅服务器配置不同。

### **6.3 邮箱配置示例**

```yaml
providers:
  qq:
    imap_host: imap.qq.com
    imap_port: 993
    smtp_host: smtp.qq.com
    smtp_port: 465
    ssl: true
  netease_163:
    imap_host: imap.163.com
    imap_port: 993
    smtp_host: smtp.163.com
    smtp_port: 465
    ssl: true
```

具体端口和认证要求在实现时必须再次以邮箱服务商当前官方帮助为准。

### **6.4 邮件解析要求**

必须处理：

- `Message-ID`；
- `In-Reply-To`；
- `References`；
-发件人、收件人、抄送；
-纯文本正文；
-HTML正文清洗；
-常见中文编码；
-附件元数据；
-同一邮件去重；
-邮件线程关联。

第一版只解析附件名称、类型和大小，不自动下载或读取附件内容。

### **6.5 安全要求**

- QQ/网易只接收客户端授权码，不接收登录密码；
-授权信息必须加密保存；
-`.env`和密钥文件必须加入`.gitignore`；
-日志必须对邮箱地址和Token脱敏；
-发送动作默认全部经过HITL；
-连接测试不得发送真实邮件；
-提供解绑账户和删除凭据能力。

### **6.6 验收条件**

-至少成功接入QQ或网易中的一种；
-可以增量获取未读邮件；
-同一封邮件不会重复入库；
-能够正确解析中文主题和正文；
-审批前不发生真实发送；
-批准后能够回复到原邮件线程；
-断网或认证失败时记录可理解的错误状态。

---

## **7. 阶段3：四层记忆系统**

### **7.1 记忆分层**

| 层级 | 保存内容 | 生命周期 | 示例 |
|---|---|---|---|
| 会话记忆 | 当前邮件线程和执行状态 | 单任务/单线程 | 当前邮件、草稿、工具结果 |
| 语义记忆 | 用户事实和稳定偏好 | 长期 | 偏好简短正式的回复 |
| 情景记忆 | 历史处理案例 | 长期，可衰减 | 上次拒绝某联系人会议邀请 |
| 程序性记忆 | 规则、策略和版本化Prompt | 长期，需审计 | 涉及付款必须人工确认 |

### **7.2 用户级与邮箱级隔离**

```text
用户级：users/{user_id}/global_preferences
邮箱级：users/{user_id}/accounts/{account_id}/preferences
情景级：users/{user_id}/accounts/{account_id}/episodes
规则级：users/{user_id}/policies
```

用户级记忆可跨邮箱复用；邮箱级记忆不得默认跨账户混用。

### **7.3 记忆记录字段**

```text
memory_id
user_id
account_id（可空）
memory_type
content
structured_value
source_type
source_id
confidence
importance
valid_from
valid_to
status
version
created_at
updated_at
```

### **7.4 记忆写入原则**

-用户明确表达的偏好优先级最高；
-单次修改只生成候选记忆，不立即提升为稳定偏好；
-重复出现的相同修改可提高置信度；
-相互冲突的记忆保留版本和生效时间，不直接静默覆盖；
-每条记忆必须保存来源；
-用户可以查看、编辑、停用和删除记忆。

### **7.5 记忆检索**

单机版先使用：

-结构化条件过滤；
-SQLite FTS全文搜索；
-时间、联系人和邮件类型加权；
-少量数据时可用内存余弦相似度。

完善版再迁移到PostgreSQL＋pgvector。第一版不强制引入独立向量数据库。

### **7.6 记忆证据绑定**

每次分类或草稿必须记录所使用的记忆：

```json
{
  "memory_id": "mem_102",
  "memory_type": "semantic",
  "content": "用户回复内部同事时偏好简短直接",
  "score": 0.87,
  "source_id": "approval_009"
}
```

前端只展示结构化依据、引用记忆和工具结果，不展示模型隐藏思维链。

### **7.7 验收条件**

-四类记忆具有不同的数据结构或明确类型；
-能够检索联系人相关的历史案例；
-用户修改草稿后能够形成候选偏好；
-重复反馈能够更新置信度；
-用户能够删除记忆；
-草稿页面能够显示使用过的记忆及来源。

---

## **8. 阶段4：日历和产品前端**

### **8.1 日历接口**

国内优先选择飞书日历开放接口，后续可扩展钉钉或企业微信。

统一接口：

```python
class CalendarProvider(Protocol):
    def list_events(self, start, end): ...
    def find_free_slots(self, start, end, duration_minutes): ...
    def create_event(self, event): ...
    def update_event(self, event_id, event): ...
    def delete_event(self, event_id): ...
```

所有`create/update/delete`操作必须经过HITL；只读查询可自动执行。

### **8.2 前端升级路线**

MVP使用Streamlit；功能稳定后再升级为：

```text
React或Vue前端
      ↓ REST/WebSocket
FastAPI后端
      ↓
LangGraph运行时
```

### **8.3 最终页面**

1. 注册与登录；
2. 邮箱账户绑定；
3. 多邮箱统一收件箱；
4. 邮件详情和Agent处置结果；
5. HITL审批中心；
6. 日程建议与审批；
7. 记忆管理；
8. 执行历史；
9. 用户偏好与安全策略；
10. 评测面板。

### **8.4 前端可观测内容**

用户可查看：

-邮件处理到哪个步骤；
-最终分类和风险等级；
-调用了哪些外部工具；
-使用了哪些记忆；
-为何需要人工审批；
-用户最终进行了何种修改；
-邮件或日程是否执行成功。

开发者级Prompt、原始模型响应、异常堆栈和Token统计放在开发观测界面，不直接暴露给普通用户。

---

## **9. 推荐系统架构**

```text
Web UI / Streamlit
    │
FastAPI Application
    ├── Auth Service
    ├── Mail Account Service
    ├── Approval Service
    ├── Memory Service
    └── Trace Service
            │
      LangGraph Orchestrator
      ├── Parse Node
      ├── Triage Node
      ├── Risk Judge Node
      ├── Memory Retrieval Node
      ├── Draft Node
      ├── Calendar Node
      ├── HITL Review Node
      ├── Action Node
      └── Memory Update Node
            │
    Provider Adapter Layer
    ├── Mock Mail
    ├── IMAP/SMTP Mail
    ├── Gmail API
    ├── Mock Calendar
    └── Feishu Calendar
            │
    SQLite → PostgreSQL + pgvector
```

---

## **10. 推荐目录结构**

```text
memflow-mail/
├── README.md
├── pyproject.toml
├── .env.example
├── .gitignore
├── docker-compose.yml
├── configs/
│   ├── providers.yaml
│   └── policies.yaml
├── src/memflow_mail/
│   ├── main.py
│   ├── settings.py
│   ├── domain/
│   │   ├── mail_models.py
│   │   ├── memory_models.py
│   │   ├── approval_models.py
│   │   └── trace_models.py
│   ├── graph/
│   │   ├── state.py
│   │   ├── builder.py
│   │   ├── routing.py
│   │   └── nodes/
│   │       ├── parse_email.py
│   │       ├── triage_email.py
│   │       ├── judge_risk.py
│   │       ├── retrieve_memory.py
│   │       ├── draft_reply.py
│   │       ├── review_action.py
│   │       ├── execute_action.py
│   │       └── update_memory.py
│   ├── providers/
│   │   ├── mail/
│   │   │   ├── base.py
│   │   │   ├── mock.py
│   │   │   ├── imap_smtp.py
│   │   │   └── gmail.py
│   │   └── calendar/
│   │       ├── base.py
│   │       ├── mock.py
│   │       └── feishu.py
│   ├── memory/
│   │   ├── repository.py
│   │   ├── retrieval.py
│   │   ├── extraction.py
│   │   ├── conflict.py
│   │   └── policies.py
│   ├── services/
│   │   ├── mail_sync.py
│   │   ├── approval.py
│   │   ├── credential.py
│   │   └── trace.py
│   ├── persistence/
│   │   ├── database.py
│   │   ├── models.py
│   │   └── migrations/
│   ├── api/
│   │   ├── app.py
│   │   └── routes/
│   └── ui/
│       └── streamlit_app.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── graph/
│   └── fixtures/
├── evals/
│   ├── datasets/
│   ├── evaluators/
│   └── reports/
├── scripts/
│   ├── seed_demo_data.py
│   ├── run_sync.py
│   └── run_evaluation.py
└── docs/
    ├── architecture.md
    ├── memory_design.md
    ├── security.md
    └── demo.md
```

阶段0和阶段1不必一次创建全部空目录，应随功能逐步增加。

---

## **11. 核心数据表**

### **11.1 基础表**

- `users`：应用用户；
- `mail_accounts`：绑定的邮箱账户；
- `mail_sync_states`：邮箱同步游标；
- `email_messages`：解析后的邮件；
- `agent_runs`：一次Agent运行；
- `approval_tasks`：HITL任务；
- `memories`：长期记忆；
- `memory_usages`：某次运行引用的记忆；
- `trace_events`：结构化执行事件。

### **11.2 关键约束**

- `email_messages(provider, external_message_id)`必须唯一；
-每个`agent_run`必须绑定唯一`thread_id`；
-每个审批任务必须保存执行前payload；
-已执行的审批任务不能重复执行；
-记忆删除应采用状态标记并保留审计记录；
-凭据不得与普通业务表明文混存。

---

## **12. 测试与评测方案**

### **12.1 单元测试**

-邮件头和正文解析；
-Provider配置选择；
-分类结果Schema校验；
-风险规则；
-记忆写入和冲突处理；
-审批状态转换；
-敏感信息脱敏。

### **12.2 集成测试**

-模拟邮件到完整LangGraph流程；
-`interrupt()`暂停与恢复；
-应用重启后的检查点恢复；
-IMAP增量同步和去重；
-SMTP发送必须依赖已批准任务；
-数据库故障和认证失败处理。

### **12.3 评测数据集**

自行构建至少100封脱敏或合成邮件，覆盖：

-广告邮件；
-系统通知；
-会议邀请；
-老师/同事/客户邮件；
-付款、账号、合同等高风险邮件；
-信息不足和语义模糊邮件；
-同一联系人连续多轮邮件。

### **12.4 核心指标**

| 指标 | 说明 |
|---|---|
| 分类准确率/F1 | 邮件处置类型是否正确 |
| 高风险召回率 | 高风险邮件是否被拦截 |
| Recall@K | 相关记忆是否进入TopK |
| 人工修改率 | 草稿被用户修改的比例 |
| 审批拒绝率 | Agent建议被拒绝的比例 |
| p50/p95延迟 | 邮件处理端到端延迟 |
| 平均Token成本 | 每封邮件模型消耗 |
| 工具调用成功率 | 邮件和日历工具是否成功 |
| 恢复成功率 | HITL中断后能否正确恢复 |

人工修改率：

```text
人工修改率 = 被修改的草稿数量 / 生成的全部草稿数量
```

项目目标不是伪造“95%准确率”，而是保存可复现的数据集、模型版本、Prompt版本和评测结果。

---

## **13. 可参考的开源项目与资料**

### **13.1 LangChain官方邮件Agent**

1. **Executive AI Assistant**  
   https://github.com/langchain-ai/executive-ai-assistant  
   参考内容：Gmail、日历、邮件分流、反思记忆、定时同步、Agent Inbox。该仓库已归档，适合研究架构，不宜直接照搬依赖版本。

2. **Ambient Agent 101**  
   https://github.com/langchain-ai/ambient-agent-101  
   参考内容：Python、LangGraph邮件Agent、HITL、记忆、Gmail接入、测试与评测。建议作为最主要的代码参考。

3. **Agents From Scratch TypeScript**  
   https://github.com/langchain-ai/agents-from-scratch-ts  
   参考内容：TypeScript版状态图、HITL、持久化记忆和LangGraph Studio。项目使用Python时，只参考设计思想。

4. **Agent Inbox**  
   https://github.com/langchain-ai/agent-inbox  
   参考内容：HITL审批前端、`accept/edit/ignore/respond`交互Schema。单机MVP可先参考或接入，最终版建议开发自己的审批中心。

### **13.2 课程与记忆资料**

5. **Long-Term Agentic Memory with LangGraph**  
   https://www.deeplearning.ai/courses/long-term-agentic-memory-with-langgraph/  
   参考内容：语义、情景和程序性记忆；邮件助手逐步构建；热路径与后台更新。

6. **LangGraph官方文档**  
   https://docs.langchain.com/oss/python/langgraph/overview  
   参考内容：状态图、持久化、HITL、长期运行和恢复。

7. **LangChain官方文档**  
   https://docs.langchain.com/oss/python/langchain/overview  
   参考内容：模型、工具、Agent Harness和中间件。

8. **LangGraph Long Memory示例**  
   https://github.com/FareedKhan-dev/langgraph-long-memory  
   参考内容：短期和长期记忆的入门实现。属于个人教程，只作为辅助材料。

### **13.3 邮箱与日历资料**

9. **Python imaplib**  
   https://docs.python.org/3/library/imaplib.html

10. **Python smtplib**  
    https://docs.python.org/3/library/smtplib.html

11. **Python email包**  
    https://docs.python.org/3/library/email.html

12. **飞书开放平台**  
    https://open.feishu.cn/  
    参考内容：日历、日程、参与人和忙闲查询。

13. **钉钉开放平台**  
    https://open.dingtalk.com/

14. **企业微信开发者中心**  
    https://developer.work.weixin.qq.com/

15. **QQ邮箱帮助中心**  
    https://service.mail.qq.com/

16. **网易邮箱帮助中心**  
    https://help.mail.163.com/

---

## **14. Codex执行规则**

将本文档交给Codex开发时，附加以下约束：

1. 开始前先读取本文档并输出当前阶段、任务范围和验收条件。
2. 每次只实现一个可验证的小任务。
3. 修改前检查现有代码和测试，不覆盖用户已有改动。
4. 所有功能先写领域接口，再写具体Provider。
5. 邮件发送、日程创建和删除类操作必须通过审批服务。
6. 不得把真实密码、授权码、Token写入代码、日志或测试数据。
7. 每完成一个节点，增加对应单元测试。
8. 每完成一个阶段，执行全部测试并更新README。
9. 不得未经批准增加大型基础设施组件。
10. 对不确定的第三方API，以官方文档为准，不得猜测字段。
11. 单机MVP优先可运行、可测试、可解释，不追求一次性完成最终架构。
12. 所有模型输出必须经过Pydantic或等价Schema校验。
13. 所有外部操作必须设计幂等键，防止恢复时重复发送。
14. 前端展示结构化依据，不展示模型隐藏思维链。

### **14.1 给Codex的第一条任务提示词**

```text
请先完整阅读《20260920_MemFlow_Mail实施落地与开发路线_v1.0.md》并将其作为项目基线。

当前只执行“阶段0：最小可运行骨架”，不要连接真实邮箱，不要开发正式前端，不要引入PostgreSQL、向量数据库、Celery、Kafka或Docker。

请先：
1. 检查当前目录和现有文件；
2. 给出阶段0的最小目录结构和依赖；
3. 明确MailAgentState、节点、路由和Mock数据；
4. 建立可运行的LangGraph；
5. 为分类路由、HITL暂停恢复和完整流程编写测试；
6. 提供Windows PowerShell下的安装与运行命令；
7. 运行测试并报告结果。

严格以文档中阶段0的验收条件为完成标准。若模型API尚未确定，先提供可重复的MockModel，确保流程和测试不依赖外部API。
```

---

## **15. 最终交付清单**

### **15.1 代码交付**

-可运行源码；
-`.env.example`；
-数据库迁移；
-单元和集成测试；
-Docker Compose；
-模拟数据；
-评测脚本；
-前端页面。

### **15.2 文档交付**

-README；
-系统架构说明；
-分层记忆设计；
-HITL状态转换说明；
-邮箱Provider接入说明；
-安全设计；
-评测数据集说明；
-评测结果报告；
-演示步骤和截图。

### **15.3 演示场景**

最终演示至少包括：

1. 用户绑定QQ或网易邮箱；
2. 系统同步一封会议邀请；
3. Agent完成分类、记忆检索和草稿生成；
4. 前端展示引用的用户偏好和历史案例；
5. 用户修改草稿并批准；
6. LangGraph恢复执行并发送邮件；
7. 系统从修改行为中提取候选记忆；
8. 下一封相似邮件的草稿更符合用户偏好；
9. 高风险邮件被强制升级人工处理；
10. 评测面板展示分类、召回、延迟和人工修改率。

---

## **16. 简历描述草案**

> **MemFlow Mail——基于LangGraph的分层记忆与人机协同邮件智能体**  
> 基于LangGraph构建有状态个人邮件智能体，通过Provider适配器统一接入Gmail API及QQ、网易IMAP/SMTP服务，实现邮件分流、回复草拟、日历查询与敏感操作审批；设计会话、语义、情景和程序性四层记忆，利用用户接受、修改和拒绝反馈持续更新个性化偏好，并通过持久化检查点实现任务暂停、断点恢复和幂等执行。构建邮件分类、记忆召回、人工修改率与p95延迟评测集，支持记忆证据追踪和处理流程可视化。

注意：简历中只保留已经实际完成并能够现场演示的能力和指标。
