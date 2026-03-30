# Axis - Technical Documentation

> AI Native Middleware - Phase 2 Technical Specification  
> Updated: 2026-03-27

---

## 1. System Overview

### 1.1 Project Vision

**Mission:** Enable AI to become the primary operator of computers, not just a tool for humans.

Axis is a modular AI Agent Middleware that acts as an intelligent layer between users and the operating system, with plans to evolve toward an AI Native OS.

### 1.2 Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         User Interface                              │
│              (CLI / Web UI (Phase 3) / Desktop App)                │
└──────────────────────────────┬────────────────────────────────────┘
                               │
┌──────────────────────────────▼────────────────────────────────────┐
│                    Intent Understanding Layer                       │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  LLM (MiniMax-M2.7 / OpenAI GPT-4o)                        │ │
│  │  → Structured Intent JSON                                     │ │
│  │  - intent_type: search | code | calendar | email | general     │ │
│  │  - action: specific action name                              │ │
│  │  - entities: extracted parameters                             │ │
│  │  - confidence: 0.0-1.0                                       │ │
│  └─────────────────────────────────────────────────────────────┘ │
└──────────────────────────────┬────────────────────────────────────┘
                               │
┌──────────────────────────────▼────────────────────────────────────┐
│                      Memory System                                  │
│  ┌─────────────────────┐  ┌────────────────────────────────────┐  │
│  │  Session Context     │  │  Long-term Memory (ChromaDB)        │  │
│  │  (in-process)       │  │  - Semantic search (Embedding)     │  │
│  │                     │  │  - Personal preferences            │  │
│  │                     │  │  - Project knowledge                │  │
│  └─────────────────────┘  └────────────────────────────────────┘  │
└──────────────────────────────┬────────────────────────────────────┘
                               │
┌──────────────────────────────▼────────────────────────────────────┐
│                    Task Planner (Phase 2)                          │
│  ┌─────────────────────────────────────────────────────────────┐  │
│  │  LLM-based decomposition with parallel execution             │  │
│  │  → Multi-step plan with dependency graph                     │  │
│  │  → asyncio.gather for concurrent step execution              │  │
│  └─────────────────────────────────────────────────────────────┘  │
└──────────────────────────────┬────────────────────────────────────┘
                               │
┌──────────────────────────────▼────────────────────────────────────┐
│                    Skills Runtime (Auto-loading)                    │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐   │
│  │web_search│ │code_exec │ │calendar  │ │  email   │ │file_ops │   │
│  │ (Tavily) │ │(Python)  │ │ (Feishu) │ │ (Feishu) │ │(Native) │   │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └─────────┘   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐   │
│  │  memory  │ │ img_gen  │ │ vid_gen  │ │  voice   │ │  vision │   │
│  │(ChromaDB)│ │(MiniMax) │ │  (Mock)  │ │  (Mock)  │ │ (Mock)  │   │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └─────────┘   │
└──────────────────────────────┬────────────────────────────────────┘
                               │
┌──────────────────────────────▼────────────────────────────────────┐
│                 External Integrations                               │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐              │
│  │  Feishu │ │  Tavily  │ │  MiniMax │ │  OpenAI │              │
│  │Calendar │ │  Search  │ │  Multi-  │ │Embedding │              │
│  │   Mail  │ │          │ │  modal   │ │          │              │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘              │
└──────────────────────────────┬────────────────────────────────────┘
                               │
┌──────────────────────────────▼────────────────────────────────────┐
│                    OS Kernel (Future: AI Native)                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Skills System

### 2.1 Skills Directory Structure (Auto-loading)

All skills live in `E:\Axis\skills/` and are auto-discovered at runtime.

