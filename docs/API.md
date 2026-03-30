# Axis API Reference

> API documentation for Axis AI Middleware  
> Version: 2.0 | Updated: 2026-03-27

---

## 1. Quick Start

```python
import sys
sys.path.insert(0, "src")

from core.intent import IntentEngine
from core.memory import VectorMemoryStore
from core.skill import SkillRegistry
from core.planner import TaskPlanner

# Initialize
registry = SkillRegistry()
memory_store = VectorMemoryStore(storage_path="./data/memory")
intent_engine = IntentEngine(model="MiniMax-M2.7", provider="minimax")
planner = TaskPlanner(model="MiniMax-M2.7", provider="minimax")
```

---

## 2. IntentEngine

### 2.1 Constructor

```python
IntentEngine(
    model: str = "MiniMax-M2.7",    # Model name
    provider: str = "minimax",       # "minimax" or "openai"
    temperature: float = 0.1,
    timeout: int = 30
)
```

### 2.2 Methods

#### `parse(text: str) -> Intent`

Parse natural language into structured intent.

```python
intent = intent_engine.parse("Search for AI news today")
# → Intent(
#     intent_type="search",
#     action="search_news",
#     entities={"query": "AI news today"},
#     confidence=0.95,
#     ...
#   )
```

**Returns:** `Intent` dataclass

```python
@dataclass
class Intent:
    intent_type: str    # search | code | calendar | email | file | memory | general
    action: str         # specific action
    entities: dict      # extracted parameters
    constraints: dict   # constraints
    confidence: float   # 0.0-1.0
    requires_confirmation: bool
    reasoning: str     # LLM reasoning text
```

---

## 3. SkillRegistry

### 3.1 Constructor

```python
SkillRegistry(config_adapter=None)
# Automatically loads all skills from skills/ directory
```

### 3.2 Methods

#### `execute(skill_name: str, params: dict, memory_store=None) -> SkillResult`

Execute a skill by name.

```python
result = await registry.execute(
    "web_search",
    {"query": "AI news", "max_results": 5},
    memory_store
)

print(result.success)    # True
print(result.output)     # {"answer": "...", "results": [...]}
print(result.error)      # "" (if success)
```

**Returns:** `SkillResult` dataclass

```python
@dataclass
class SkillResult:
    success: bool
    output: Any = None
    error: str = ""
    execution_time_ms: float = 0.0
    metadata: dict = field(default_factory=dict)
```

#### `get(skill_name: str) -> Optional[Skill]`

Get skill definition by name.

```python
skill = registry.get("web_search")
print(skill.description)  # "搜索网络获取最新信息..."
```

#### `find_by_intent(intent_type: str, action: str) -> Optional[Skill]`

Find best matching skill for an intent.

```python
skill = registry.find_by_intent("search", "search_news")
```

#### `list_all() -> list[Skill]`

List all registered skills.

```python
skills = registry.list_all()
print([s.name for s in skills])
# ['calendar', 'code_executor', 'email', ...]
```

#### `list_active() -> list[Skill]`

List all active (non-disabled) skills.

---

## 4. VectorMemoryStore

### 4.1 Constructor

```python
VectorMemoryStore(
    storage_path: str = "./data/vector_memory",
    collection_name: str = "memory",
    embedding_client: EmbeddingClient = None  # Auto-selects if None
)
```

### 4.2 Methods

#### `add(content: str, category: str = "personal", tags: list = None, metadata: dict = None) -> MemoryEntry`

Add a memory entry.

```python
entry = memory_store.add(
    content="I prefer working in the morning",
    category="personal",
    tags=["habit", "workstyle"]
)
# → MemoryEntry(id="...", content="I prefer...", ...)
```

#### `search(query: str, limit: int = 5, category: str = None) -> list[MemoryEntry]`

Semantic search.

```python
results = memory_store.search("when do I work best", limit=3)
for entry in results:
    print(entry.content, entry.score)
```

#### `get(entry_id: str) -> Optional[MemoryEntry]`

Get entry by ID.

#### `update(entry_id: str, content: str = None, tags: list = None) -> bool`

Update existing entry.

#### `delete(entry_id: str) -> bool`

Delete entry.

#### `get_context(query: str, limit: int = 3) -> str`

Get concatenated context for LLM prompts.

```python
context = memory_store.get_context("my project", limit=5)
# → "Based on your memories:\n1. ...\n2. ...\n3. ..."
```

---

## 5. TaskPlanner

### 5.1 Constructor

```python
TaskPlanner(
    model: str = "MiniMax-M2.7",
    provider: str = "minimax",
    temperature: float = 0.1,
    timeout: int = 60
)
```

### 5.2 Methods

#### `plan(user_intent: str, context: str = "") -> TaskPlan`

Create execution plan from natural language.

