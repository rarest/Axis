# Axis 用户指南

> 一步一步，从零开始运行 Axis。

---

## 第一步：安装

### 1.1 克隆 / 下载项目

```bash
cd E:\Axis
```

如果没有，用 `git clone` 或直接下载 ZIP。

### 1.2 创建虚拟环境（推荐）

```bash
python -m venv venv
.\venv\Scripts\activate   # Windows
# source venv/bin/activate  # Linux/macOS
```

### 1.3 安装依赖

```bash
pip install -r requirements.txt
```

**主要依赖：**
- `chromadb` >= 1.1.1 — 向量数据库
- `rank-bm25` — BM25 关键词检索
- `pytest`, `pytest-asyncio` — 测试框架
- `fastapi`, `uvicorn` — API 服务器
- `requests` — HTTP 客户端

---

## 第二步：配置

### 2.1 复制环境变量模板

```bash
copy .env.example .env
```

> ⚠️ `.env` 包含真实 API Key，已被 `.gitignore` 忽略，不会提交到 GitHub。
> `.env.example` 是模板，只有占位符。

### 2.2 编辑 .env（至少填一个 LLM）

```bash
# 文本生成（必须至少一个）
MINIMAX_API_KEY=sk-your-key          # 推荐：MiniMax M2.7
# OPENAI_API_KEY=sk-your-key         # 备选：GPT-4o

# 网络搜索（可选，推荐）
TAVILY_API_KEY=tvly-your-key

# 飞书集成（可选）
FEISHU_APP_ID=cli_a9225d530c621cc5
FEISHU_APP_SECRET=your-secret
```

### 2.3 验证配置

```bash
python -c "from dotenv import load_dotenv; load_dotenv(); import os; print('MINIMAX:', bool(os.getenv('MINIMAX_API_KEY')))"
```

---

## 第三步：快速验证

### 3.1 验证 Skills 加载

```bash
python -c "
import sys; sys.path.insert(0, 'src')
from core.skill.skill_registry import SkillRegistry
r = SkillRegistry()
print('Skills loaded:', len(r.list_all()))
for s in r.list_all():
    print(f'  - {s.name}')
"
```

期望输出：13 个 skills loaded。

### 3.2 验证 Intent Engine

```bash
python -c "
import sys; sys.path.insert(0, 'src')
from dotenv import load_dotenv; load_dotenv(dotenv_path='E:/Axis/.env', override=True)
from core.intent.intent_engine import IntentEngine
e = IntentEngine()
i = e.parse('帮我搜索 AI 新闻')
print(f'Intent: {i.intent_type} / {i.action} (conf={i.confidence:.2f})')
"
```

期望输出：`Intent: search / search_news (conf=0.95)`

### 3.3 验证 Code Executor

```bash
python -c "
import sys; sys.path.insert(0, 'src')
from core.skill.skill_registry import SkillRegistry
r = SkillRegistry()
s = r.get('code_executor')
result = s.handler({'operation': 'code', 'language': 'python', 'code': 'print(1+1)'})
print('Success:', result.get('success'))
print('Output:', result.get('output'))
"
```

期望输出：`Success: True, Output: 2`

---

## 第四步：运行演示

### 4.1 交互式 POC（推荐先跑这个）

```bash
python scripts/run_poc.py
```

这会启动一个交互式界面，逐步演示：
- Intent 解析
- Planner 任务规划
- Skill 执行
- 记忆存储

### 4.2 编程应用 Demo

```bash
python scripts/demo_coding.py
```

展示 Axis 作为 AI 编程助手的 12 个 skill。

### 4.3 代码库索引（让 RAG 记住 Axis 自身）

```bash
python scripts/index_codebase.py
```

把 Axis 源代码索引到 ChromaDB，之后可以问"Planner 是如何规划的"。

### 4.4 RAG Benchmark

```bash
python scripts/benchmark_rag.py
```

测试检索质量（HitRate@K / MRR / NDCG）。

---

## 第五步：运行测试

### 5.1 端到端测试（最完整）

```bash
pytest tests/test_e2e.py -v
```

**6 个测试，验证完整链路：**
```
test_intent_parsing               ✅ Intent 解析
test_planner_creates_plan         ✅ Planner 生成计划
test_agentic_loop_success         ✅ Agentic Loop 完整执行
test_file_analysis_real_skill    ✅ 真实 Skill 调用
test_skill_registry_completeness ✅ 13 个 Skills 加载
test_agentic_loop_unknown_skill   ✅ 异常处理
```