```
skills/
├── __init__.py          # load_all_skills(registry)
├── base.py              # BaseSkill abstract class
├── web_search.py        # Tavily API
├── calendar.py          # Feishu Calendar (v4 API)
├── email.py            # Feishu Mail
├── code_executor.py    # Python/JS subprocess
├── file_ops.py         # Native file operations
├── memory.py           # Memory operations (special handling)
├── model_manager.py    # LLM provider switching
├── image_generator.py  # MiniMax Image-01
├── video_generator.py  # Mock (placeholder)
├── voice_synthesizer.py # Mock (placeholder)
├── vision.py           # Mock (placeholder)
├── langchain/          # ClawHub skill (reference doc)
├── langgraph/          # ClawHub skill (reference doc)
└── pytorch/            # ClawHub skill (reference doc)
```

### 2.2 Adding a New Skill

Create `skills/my_skill.py`:

```python
SKILL_NAME = "my_skill"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "param1": {"type": "string"},
    },
    "required": ["param1"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
    }
}

def register(registry):
    from core.skill.skill_registry import Skill
    
    def handler(params):
        return {"success": True, "result": params["param1"]}
    
    registry.register(Skill(
        name=SKILL_NAME,
        description="My custom skill",
        category="custom",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["custom", "my_skill"],
        handler=handler
    ))
```

Restart and it's loaded automatically.

### 2.3 Built-in Skills

| Skill | Provider | Status | Notes |
|-------|----------|--------|-------|
| `web_search` | Tavily API | ✅ Real | `api.tavily.com/search` |
| `code_executor` | subprocess | ✅ Real | Python + JavaScript |
| `file_ops` | OS native | ✅ Real | read/write/list/search |
| `memory` | ChromaDB | ✅ Real | Semantic search |
| `calendar` | Feishu Calendar v4 | ✅ Real | `calendar.v4.calendars` |
| `email` | Feishu Mail | ⚠️ Mock | API permission not granted |
| `model_manager` | Multi-provider | ✅ Real | MiniMax/OpenAI |
| `image_generator` | MiniMax Image-01 | ⚠️ API key | Requires image-enabled key |
| `video_generator` | - | ⚠️ Mock | Placeholder |
| `voice_synthesizer` | - | ⚠️ Mock | Placeholder |
| `vision` | - | ⚠️ Mock | Placeholder |

---

## 3. Intent Engine

### 3.1 Supported Providers

| Provider | Model | Endpoint | Status |
|----------|-------|----------|--------|
| `minimax` | MiniMax-M2.7 | `api.minimaxi.com/anthropic/v1/messages` | ✅ Primary |
| `openai` | GPT-4o | `api.openai.com/v1/chat/completions` | ✅ Alternative |

### 3.2 Intent Data Model

```python
@dataclass
class Intent:
    intent_type: str      # search | code | calendar | email | file | memory | general
    action: str           # specific action name
    entities: dict       # extracted parameters (keyword, time, etc.)
    constraints: dict     # constraints from query
    confidence: float    # 0.0-1.0
    requires_confirmation: bool
    reasoning: str       # LLM reasoning (MiniMax thinking blocks)
```

### 3.3 Usage

```python
from core.intent import IntentEngine

engine = IntentEngine(model="MiniMax-M2.7", provider="minimax")
intent = engine.parse("Search for AI news today")
# → Intent(intent_type="search", action="search_news", confidence=0.95, ...)
```

---

## 4. Memory System

### 4.1 Two-tier Architecture

```
Session Memory          → In-process, short-term
Long-term Memory        → ChromaDB, semantic search
```

### 4.2 VectorMemoryStore

```python
from core.memory import VectorMemoryStore

store = VectorMemoryStore(
    storage_path="./data/vector_memory",
    embedding_client=embedding_client  # Optional, auto-selects
)

# Add memories
entry = store.add("I prefer working in the morning", category="personal")

# Semantic search
results = store.search("when do I work best", limit=5)
```

### 4.3 Embedding Providers

| Provider | Model | Dimension | Status |
|----------|-------|-----------|--------|
| MiniMax | `embo-01` | 1024 | ⚠️ Key not supported |
| OpenAI | `text-embedding-3-small` | 1536 | ✅ Recommended |
| Ollama (local) | BGE models | variable | ✅ Local option |
| Mock | Random | 128 | ✅ Fallback |