```python
plan = planner.plan("Search AI news and save to memory")
# → TaskPlan(
#     original_intent="Search AI news and save to memory",
#     steps=[
#       TaskStep(id=0, skill_name="web_search", depends_on=[]),
#       TaskStep(id=1, skill_name="memory", depends_on=[0]),
#     ]
#   )
```

**Returns:** `TaskPlan`

```python
@dataclass
class TaskStep:
    id: int
    description: str
    skill_name: str
    input_params: dict
    depends_on: list[int]   # Step IDs this depends on
    status: TaskStepStatus  # PENDING | RUNNING | COMPLETED | FAILED

@dataclass
class TaskPlan:
    original_intent: str
    steps: list[TaskStep]
    estimated_tokens: int
    estimated_duration_ms: int
```

#### `execute_plan(plan: TaskPlan, registry: SkillRegistry, memory_store) -> dict`

Execute plan with parallel execution support.

```python
result = await planner.execute_plan(plan, registry, memory_store)
# → {
#     "success": True,
#     "completed": 2,
#     "failed": 0,
#     "total": 2,
#     "steps": [
#       {"id": 0, "success": True, "output": {...}, ...},
#       {"id": 1, "success": True, "output": {...}, ...},
#     ]
#   }
```

---

## 6. Skills API

### 6.1 web_search

```python
await registry.execute("web_search", {
    "query": str,              # Required: search query
    "max_results": int = 5,   # Number of results
    "search_depth": str = "basic",  # "basic" or "advanced"
    "include_answer": bool = True   # Include AI summary
})
# → {"success": True, "answer": "...", "results": [...]}
```

### 6.2 code_executor

```python
await registry.execute("code_executor", {
    "language": str,           # "python" or "javascript"
    "code": str,              # Required: code to execute
    "timeout": int = 30       # Seconds
})
# → {"success": True, "output": "4\n", "execution_time_ms": 123.0}
```

### 6.3 file_ops

```python
await registry.execute("file_ops", {
    "operation": str,          # "read" | "write" | "list" | "search"
    "path": str,               # Required: file/directory path
    "content": str = None,     # For "write" operation
    "pattern": str = None      # For "search" operation (glob pattern)
})
# → {"success": True, "content": "...", "files": [...]}
```

### 6.4 calendar

```python
await registry.execute("calendar", {
    "operation": str,          # "create" | "list" | "update" | "delete" | "search"
    "title": str = None,      # For "create"
    "start_time": str = None,  # ISO format or Unix timestamp
    "end_time": str = None,
    "description": str = None,
    "attendees": list = None,
    "location": str = None,
    "event_id": str = None,    # For "update" | "delete"
    "date": str = None         # For "list" (YYYY-MM-DD)
})
# → {"success": True, "event": {...}, "events": [...]}
```

### 6.5 email

```python
await registry.execute("email", {
    "operation": str,          # "send" | "read" | "list" | "search" | "mark_read"
    "to": list = None,         # For "send": recipients
    "subject": str = None,     # For "send"
    "body": str = None,        # For "send"
    "cc": list = None,
    "email_id": str = None,    # For "read" | "mark_read"
    "query": str = None,       # For "search"
    "folder": str = "inbox",   # "inbox" | "sent" | "draft"
    "unread_only": bool = False
})
# → {"success": True, "email": {...}, "emails": [...]}
```

### 6.6 memory

```python
await registry.execute("memory", {
    "operation": str,          # "add" | "search" | "get" | "update" | "delete"
    "content": str = None,    # For "add"
    "category": str = "personal",
    "tags": list = None,
    "query": str = None,       # For "search"
    "id": str = None,          # For "get" | "update" | "delete"
    "limit": int = 5
}, memory_store)
# → {"success": True, "entries": [...], "entry": {...}}
```

### 6.7 model_manager

```python
await registry.execute("model_manager", {
    "operation": str,          # "list" | "switch" | "info" | "test" | "add" | "remove"
    "model_name": str = None,  # For "switch" | "add"
    "provider": str = None,     # For "add"
    "api_key": str = None,
    "base_url": str = None
})
# → {"success": True, "models": [...], "current": "..."}
```

### 6.8 image_generator

```python
await registry.execute("image_generator", {
    "prompt": str,             # Required: image description
    "size": str = "1024x1024", # "1024x1024" | "512x512" | "1024x768" | etc.
    "style": str = "natural"
})
# → {"success": True, "image_path": "generated_abc123.png", ...}
```

---

## 7. EmbeddingClient

### 7.1 Available Clients

```python
from integrations.embedding_client import (
    MiniMaxEmbeddingClient,
    OpenAIEmbeddingClient,
    LocalEmbeddingClient,
    MockEmbeddingClient,
    auto_create_embedding_client,
    create_embedding_client
)
```

### 7.2 Usage