### 5.2 快速冒烟测试

```bash
pytest tests/test_memory.py -v
```

11 个测试，Memory + CodeExecutor。

---

## 第六步：集成到你的项目

### 6.1 基本用法

```python
import sys
sys.path.insert(0, 'E:/Axis/src')

from dotenv import load_dotenv
load_dotenv(dotenv_path='E:/Axis/.env', override=True)

from core.agentic_loop import AgenticLoop
from core.skill.skill_registry import SkillRegistry
from core.planner.task_planner import TaskPlanner
from core.intent.intent_engine import IntentEngine
from core.memory.vector_memory import VectorMemoryStore

# 初始化组件
registry = SkillRegistry()
memory = VectorMemoryStore()
planner = TaskPlanner()
intent_engine = IntentEngine()

# 创建 Agentic Loop
loop = AgenticLoop(
    planner=planner,
    skill_registry=registry,
    intent_engine=intent_engine,
    memory_store=memory,  # 传入则自动固化记忆
)

# 执行任务
import asyncio
async def main():
    result = await loop.run("帮我分析 E:\\Axis\\src\\core 的结构")
    print(f"状态: {result.status.value}")
    for step in result.steps:
        print(f"  [{step.status.value}] {step.skill_name}")

asyncio.run(main())
```

### 6.2 直接调用单个 Skill

```python
registry = SkillRegistry()

# 网络搜索
result = registry.get("web_search").handler({
    "query": "AI 最新进展",
    "max_results": 5,
})

# 代码执行
result = registry.get("code_executor").handler({
    "operation": "analyze_directory",
    "path": "E:\\Axis\\src",
    "max_depth": 2,
})

# 记忆存储
result = registry.get("memory").handler({
    "operation": "add",
    "content": "这是一个重要笔记",
    "category": "work",
}, memory)
```

### 6.3 RAG 检索

```python
from core.memory.vector_memory import VectorMemoryStore

store = VectorMemoryStore(
    storage_path="E:\\Axis\\data\\axis_memory",
    collection_name="axis_codebase_bm25",
)

# 简单检索
results = store.search("Planner 是怎么工作的", limit=5)

# 完整 RAG pipeline
results = store.search_rag(
    "Intent Engine 如何解析用户意图",
    limit=5,
    use_reranker=True,
)
```

---

## 第七步：Docker 部署

### 7.1 构建

```bash
docker-compose up --build
```

### 7.2 访问

```
Web UI:  http://localhost:8000
API:     http://localhost:8000/docs
```

### 7.3 停止

```bash
docker-compose down
```

---

## 常见问题

### Q: 报 `MINIMAX_API_KEY not set`
**A:** 编辑 `.env` 文件填入 API Key，然后重新运行。

### Q: 报 `ModuleNotFoundError: No module named 'core'`
**A:** 确保在 `E:\Axis\` 目录下运行，或在代码开头加 `sys.path.insert(0, 'src')`。

### Q: 飞书日历报 404
**A:** 飞书 Calendar API 只支持 v4（不是 v1）。检查 `calendar_client.py` 里用的是 `/calendar/v4/` 前缀。

### Q: Ollama embedding 太慢
**A:** BGE-m3 在 CPU 上约 30s/次。Axis 默认使用 BM25（快且对代码场景更准）。有 GPU 时可用 Ollama + GPU 加速。

### Q: 测试报 GBK 编码错误
**A:** Windows PowerShell 中文编码问题。用 `CMD` 或 `Git Bash` 运行 pytest。

### Q: Skill 返回 `success: False`
**A:** 检查 `.env` 中对应 API Key 是否配置正确。Mock skill 不需要 Key。

---

## 目录结构速查

```
Axis/
├── skills/               ← 在这里添加新 Skill（auto-loading）
├── src/core/             ← 核心模块源码
│   ├── intent/          ← Intent Engine
│   ├── memory/          ← VectorMemory + RAG
│   ├── planner/         ← Task Planner
│   ├── skill/           ← Skill Registry
│   ├── agentic_loop.py  ← Agentic Loop（反思+固化）
│   └── observability.py  ← 可观测性工具
├── integrations/         ← 外部 API 集成
├── scripts/             ← 演示和工具脚本
├── tests/               ← 测试套件
└── data/axis_memory/    ← ChromaDB 数据（gitignore）
```

---

*文档版本: 1.0*
*最后更新: 2026-03-30*