---

## 5. Task Planner

### 5.1 Parallel Execution

The planner decomposes complex queries into dependency graphs and executes independent steps concurrently:

```
Query: "Search AI news and save to memory"
  ↓ LLM Planning
Step 0: web_search → query="AI news"      (no dependencies)
Step 1: memory → operation="add"           (depends_on: [0])
  ↓ Parallel Execution
Layer 1: [Step 0] ← runs first
Layer 2: [Step 1] ← runs after Step 0 completes
```

### 5.2 Data Model

```python
class TaskStep:
    id: int
    description: str
    skill_name: str
    input_params: dict
    depends_on: list[int]        # Step IDs this depends on
    status: TaskStepStatus       # PENDING | RUNNING | COMPLETED | FAILED

class TaskPlan:
    original_intent: str
    steps: list[TaskStep]
    estimated_tokens: int
    estimated_duration_ms: int
```

### 5.3 Usage

```python
planner = TaskPlanner(model="MiniMax-M2.7", provider="minimax")
plan = planner.plan("Search AI news and remember the findings")

result = await planner.execute_plan(plan, registry, memory_store)
# result = {
#   "success": True,
#   "completed": 2,
#   "failed": 0,
#   "total": 2,
#   "steps": [...]
# }
```

---

## 6. External Integrations

### 6.1 Feishu Calendar (v4 API)

**Important:** Uses Calendar API v4 (v1 is deprecated and returns 404).

```python
from integrations.feishu import FeishuCalendarClient

client = FeishuCalendarClient(
    app_id=os.getenv("FEISHU_APP_ID"),
    app_secret=os.getenv("FEISHU_APP_SECRET")
)

# Unix timestamps (seconds) required by v4 API
event = client.create_event(
    title="Meeting",
    start_time="1774674200",   # Unix timestamp string
    end_time="1774677800",
)
```

### 6.2 MiniMax API Endpoints

| Function | Endpoint | Model/Method |
|---------|----------|-------------|
| Text | `api.minimaxi.com/anthropic/v1/messages` | MiniMax-M2.7 |
| Image | `api.minimax.io/v1/image_generation` | `image-01` |
| Embedding | `api.minimax.io/v1/embeddings` | `embo-01` |

---

## 7. Configuration

### 7.1 Environment Variables

```bash
# LLM
MINIMAX_API_KEY=sk-xxx
MINIMAX_MODEL=MiniMax-M2.7

# Search
TAVILY_API_KEY=tvly-xxx

# Feishu (reuses OpenClaw's app)
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx

# Storage
STORAGE_PATH=./data/memory
LOG_LEVEL=INFO
```

### 7.2 config.json

```json
{
  "model": {
    "default": "minimax",
    "providers": {
      "minimax": { "model": "MiniMax-M2.7" },
      "openai": { "model": "gpt-4o" }
    }
  },
  "skills": {
    "web_search": { "provider": "tavily" },
    "image_generation": { "provider": "minimax" }
  }
}
```

---

## 8. Testing

### 8.1 Run All Tests

```bash
python scripts/test_all_components.py
```

### 8.2 Interactive POC

```bash
python scripts/run_poc.py
```

### 8.3 Expected Output

```
============================================================
Axis POC - Complete Component Test
============================================================
[Skills] Loaded: calendar, code_executor, email, file_ops,
              image_generator, memory, model_manager,
              video_generator, vision, voice_synthesizer,
              web_search
[SkillRegistry] Auto-loaded 11 skills

[1] Skill Registry:    [OK] Real implementations
[2] Task Planner:      [OK] LLM-based decomposition
[3] Vector Memory:     [OK] ChromaDB integrated
[4] Intent + Skills:  [OK] End-to-end flow
```

---

## 9. Project Roadmap

### Phase 1 ✅ COMPLETED
- [x] Intent Engine (MiniMax-M2.7 + OpenAI)
- [x] Skill Registry (11 skills, auto-loading)
- [x] Memory Store (JSON + ChromaDB)
- [x] Task Planner (LLM-based, parallel execution)
- [x] POC Interactive Demo