```python
# Auto-select (MiniMax > OpenAI > Ollama > Mock)
client = auto_create_embedding_client()

# Explicit
client = create_embedding_client(provider="openai", model="text-embedding-3-small")

# Single text
result = client.embed_single("Hello world")
print(result.embedding)      # List[float]
print(result.provider)       # "openai"
print(result.tokens_used)    # 2

# Batch
results = client.embed(["text1", "text2"])
```

---

## 8. FeishuCalendarClient

### 8.1 Constructor

```python
from integrations.feishu import FeishuCalendarClient

client = FeishuCalendarClient(
    app_id: str = None,       # From FEISHU_APP_ID env
    app_secret: str = None,   # From FEISHU_APP_SECRET env
    user_access_token: str = None  # Optional: OAuth token
)
```

### 8.2 Methods

```python
# Get token
token = client.ensure_token()

# List calendars
calendars = client.list_calendars()

# Get primary calendar
primary = client.get_primary_calendar()
# → {"calendar": {"calendar_id": "...", "summary": "主日历"}}

# List events (use primary calendar ID)
events = client.list_events(calendar_id="primary", limit=50)

# Create event (Unix timestamps in seconds!)
from datetime import datetime, timedelta
start = datetime.now() + timedelta(days=1)
event = client.create_event(
    title="Meeting",
    start_time=str(int(start.timestamp())),
    end_time=str(int((start + timedelta(hours=1)).timestamp())),
    description="...",
    location="...",
    attendees=["user@example.com"]
)

# Update/Delete
client.update_event(event_id, title="New Title")
client.delete_event(event_id)
```

**Important:** Calendar API v4 requires Unix timestamps (seconds), not RFC3339 strings.

---

## 10. AgenticLoop

### 10.1 构造函数

```python
from core.agentic_loop import AgenticLoop

loop = AgenticLoop(
    planner=None,           # TaskPlanner 实例
    skill_registry=None,     # SkillRegistry 实例（必须）
    memory_store=None,       # VectorMemoryStore（可选，不传则不固化）
    intent_engine=None,      # IntentEngine（可选）
)
```

### 10.2 主要方法

#### `run(task: str, context: dict = None) -> TaskResult`

执行完整 Agentic Loop（异步）：

```python
result = await loop.run("帮我分析 E:\\Axis\\src\\core\\planner")
print(result.status.value)          # "success" / "partial" / "failed"
print(result.total_duration_ms)    # 总耗时（ms）
print(result.memory_written)        # 是否固化了记忆
print(result.final_output)          # 最后一个成功步骤的输出
print(result.improvement_notes)     # 全局反思文本
```

**TaskResult 属性：**

| 属性 | 类型 | 说明 |
|------|------|------|
| `status` | `ExecutionStatus` | 整体执行状态 |
| `steps` | `List[StepResult]` | 每步的详细结果 |
| `final_output` | `Any` | 最后一个成功步骤的输出 |
| `reflections` | `List[str]` | 所有反思文本列表 |
| `memory_written` | `bool` | 是否写入 VectorMemory |
| `improvement_notes` | `str` | 全局反思摘要 |
| `total_duration_ms` | `float` | 总耗时 |

**StepResult 属性：**

| 属性 | 类型 | 说明 |
|------|------|------|
| `step_id` | `str` | 步骤 ID |
| `skill_name` | `str` | 调用的 skill 名称 |
| `status` | `ExecutionStatus` | 该步执行状态 |
| `output` | `Any` | 执行输出 |
| `error` | `str` | 错误信息（如果有） |
| `duration_ms` | `float` | 该步耗时 |
| `reflection` | `str` | 该步反思文本 |

**ExecutionStatus 枚举值：**

| 值 | 含义 |
|-----|------|
| `SUCCESS` | 全部成功 |
| `PARTIAL` | 部分成功（至少一个失败但不到一半） |
| `FAILED` | 全部失败 |

### 10.3 执行流程

```
1. Intent Parse（如果传了 intent_engine）
2. Plan（如果传了 planner）
3. Execute（逐步，每步后立即 Reflect）
4. Consolidate（成功执行路径写入 VectorMemory）
5. Return TaskResult
```

---

## 11. VectorMemoryStore（RAG 增强）

### 11.1 SearchConfig

```python
@dataclass
class SearchConfig:
    hybrid_enabled: bool = True       # 开启 BM25+向量混合
    bm25_weight: float = 0.3          # BM25 权重
    vector_weight: float = 0.7         # 向量权重
    mmr_enabled: bool = False          # 开启 MMR 去重
    mmr_lambda: float = 0.5            # MMR 多样性系数（0~1）
    vector_top_k: int = 30             # 向量检索返回数
    final_top_k: int = 10              # 最终返回数
    similarity_threshold: float = 0.0  # 相似度阈值（0=不过滤）
```

