# Changelog - Axis AI Middleware

## [Unreleased] - 2026-03-30

> Phase 2 完成发布

### 🎯 核心新功能

#### Agentic Loop（自主执行循环）
- **文件**: `src/core/agentic_loop.py`
- 实现了反思机制（Reflection）：执行后评估质量（good/bad/retry/abort）
- 实现了记忆固化（Consolidation）：成功执行路径自动写入 VectorMemory
- 自动重试失败的步骤（最多2次）
- 操作名验证 + 模糊匹配（解决 Planner LLM 生成不存在操作名的问题）
- `code_executor` skill 参数为空时自动换 `general_conversation`

#### GoalAgent（自主目标代理）
- **文件**: `src/core/goal_agent.py`
- 给定一个大目标，自动制定计划并连续执行
- 遇到问题主动解决（重试/换skill/跳过）
- 拓扑分层：同层步骤并行，跨层按依赖顺序
- 完整执行报告（状态/耗时/错误）

#### TaskQueue（任务队列执行器）
- **文件**: `src/core/task_queue.py`
- 任务清单逐个执行，失败自动修复，继续下一项
- 支持文件输入（`.txt` 每行一个 / `.json` 结构化）
- 单个任务失败不阻塞（`stop_on_first_failure=False`）
- 完整汇总报告（成功率/耗时/每个任务状态）

#### RAG Pipeline（检索增强生成）
- **文件**: `src/core/memory/vector_memory.py`, `src/core/memory/retrieval.py`
- 完整链路：BM25 → 向量检索 → RRF融合 → MMR去重 → BGE-m3 Reranking
- `search_rag()` 端到端方法：一键执行完整 RAG 流程
- `BGEM3QuasiReranker`：无需额外模型，用 BGE-m3 做 Quasi-Cross-Encoder 重排
- ChromaDB HNSW 参数配置（质量/均衡/速度三档）
- Benchmark 实测：BM25 HitRate@3 = 90% / BM25+MMR HitRate@3 = 100%

### 🔌 飞书 Bot 接入
- **文件**: `src/integrations/feishu/bot_client.py`, `src/integrations/feishu/run_bot.py`, `skills/feishu_bot.py`
- WebSocket 长连接接收飞书消息事件
- 发送消息到飞书（私聊/群聊）
- 与 GoalAgent 集成：接收消息 → 执行 → 结果发回飞书

### 📊 可观测性
- **文件**: `src/core/observability.py`
- `TraceContext`：trace_id / span_id 全链路追踪
- `MetricsCollector`：latency / error_rate / count 线程安全统计
- `TracingLogger`：JSON+Console 双输出，带组件标签
- `@traced` 装饰器：自动记录 latency + 错误到 MetricsCollector

### 🧪 测试覆盖
- **文件**: `tests/test_e2e.py`
- 6 个端到端测试，覆盖完整链路（Intent → Planner → AgenticLoop → Result）
- 3 个测试文件：test_e2e.py（6 passed）/ test_intent_engine.py（6 passed）/ test_memory.py（11 passed）

### 🔗 LangChain LCEL 集成
- **文件**: `scripts/study_lcel.py`
- Axis 组件封装为 LCEL Runnable
- `RunnableParallel`：并行执行多个 skill
- `RunnableBranch`：条件路由
- `.with_fallbacks()`：降级处理
- `.with_retry()`：自动重试
- `RunnablePassthrough`：上下文透传

### 📚 文档完善
- **文件**: `README.md`, `docs/README.md`, `docs/API.md`, `docs/USER_GUIDE.md`
- README 重写（14KB）：快速开始 / 架构图 / 特性列表 / 使用示例
- 新增 7 个技术章节（Agentic Loop / RAG / 可观测性 / LCEL / 飞书 v4 / 测试 / 已知问题）
- 新增 API 章节（AgenticLoop / VectorMemory RAG / Retrieval / Observability / AsyncTaskGraph）
- 新增用户指南（USER_GUIDE.md）：7 步从零上手

### 🔒 安全改进
- **文件**: `.gitignore`
- 新增 `.gitignore`：忽略 `.env`（含真实 API Key）、data/、`.clawhub/`、日志、IDE 配置
- `.env.example` 重写：全部改为占位符，无真实 Key

### 🔧 工程化改进
- 移除 `__init__.py.bak`、`vector_memory_test.py` 等垃圾文件
- 修复所有硬编码绝对路径（`E:\Axis`、`C:\Users\Admin`）→ 改为相对路径
- 统一日志（AxisLogger）：JSON+Console 双输出，无外部依赖
- Docker 多阶段构建（Python 3.11-slim）

---

## [v0.1.0] - 2026-03-26

### 初始功能
- Intent Engine（MiniMax-M2.7 / GPT-4o）
- Skill Registry（13 个内置 Skills，运行时 auto-loading）
- Memory Store（JSON + ChromaDB 向量存储）
- Task Planner（LLM 驱动，支持并行执行）
- 飞书日历（Calendar v4 API）、飞书云文档、飞书邮件
- POC 交互式演示（scripts/run_poc.py）

---

## 文件变更摘要

```
新增：
  src/core/agentic_loop.py      # Agentic Loop（反思+固化）
  src/core/goal_agent.py       # 自主目标代理
  src/core/task_queue.py        # 任务队列执行器
  src/core/observability.py     # 可观测性工具
  src/integrations/feishu/bot_client.py  # 飞书 Bot 客户端
  src/integrations/feishu/run_bot.py     # Bot 启动脚本
  skills/feishu_bot.py         # 飞书 Bot Skill
  scripts/run_goal_agent.py    # GoalAgent 交互脚本
  scripts/run_task_queue.py    # TaskQueue 交互脚本
  scripts/study_lcel.py        # LCEL 学习演示
  docs/USER_GUIDE.md           # 用户指南
  CHANGELOG.md                 # 本文件

修改：
  README.md                    # 重写（快速开始+架构+示例）
  docs/README.md               # 新增 7 个技术章节
  docs/API.md                  # 新增 6 个 API 章节
  requirements.txt             # 新增 pydantic, websockets 等
  .gitignore                   # 新增（忽略 .env, data, .clawhub）
  .env.example                 # 重写（占位符，无真实 Key）
  src/core/memory/vector_memory.py    # RAG + search_rag()
  src/core/memory/retrieval.py        # Reranker + 检索评估
  src/core/logger.py                 # AxisLogger 统一日志
  src/core/async_task_graph.py       # AsyncTaskGraph
  tests/test_e2e.py                  # 新增 6 个端到端测试

删除：
  src/integrations/__init__.py.bak  # 垃圾备份文件
  src/core/memory/vector_memory_test.py  # 空文件
```

---

## 技术栈

| 组件 | 技术 |
|------|------|
| LLM | MiniMax-M2.7 / GPT-4o |
| 向量数据库 | ChromaDB 1.1.1 |
| 检索 | BM25 + 向量混合 + RRF融合 + MMR去重 + BGE-m3 Reranking |
| 框架 | Python 3.11+ / FastAPI / pytest |
| 部署 | Docker + docker-compose |
| 飞书 | Calendar v4 API / WebSocket 长连接 |