### Phase 2 ✅ MOSTLY COMPLETE
- [x] Skills auto-loading directory (13 skills)
- [x] Planner parallel execution (AsyncTaskGraph)
- [x] Feishu Calendar (v4 API, real connection)
- [x] Feishu Cloud Docs (doc_client.py)
- [x] Feishu Event Subscription (WebSocket)
- [x] Agentic Loop (Reflection + Memory Consolidation)
- [x] RAG Pipeline (BM25 + Vector + RRF + MMR + Reranker)
- [x] End-to-End Tests (6/6 passed)
- [x] Observability (TraceContext + MetricsCollector + AxisLogger)
- [x] LangChain LCEL Integration (RunnableParallel/Fallback/Branch/Retry)
- [ ] Feishu Mail (permission not granted)
- [ ] Domain registration (pending)
- [ ] Real embedding model (BGE-m3 CPU too slow, use BM25 for now)

---

## 11. Agentic Loop

### 11.1 核心思想

传统 Pipeline（无反馈）：
```
Intent → Plan → Execute → Return
```

Agentic Loop（自主循环，带反思）：
```
Intent → Plan → Execute → Reflect → Consolidate → Return
                                ↑
                         (如果失败则重试)
```

### 11.2 三大机制

**Reflection（反思）**：每步执行后评估质量
- `good` → 继续
- `bad` → 输出为空或质量低，考虑重试
- `retry` → 自动重试（最多2次）
- `abort` → 明确失败，终止后续步骤

**Consolidation（记忆固化）**：把成功执行路径写入 VectorMemory
- 只固化成功的执行
- 提取关键信息和决策
- 用作未来执行的参考

**Self-Correction（自我纠正）**：如果结果不好，尝试备用方案

### 11.3 数据模型

```python
class ExecutionStatus(Enum):
    SUCCESS = "success"     # 全部成功
    PARTIAL = "partial"    # 部分成功
    FAILED = "failed"      # 全部失败
    RETRY = "retry"        # 需要重试
    ABORTED = "aborted"    # 已中止

@dataclass
class StepResult:
    step_id: str
    skill_name: str
    status: ExecutionStatus
    output: Any = None
    error: str = ""
    duration_ms: float = 0.0
    reflection: str = ""

@dataclass
class TaskResult:
    task: str
    status: ExecutionStatus
    steps: List[StepResult]
    final_output: Any = None
    total_duration_ms: float = 0.0
    reflections: List[str]      # 所有反思文本
    memory_written: bool = False
    improvement_notes: str = ""  # 全局反思
```

### 11.4 使用方式

```python
from core.agentic_loop import AgenticLoop
from core.skill.skill_registry import SkillRegistry
from core.planner.task_planner import TaskPlanner
from core.intent.intent_engine import IntentEngine

loop = AgenticLoop(
    planner=planner,
    skill_registry=registry,
    intent_engine=intent_engine,
    memory_store=memory_store,  # 可选，不传则不固化
)

result = await loop.run("帮我分析 E:\\Axis\\src\\core\\planner 目录")
print(f"状态: {result.status.value}")   # success / partial / failed
print(f"耗时: {result.total_duration_ms:.0f}ms")
print(f"记忆固化: {result.memory_written}")
for step in result.steps:
    print(f"  [{step.status.value}] {step.skill_name}: {step.error or 'OK'}")
for reflection in result.reflections:
    print(f"  反思: {reflection}")
```

### 11.5 操作名验证

Planner LLM 有时会生成不存在的操作名（如 `list_directory` 而非 `list`）。

AgenticLoop 自动做模糊匹配：
```python
"list_directory" → "list"
"read_file" → "read"
"analyze_directory_structure" → "list"
```

如果不匹配，返回 `ExecutionStatus.FAILED` 并附带支持的枚举值列表。

---

## 12. RAG Pipeline

### 12.1 检索链路

