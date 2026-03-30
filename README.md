# Axis - AI Native Middleware

> 让 AI 成为操作计算机的主体，而非人类的工具。

**项目状态：** Phase 2 主体完成（Agentic Loop / RAG / 可观测性 / 端到端测试 均已实现）

---

## 目录

- [快速开始](#快速开始)
- [核心架构](#核心架构)
- [主要特性](#主要特性)
- [11 个内置 Skills](#11-个内置-skills)
- [项目结构](#项目结构)
- [配置说明](#配置说明)
- [使用示例](#使用示例)
- [测试](#测试)
- [Docker 部署](#docker-部署)
- [文档导航](#文档导航)

---

## 快速开始

### 1. 安装依赖

```bash
cd E:\Axis
pip install -r requirements.txt
```

### 2. 配置 API Key

```bash
# 复制环境变量模板（重要：.env 已被 .gitignore，不会提交到 GitHub）
copy .env.example .env

# 编辑 .env，填入你自己的 Key
notepad .env
```

> ⚠️ **安全提醒**：`API Key 都写在 `.env` 里，该文件已被 `.gitignore` 忽略，
> 不会提交到 GitHub。`.env.example` 是模板，只有占位符，无真实密钥。

```bash
# .env.example 模板内容（占位符，无真实 Key）
MINIMAX_API_KEY=your_minimax_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
TAVILY_API_KEY=your_tavily_api_key_here
FEISHU_APP_ID=your_feishu_app_id_here
FEISHU_APP_SECRET=your_feishu_app_secret_here
```

### 3. 运行交互式 POC

```bash
python scripts/run_poc.py
```

### 4. 运行端到端测试

```bash
pytest tests/test_e2e.py -v
```

---

## 核心架构

```
用户输入
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  Intent Engine（意图理解）                              │
│  MiniMax-M2.7 / GPT-4o → 结构化 Intent JSON           │
│  intent_type / action / entities / confidence        │
└────────────────────────┬──────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────┐
│  Agentic Loop（自主执行循环）                           │
│   ┌─────────────────────────────────────────────┐   │
│   │ 1. Plan（任务规划）  → TaskPlan              │   │
│   │ 2. Execute（并行执行）→ asyncio.gather       │   │
│   │ 3. Reflect（执行反思）→ 质量评估/重试判断     │   │
│   │ 4. Consolidate（记忆固化）→ 写入 VectorMemory │   │
│   └─────────────────────────────────────────────┘   │
└────────────────────────┬──────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────┐
│  Skill Runtime（技能运行时）                           │
│  13 个 Skills，运行时 auto-loading                   │
│  web_search / code_executor / calendar / memory ...  │
└────────────────────────┬──────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────┐
│  RAG Pipeline（可选）                                 │
│  BM25 → 向量检索 → RRF融合 → MMR去重 → BGE-m3重排    │
└─────────────────────────────────────────────────────┘
```

**完整链路：**
```
User Query → Intent Engine → Planner → Agentic Loop
          → Skill Registry → Skill Handler → Result
          → Reflection → Memory Consolidation → Response
```

---

## 主要特性

### 🤖 Agentic Loop
自主执行循环，包含反思机制和记忆固化：
- 执行失败自动重试（最多2次）
- 每步执行后评估质量（good/bad/retry/abort）
- 成功执行路径自动写入 VectorMemory

### 🔍 RAG Pipeline
代码级上下文感知检索：
- BM25 关键词 + 向量语义双路检索
- RRF 分数融合（Reciprocal Rank Fusion）
- MMR 多样性去重（Maximal Marginal Relevance）
- BGE-m3 Quasi-Reranker 重排

### 📊 可观测性
结构化日志 + 调用链追踪 + 指标收集：
- TraceContext：trace_id / span_id 全链路追踪
- MetricsCollector：latency / error_rate / count 线程安全统计
- AxisLogger：JSON+Console 双输出，组件标签

### 🔗 LangChain LCEL
Axis 组件已封装为 LCEL Runnable：
- `RunnableParallel`：并行执行多个 skill
- `RunnableBranch`：条件路由
- `.with_fallbacks()`：降级处理
- `.with_retry()`：自动重试

### 🧠 VectorMemory
双层记忆系统：
- Session Memory：进程内短期记忆
- Long-term Memory：ChromaDB 向量存储，语义搜索

---

## 11 个内置 Skills

| Skill | 功能 | 状态 |
|-------|------|------|
| `web_search` | 网络搜索（Tavily） | ✅ 真实 |
| `code_executor` | Python/JS 代码执行 + 目录分析 + Git | ✅ 真实 |
| `file_ops` | 文件读写搜索 | ✅ 真实 |
| `memory` | 记忆存储（ChromaDB） | ✅ 真实 |
| `calendar` | 飞书日历（v4 API） | ✅ 真实+Mock |
| `email` | 飞书邮件 | ⚠️ API 需开通权限 |
| `model_manager` | 大模型切换管理 | ✅ 真实 |
| `image_generator` | MiniMax Image-01 | ⚠️ 需图生权限 |
| `video_generator` | 视频生成 | ⚠️ Mock |
| `voice_synthesizer` | 语音合成 | ⚠️ Mock |
| `vision` | 图像分析 | ⚠️ Mock |

---

## 项目结构

```
Axis/
├── README.md                    # 本文件
├── .env.example                 # 环境变量模板
├── requirements.txt              # Python 依赖
├── pytest.ini                   # Pytest 配置
├── config.json                  # Axis 配置
├── Dockerfile                   # 多阶段构建
├── docker-compose.yml           # Docker 编排
├── start.bat / start.sh         # 启动脚本
│
├── skills/                      # Skills 目录（auto-loading）
│   ├── __init__.py             # load_all_skills() 自动扫描注册
│   ├── web_search.py
│   ├── calendar.py
│   ├── email.py
│   ├── code_executor.py
│   ├── file_ops.py
│   ├── memory.py
│   ├── model_manager.py
│   ├── image_generator.py
│   ├── video_generator.py
│   ├── voice_synthesizer.py
│   ├── vision.py
│   └── feishu_doc.py           # 飞书云文档
│
├── src/
│   └── core/
│       ├── intent/              # 意图理解引擎
│       │   └── intent_engine.py
│       ├── memory/              # 记忆存储
│       │   ├── vector_memory.py # ChromaDB + BM25 + RAG
│       │   └── retrieval.py     # 检索评估 + Reranker
│       ├── planner/             # 任务规划器
│       │   └── task_planner.py
│       ├── skill/               # 技能注册表
│       │   └── skill_registry.py
│       ├── agentic_loop.py     # Agentic Loop（反思+记忆固化）
│       ├── async_task_graph.py  # DAG 任务调度
│       ├── observability.py     # 可观测性工具
│       └── logger.py            # 统一日志
│
├── integrations/                # 外部 API 集成
│   ├── feishu/
│   │   ├── calendar_client.py   # 飞书日历（v4）
│   │   ├── doc_client.py        # 飞书云文档
│   │   └── event_client.py      # 飞书事件订阅（WebSocket）
│   └── embedding_client.py      # Embedding 客户端
│
├── scripts/
│   ├── run_poc.py               # 交互式 POC
│   ├── index_codebase.py        # Axis 代码库索引
│   ├── benchmark_rag.py          # RAG 基准测试
│   ├── demo_coding.py           # 编程应用 Demo
│   └── study_lcel.py            # LangChain LCEL 学习
│
├── tests/                       # 测试套件
│   ├── conftest.py             # Pytest 配置
│   ├── test_intent_engine.py   # 6 passed
│   ├── test_memory.py          # 11 passed
│   └── test_e2e.py             # 6 passed（完整链路）
│
├── data/
│   └── axis_memory/             # ChromaDB 数据目录
│       ├── axis_codebase/      # Axis 代码向量索引
│       └── axis_codebase_bm25/ # BM25 索引
│
└── docs/                        # 详细文档
    ├── README.md               # 技术架构详解
    ├── API.md                  # API 参考
    ├── CONFIG.md               # 配置说明
    └── ARCHITECTURE.md         # 系统设计（本文档）
```

---

## 配置说明

### .env 环境变量

```bash
# LLM（必须至少一个）
MINIMAX_API_KEY=sk-your-key
OPENAI_API_KEY=sk-your-key

# 搜索
TAVILY_API_KEY=tvly-your-key

# 飞书（复用 OpenClaw 同款 App）
FEISHU_APP_ID=cli_a9225d530c621cc5
FEISHU_APP_SECRET=your-secret

# 存储
STORAGE_PATH=./data/axis_memory
LOG_LEVEL=INFO
```

### config.json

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
  },
  "memory": {
    "storage_path": "./data/axis_memory",
    "collection_name": "axis_codebase",
    "embedding_model": "bge-m3"
  }
}
```

---

## 使用示例

### 方式一：交互式 POC

```bash
python scripts/run_poc.py
```

### 方式二：Python API

```python
import sys
sys.path.insert(0, 'src')

import asyncio
from dotenv import load_dotenv
load_dotenv(dotenv_path='E:/Axis/.env', override=True)

from core.agentic_loop import AgenticLoop
from core.skill.skill_registry import SkillRegistry
from core.planner.task_planner import TaskPlanner
from core.intent.intent_engine import IntentEngine

# 初始化
registry = SkillRegistry()
planner = TaskPlanner()
intent_engine = IntentEngine()

loop = AgenticLoop(
    planner=planner,
    skill_registry=registry,
    intent_engine=intent_engine,
    memory_store=None,
)

# 执行任务
async def main():
    result = await loop.run("帮我分析 E:\\Axis\\src\\core\\planner 目录的代码结构")
    print(f"状态: {result.status.value}")
    print(f"耗时: {result.total_duration_ms:.0f}ms")
    for step in result.steps:
        print(f"  [{step.status.value}] {step.skill_name}: {step.error or 'OK'}")
    print(f"记忆固化: {result.memory_written}")

asyncio.run(main())
```

### 方式三：直接调用 Skill

```python
from core.skill.skill_registry import SkillRegistry

registry = SkillRegistry()

# 执行代码
result = registry.get("code_executor").handler({
    "operation": "analyze_directory",
    "path": "E:\\Axis\\src\\core",
    "max_depth": 2,
})
print(result)
# {'success': True, 'tree': '...', 'stats': {...}}

# 网络搜索
result = registry.get("web_search").handler({
    "query": "AI news today",
    "max_results": 5,
})
```

### 方式四：RAG 语义检索

```python
from core.memory.vector_memory import VectorMemoryStore

store = VectorMemoryStore(
    storage_path="E:\\Axis\\data\\axis_memory",
    collection_name="axis_codebase_bm25",
)

# RAG 检索
results = store.search_rag(
    "Intent Engine 如何解析用户意图",
    limit=5,
    use_reranker=True,
)
for entry in results:
    print(f"[{entry.score:.3f}] {entry.content[:80]}...")
```

### 方式五：LangChain LCEL Chain

```python
from langchain_core.runnables import RunnableParallel

# 并行执行多个 skill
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

---

## 测试

```bash
# 全部单元测试
pytest tests/ -v

# 端到端测试（6 个，覆盖完整链路）
pytest tests/test_e2e.py -v

# Intent Engine（6 passed, 1 skipped）
pytest tests/test_intent_engine.py -v

# Memory + CodeExecutor（11 passed）
pytest tests/test_memory.py -v
```

---

## Docker 部署

```bash
# 构建
docker-compose up --build

# 运行
docker-compose up

# 访问
# Web UI:  http://localhost:8000
# API:     http://localhost:8000/docs
```

---

## 文档导航

| 文档 | 内容 |
|------|------|
| **本文档（README）** | 快速开始、项目结构、配置 |
| [docs/README.md](docs/README.md) | 技术架构、模块详解、设计思路 |
| [docs/API.md](docs/API.md) | API 参考（所有模块的详细接口） |
| [docs/CONFIG.md](docs/CONFIG.md) | 配置文件格式说明 |
| [scripts/run_poc.py](scripts/run_poc.py) | 交互式演示 |
| [scripts/study_lcel.py](scripts/study_lcel.py) | LCEL 学习示例 |

---

## Phase 2 进度

| 功能 | 状态 | 备注 |
|------|------|------|
| Skills auto-loading | ✅ | 13 个 skills |
| Planner 并行执行 | ✅ | AsyncTaskGraph |
| Agentic Loop | ✅ | 反思 + 记忆固化 |
| RAG Pipeline | ✅ | BM25 + 向量 + RRF + MMR |
| Reranker | ✅ | BGE-m3 Quasi-Reranker |
| 飞书日历（v4）| ✅ | 真实 API |
| 飞书云文档 | ✅ | doc_client.py |
| 飞书事件订阅 | ✅ | WebSocket |
| 端到端测试 | ✅ | 6/6 passed |
| 可观测性 | ✅ | Trace + Metrics + Logger |
| LangChain LCEL | ✅ | 学习完成 |
| Embedding | ⚠️ | BM25 为主，BGE-m3 CPU 慢 |
| 域名注册 | ⏳ | 待完成 |
| 团队招募 | ⏳ | 待完成 |

---

*最后更新：2026-03-30*
