"""
Axis Coding Demo - 编程应用场景演示

展示 Axis 作为 Coding Agent 的核心能力：
1. 项目上下文理解（ChromaDB 记忆检索）
2. 意图理解 + 任务规划（MiniMax M2.7）
3. 多步任务规划与并行执行
4. 代码执行与文件操作

Run: python scripts/demo_coding.py
"""

import sys
import asyncio
import json
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from dotenv import load_dotenv
load_dotenv(dotenv_path=str(project_root / ".env"), override=True)


# ============================================================
# Demo 1: 项目上下文记忆检索
# ============================================================

def demo_memory():
    print("\n" + "=" * 60)
    print("Demo 1: 项目上下文记忆检索 (ChromaDB + Ollama BGE-m3)")
    print("=" * 60)

    from integrations.embedding_client import create_embedding_client
    from core.memory.vector_memory import VectorMemoryStore, SearchConfig

    embed_client = create_embedding_client("local", model="bge-m3:latest")

    memory = VectorMemoryStore(
        storage_path=str(project_root / "data" / "axis_memory"),
        collection_name="axis_code",
        embedding_client=embed_client,
        config=SearchConfig(
            hybrid_enabled=True,
            mmr_enabled=True,
            vector_top_k=10,
            final_top_k=5,
        )
    )

    # 先测一下 embedding 维度
    import time
    t0 = time.time()
    test_emb = embed_client.embed_single("test")
    dim = len(test_emb.embedding)
    print(f"  Embedding: {embed_client.model} (dim={dim})")
    print(f"  ChromaDB: {memory.stats()['chromadb']}")

    # 添加 Axis 项目上下文记忆
    memories = [
        ("Axis 是一个 AI Middleware 项目，目标是成为 AI 时代的操作系统。架构分6层：User → Intent → Brain → Skill → OS Kernel。Phase 1 专注 AI Middleware，Phase 2 正在集成 ChromaDB + Ollama BGE-m3。",
         "架构设计", ["AI-OS", "架构", "Phase-2"]),
        ("VectorMemory 使用 ChromaDB 1.x + Hybrid Search (BM25+向量) + MMR 去重。Embedding 模型切换为 Ollama BGE-m3 (1024维)，解决了 MiniMax embedding 余额不足的问题。",
         "技术选型", ["ChromaDB", "BGE-m3", "embedding"]),
        ("Planner 使用 asyncio.gather 实现按层并行执行，依赖注入用 $step_X.output 语法。Phase 2 完成日历、邮件、Embedding 客户端集成。",
         "Phase-2进度", ["Planner", "asyncio", "Phase-2"]),
        ("飞书日历使用 Calendar v4 API，时间格式必须是 Unix 秒级时间戳。ImageGenerator 使用 image-01 模型，endpoint 是 api.minimax.io。",
         "API踩坑", ["飞书", "API", "v4"]),
        ("SkillRegistry 支持 skill 热加载，skills/ 目录下的 .py 文件自动注册。内置12个 skill：web_search, code_executor, calendar, email, file_ops, memory, model_manager, image_generator, video_generator, voice_synthesizer, vision。",
         "Skill系统", ["SkillRegistry", "skill", "热加载"]),
    ]

    print("\n  [写入项目记忆]")
    for content, category, tags in memories:
        memory.add(content, category=category, tags=tags)
        print(f"  + [{category}] {content[:40]}...")

    # 查询相关记忆
    print("\n  [检索: ChromaDB 相关技术选型]")
    results = memory.search("ChromaDB 和 embedding 模型选型")
    for i, r in enumerate(results[:3], 1):
        print(f"  {i}. [{r.category}] {r.content[:60]}...")

    print("\n  [检索: Phase 2 完成了什么]")
    results = memory.search("Phase 2 完成了什么")
    for i, r in enumerate(results[:3], 1):
        print(f"  {i}. [{r.category}] {r.content[:60]}...")

    return memory