```
用户查询
    ↓
Step 1: BM25 关键词检索（Top-30）
    ↓
Step 2: 向量语义检索（Top-30，BGE-m3/Ollama）
    ↓
Step 3: RRF 分数融合（Top-20，Reciprocal Rank Fusion）
    ↓
Step 4: MMR 多样性去重（Top-10，lambda=0.5）
    ↓
Step 5: BGE-m3 Reranking（Top-5，Quasi-Cross-Encoder）
    ↓
Step 6: 阈值过滤 + 返回
```

### 12.2 Hybrid Search

BM25 + 向量双路检索，RRF 融合：
```python
config = SearchConfig(
    hybrid_enabled=True,
    bm25_weight=0.3,
    vector_weight=0.7,
)
store = VectorMemoryStore(config=config)
```

### 12.3 MMR 去重

Maximal Marginal Relevance 保证结果多样性：
```python
config = SearchConfig(
    mmr_enabled=True,
    mmr_lambda=0.5,  # 0=只顾多样性，1=只顾相关性
)
```

### 12.4 Reranking

BGE-m3 作为 Quasi-Cross-Encoder 做重排：
```python
from core.memory.retrieval import BGEM3QuasiReranker

reranker = BGEM3QuasiReranker(model="bge-m3:latest")
results = store.search_rag(
    query="Intent Engine 如何工作",
    limit=5,
    use_reranker=True,
    reranker=reranker,
)
```

### 12.5 检索评估

内置评估指标：
```python
from core.memory.retrieval import evaluate_retrieval

# ground_truth 是 {query: [relevant_doc_ids]}
metrics = evaluate_retrieval(results_dict, ground_truth)
# Hit@K / MRR / NDCG@K / Recall@K
```

Axis 代码库 Benchmark 实测：
```
BM25 HitRate@3:  90% (9/10 查询命中)
BM25+MMR HitRate@3: 100% (10/10)
```

---

## 13. 可观测性

### 13.1 AxisLogger

JSON+Console 双输出，自动带组件标签：
```python
from core.observability import get_tracing_logger

logger = get_tracing_logger("planner", component="Planner")
logger.info("Planning started", task=task, n_steps=5)
# [trace_id][span_id] Planning started | task=..., n_steps=5
```

### 13.2 TraceContext

调用链追踪：
```python
from core.observability import trace_span

with trace_span("planner.plan", task=task) as span:
    plan = planner.plan(task)
    span.set_output(n_steps=len(plan.steps))
```

### 13.3 MetricsCollector

线程安全的指标收集：
```python
from core.observability import record_metric, _metrics

# 记录指标
record_metric("intent.parse", elapsed_ms, error=False)

# 查看摘要
_metrics.print_summary()
# Operation      Count  Errors   Err%   Avg(ms)   Min     Max
# intent.parse       12       0   0.0%     245.3    89.2   892.1
```

### 13.4 @traced 装饰器

自动追踪 + 指标记录：
```python
from core.observability import traced

@traced("intent.parse")
def parse(self, query: str):
    ...
# 自动记录 latency + error，失败时打印日志
```

---

## 14. LangChain LCEL 集成

### 14.1 LCEL 核心概念

LCEL（LangChain Expression Language）：
- 一切都是 `Runnable`
- `|` 操作符串联 chain
- `.invoke()` 同步执行，`.ainvoke()` 异步

### 14.2 Axis 封装为 Runnable

```python
from core.runnable import IntentParsingChain, SkillExecutionChain

chain = IntentParsingChain() | SkillExecutionChain(registry) | ResponseFormatterChain()
result = chain.invoke("帮我分析目录结构")
```

### 14.3 并行执行

```python
from langchain_core.runnables import RunnableParallel

parallel = RunnableParallel({
    "calendar": registry.get("calendar").handler,
    "email": registry.get("email").handler,
    "memory": registry.get("memory").handler,
})

result = parallel.invoke({
    "calendar": {"operation": "list"},
    "email": {"operation": "list", "folder": "inbox"},
    "memory": {"operation": "search", "query": "project"},
})
```