### 11.2 search() 方法

```python
results = store.search(
    query: str,
    category: str = None,
    limit: int = 5,
    use_reranker: bool = False,
    reranker = None,
)
# → List[MemoryEntry]
```

**新增参数：**

| 参数 | 类型 | 说明 |
|------|------|------|
| `use_reranker` | `bool` | 是否启用重排（默认 False） |
| `reranker` | `BGEM3QuasiReranker` | 重排器实例（None=自动创建） |

### 11.3 search_rag() 端到端方法

一键执行完整 RAG 流程：

```python
results = store.search_rag(
    query: str,
    limit: int = 5,
    use_reranker: bool = True,
    reranker = None,        # None=自动创建 BGE-m3
    include_scores: bool = False,
)
# → List[MemoryEntry]
```

**内部流程：**
```
BM25 → 向量检索 → RRF融合 → MMR去重 → Reranking → 返回
```

### 11.4 stats() 方法

```python
stats = store.stats()
# → {
#     "total_memories": 302,
#     "categories": {...},
#     "bm25": True,
#     "hnsw": True,
#   }
```

---

## 12. Retrieval（检索评估 + Reranker）

### 12.1 RetrievalMetrics

```python
from core.memory.retrieval import evaluate_retrieval

# results_dict: {query: [retrieved_doc_ids]}
# ground_truth: {query: [relevant_doc_ids]}
metrics = evaluate_retrieval(results_dict, ground_truth)
# → {
#     "hit_at_1": 0.5,
#     "hit_at_3": 0.8,
#     "hit_at_5": 0.9,
#     "mrr": 0.65,
#     "ndcg_at_1": 0.4,
#     "ndcg_at_3": 0.6,
#     "recall_at_5": 0.75,
#   }
```

### 12.2 BGEM3QuasiReranker

使用 BGE-m3 作为 Quasi-Cross-Encoder 重排：

```python
from core.memory.retrieval import BGEM3QuasiReranker

reranker = BGEM3QuasiReranker(
    model: str = "bge-m3:latest",  # Ollama 模型名
    top_k: int = 50,                # 重排候选数
)

# 对候选结果重排
reranked = reranker.rerank(query, candidates)
# → List[Tuple[doc, score]]，按 score 降序
```

---

## 13. Observability API

### 13.1 TracingLogger

```python
from core.observability import get_tracing_logger

logger = get_tracing_logger("planner", component="Planner")
logger.info("Planning started", task="analyze", n_steps=5)
# [trace_id][span_id] Planning started | task=analyze, n_steps=5
```

### 13.2 trace_span

```python
from core.observability import trace_span

with trace_span("planner.plan", task=task) as span:
    plan = planner.plan(task)
    span.set_output(n_steps=len(plan.steps))
# span 自动记录 duration，异常时自动设置 error status
```

### 13.3 MetricsCollector

```python
from core.observability import record_metric, _metrics

# 记录指标
record_metric("skill.code_executor", elapsed_ms, error=False)

# 打印摘要
_metrics.print_summary()

# 获取所有指标
all_metrics = _metrics.summary()
# → {"skill.code_executor": {"count": 10, "errors": 0, "avg_ms": "123.4", ...}}
```

### 13.4 @traced 装饰器

```python
from core.observability import traced

@traced("intent.parse")
def parse(self, query: str):
    ...
# 自动记录 latency + error count 到 MetricsCollector
```

---

## 14. AsyncTaskGraph

### 14.1 构造函数

```python
from core.async_task_graph import AsyncTaskGraph

graph = AsyncTaskGraph(timeout_seconds=30.0)
```

### 14.2 添加任务

```python
# 单个任务（自动推断依赖）
graph.add("step_name", func, *args, depends_on=["dep1", "dep2"])

# 顺序依赖
graph.add_sequential([
    ("fetch_user", fetch_user_fn, user_id),
    ("fetch_orders", fetch_orders_fn, "$step_1.output"),  # 注入上一步结果
])

# 并行添加
graph.add_parallel([
    ("fetch_products", fetch_products_fn),
    ("fetch_inventory", fetch_inventory_fn),
])
```

### 14.3 执行

```python
results = await graph.execute()
# → {"fetch_user": {...}, "fetch_products": {...}, "fetch_orders": {...}}
print(f"Done in {graph.elapsed_ms:.0f}ms")
```

---

## 15. Error Handling

All methods return error information in the result dict or raise `FeishuAPIError` / `EmbeddingError`:

```python
try:
    event = client.create_event(...)
except FeishuAPIError as e:
    print(f"API Error: {e.message}")  # Feishu API error
except EmbeddingError as e:
    print(f"Embedding Error: {e}")     # Embedding API error
```

---

*API Version: 3.0*
*Last Updated: 2026-03-30*