# ============================================================
# Demo 2: 意图理解
# ============================================================

def demo_intent():
    print("\n" + "=" * 60)
    print("Demo 2: 意图理解引擎 (MiniMax M2.7)")
    print("=" * 60)

    from core.intent.intent_engine import IntentEngine

    intent_engine = IntentEngine()

    test_queries = [
        "帮我分析 ./src/core/planner 目录的代码结构",
        "Chromadb 检索很慢，怎么优化？",
        "我想给 Axis 添加一个翻译 skill，怎么做？",
        "飞书日历最近有什么会议？",
        "帮我生成一张赛博朋克风格的图片",
    ]

    for query in test_queries:
        intent = intent_engine.parse(query)
        print(f"\n  Q: {query}")
        print(f"  → Type: {intent.intent_type} | Action: {intent.action}")
        print(f"    Confidence: {intent.confidence:.2f}")
        if intent.entities:
            print(f"    Entities: {json.dumps(intent.entities, ensure_ascii=False)[:80]}")


# ============================================================
# Demo 3: 任务规划
# ============================================================

async def demo_planner():
    print("\n" + "=" * 60)
    print("Demo 3: 任务规划与并行执行 (asyncio.gather)")
    print("=" * 60)

    from core.planner.task_planner import TaskPlanner
    from core.skill.skill_registry import SkillRegistry

    planner = TaskPlanner()
    registry = SkillRegistry()

    task = "分析 ./src/core 目录的代码结构，总结每个模块的功能"

    print(f"\n  User Intent: {task}")
    plan = planner.plan(task)

    print(f"\n  执行计划 ({len(plan.steps)} steps):")
    for step in plan.steps:
        deps = f"依赖: Step{step.depends_on}" if step.depends_on else "无依赖"
        print(f"\n  Step {step.id}: {step.description}")
        print(f"         Skill: {step.skill_name} | {deps}")

    # 显示并行分组
    if plan.parallel_groups:
        print(f"\n  并行分组:")
        for i, group in enumerate(plan.parallel_groups, 1):
            print(f"  Group {i}: Step{[s.id for s in group]}")


# ============================================================
# Demo 4: 代码执行
# ============================================================

def demo_code_executor():
    print("\n" + "=" * 60)
    print("Demo 4: 代码执行能力 (code_executor skill)")
    print("=" * 60)

    from core.skill.skill_registry import SkillRegistry

    registry = SkillRegistry()
    code_skill = registry.get("code_executor")

    test_code = """
import sys
from pathlib import Path
axis_root = Path('E:/Axis')
src_dir = axis_root / 'src'

print('=== Axis 项目结构 ===')
for item in sorted(axis_root.iterdir()):
    if item.is_dir() and not item.name.startswith('.') and not item.name.startswith('__'):
        py_count = len(list(item.rglob('*.py'))) if item.is_dir() else 0
        print(f'  [DIR]  {item.name}/  ({py_count} .py)')

print()
core_modules = ['brain', 'intent', 'memory', 'planner', 'skill']
for mod in core_modules:
    mod_path = axis_root / 'src' / 'core' / mod
    if mod_path.exists():
        files = [f.name for f in mod_path.glob('*.py') if not f.name.startswith('__')]
        print(f'  [core/{mod}]  {\" | \".join(files)}')
"""

    print("  执行: 分析 Axis 项目结构")
    result = code_skill.handler({"code": test_code})
    stdout = result.get("output", result.get("error", ""))
    print(f"\n  输出:\n{stdout[:500]}")


# ============================================================
# Demo 5: 增强版 code_executor (目录分析 + Git + 代码搜索)
# ============================================================