### 14.4 降级 Fallback

```python
chain = primary | FallbackChain(fallback=mock_handler)
# primary 失败时自动降级到 mock_handler
```

### 14.5 自动重试

```python
from langchain_core.runnables import RunnableLambda

retry_chain = RunnableLambda(unreliable_step).with_retry(
    stop_after_attempt=3,
    wait_exponential_jitter=True,
)
```

完整示例：`E:\Axis\scripts\study_lcel.py`

---

## 15. 飞书集成（v4 API）

### 15.1 重要：API 版本

**只用 v4**（v1 全部 404）：
```
GET /calendar/v4/calendars        ✅
GET /calendar/v1/calendars         ❌ 404
```

### 15.2 时间格式

v4 API 使用 **Unix 时间戳（秒级字符串）**，不是 RFC3339：
```python
from datetime import datetime, timedelta

start = datetime.now() + timedelta(hours=1)
start_ts = str(int(start.timestamp()))  # "1774674200"
```

### 15.3 飞书云文档

```python
from integrations.feishu import FeishuDocClient

client = FeishuDocClient(app_id, app_secret)
doc = client.read_doc("your_document_id")
print(doc.title, doc.text, doc.word_count)
```

### 15.4 事件订阅（WebSocket）

```python
from integrations.feishu import FeishuEventClient, FeishuEventHandler

class MyHandler(FeishuEventHandler):
    def handle_im_message(self, event):
        print(f"收到消息: {event.message.content}")

client = FeishuEventClient(handler=MyHandler())
client.connect()
```

---

## 16. 测试覆盖

### 16.1 测试文件

| 文件 | 测试数 | 状态 | 覆盖内容 |
|------|--------|------|----------|
| `tests/test_e2e.py` | 6 | ✅ 6/6 | Intent + Planner + AgenticLoop 完整链路 |
| `tests/test_intent_engine.py` | 7 | ✅ 6/7 | Intent 解析（1 skipped 因中文编码） |
| `tests/test_memory.py` | 11 | ✅ 11/11 | Memory + CodeExecutor |

### 16.2 运行方式

```bash
# 全部测试
pytest tests/ -v

# 端到端（最完整）
pytest tests/test_e2e.py -v

# 单文件
pytest tests/test_memory.py -v --tb=short
```

### 16.3 运行结果

```
tests/test_e2e.py::test_intent_parsing               PASSED
tests/test_e2e.py::test_planner_creates_plan          PASSED
tests/test_e2e.py::test_agentic_loop_success          PASSED
tests/test_e2e.py::test_file_analysis_real_skill      PASSED
tests/test_e2e.py::test_skill_registry_completeness   PASSED
tests/test_e2e.py::test_agentic_loop_unknown_skill    PASSED

6 passed in 115.97s
```

---

## 17. 已知问题

1. **BGE-m3 CPU 太慢**（~30s/embedding）：代码搜索用 BM25 为主，向量检索在有 GPU 的机器上效果更好
2. **飞书邮件 API**：当前 App 未开通邮件权限，返回 404
3. **MiniMax API Key**：不支持 image generation 和 embedding（status 2049）
4. **Windows PowerShell 中文编码**：依赖中文字符串的测试在 PowerShell 下会 skip，请用 CMD 或 Git Bash
5. **Planner LLM 幻觉**：偶尔生成不存在的操作名，已通过 AgenticLoop 模糊匹配处理
- [ ] Web UI for POC demonstration
- [ ] TypeScript API Server
- [ ] React Frontend
- [ ] Multi-user support
- [ ] Skill Marketplace

---

## 10. Known Issues

1. **MiniMax API key**: Does not support image generation or embeddings (status 2049)
2. **Feishu Mail**: API returns 404 - requires mail permission to be enabled on the app
3. **Windows encoding**: Use `.py` scripts instead of `-c` for multi-line code on Windows

---

*Document Version: 3.0*  
*Last Updated: 2026-03-30*  
*Author: Euler (AI Architecture & Algorithm Engineer)*