def demo_code_executor_enhanced():
    from core.skill.skill_registry import SkillRegistry
    print("\n" + "=" * 60)
    print("Demo 5: 增强版 code_executor (目录 + Git + 搜索)")
    print("=" * 60)

    registry = SkillRegistry()
    ce = registry.get("code_executor")

    # 5a: 目录分析
    print("\n  [5a] 目录结构分析")
    r = ce.handler({"operation": "analyze_directory", "path": "E:/Axis/src/core", "max_depth": 2})
    print(f"  {r.get('summary')}")
    for line in r.get("tree", "").splitlines()[:15]:
        print(f"  {line}")

    # 5b: Git 操作
    print("\n  [5b] Git 仓库状态")
    git_path = str(project_root)
    r2 = ce.handler({"operation": "git", "git_command": "status", "path": git_path})
    if r2["success"]:
        print(f"  Branch: {r2['branch']} | Dirty: {r2['is_dirty']} | {r2['summary']}")
        if r2.get("staged"):
            print(f"  Staged: {', '.join(r2['staged'][:3])}")
        if r2.get("unstaged"):
            print(f"  Modified: {', '.join(r2['unstaged'][:3])}")
        if r2.get("untracked"):
            print(f"  Untracked: {', '.join(r2['untracked'][:3])}")
    else:
        print(f"  Error: {r2.get('error')}")

    # 5c: Git log
    print("\n  [5c] Git 提交历史")
    r3 = ce.handler({"operation": "git", "git_command": "log", "path": workspace, "git_args": {"n": 3, "oneline": True}})
    if r3["success"]:
        for c in r3.get("commits", [])[:3]:
            print(f"  {c['hash']}  {c['message']}")

    # 5d: 代码搜索
    print("\n  [5d] 代码搜索 (搜索 'class Intent')")
    r4 = ce.handler({"operation": "search_code", "pattern": "class Intent", "search_path": "E:/Axis/src", "file_pattern": "*.py"})
    print(f"  {r4.get('summary')}")
    for f, matches in list(r4.get("matches_by_file", {}).items())[:3]:
        for m in matches[:2]:
            print(f"  {f}:{m['line']} | {m['content'][:60]}")


# ============================================================
# Demo 5: Skill Registry 全景
# ============================================================

def demo_skill_registry():
    print("\n" + "=" * 60)
    print("Demo 5: Skill Registry 全景 (12 个内置 skill)")
    print("=" * 60)

    from core.skill.skill_registry import SkillRegistry

    registry = SkillRegistry()
    skills = registry.list_all()

    print(f"\n  共 {len(skills)} 个 skill:\n")
    for skill in sorted(skills, key=lambda s: s.name):
        desc = (skill.description or "")[:50]
        status = "✅" if skill.status.value == "active" else f"⚠️ {skill.status.value}"
        print(f"  {status}  {skill.name:20s}  {desc}")


# ============================================================
# Main
# ============================================================

def main():
    print("╔══════════════════════════════════════════════════════════╗")
    print("║         Axis Coding Agent - 编程应用 Demo              ║")
    print("║                                                          ║")
    print("║  四大能力:                                              ║")
    print("║  1. 项目上下文记忆 (ChromaDB + Ollama BGE-m3)         ║")
    print("║  2. 意图理解 (MiniMax M2.7)                            ║")
    print("║  3. 任务规划与并行执行 (asyncio.gather)                 ║")
    print("║  4. 代码执行与工具编排 (Skill Registry)                 ║")
    print("╚══════════════════════════════════════════════════════════╝")

    demo_skill_registry()
    demo_memory()
    demo_intent()
    asyncio.run(demo_planner())
    demo_code_executor()
    demo_code_executor_enhanced()

    print("\n" + "=" * 60)
    print("Demo 完成!")
    print("=" * 60)
    print("""
下一步:
  1. python scripts/run_poc.py  → 交互式 POC
  2. 给 VectorMemory 添加 Axis 代码库索引 → 代码级上下文感知
  3. 完善 Intent Engine → 更精准地路由编程类请求
    """)


if __name__ == "__main__":
    main()
