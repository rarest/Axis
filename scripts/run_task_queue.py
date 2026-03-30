"""
TaskQueue 交互式执行脚本

使用方式：

    # 交互式输入任务
    python scripts/run_task_queue.py

    # 从文件加载任务
    python scripts/run_task_queue.py tasks.txt
    python scripts/run_task_queue.py tasks.json

任务文件格式：
    # tasks.txt（每行一个任务）
    搜索 AI 最新新闻
    用 Python 写一个快速排序
    分析 ./src/core 目录

    # tasks.json
    [
        {"task": "搜索 AI 最新新闻"},
        {"task": "写一个快速排序"},
        {"task": "分析目录", "critical": true}
    ]
"""

import sys
import asyncio
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from dotenv import load_dotenv

load_dotenv(dotenv_path=str(project_root / ".env"), override=True)


async def run_from_tasks(tasks: list):
    from core.task_queue import TaskQueue
    from core.goal_agent import GoalAgent
    from core.planner.task_planner import TaskPlanner
    from core.skill.skill_registry import SkillRegistry
    from core.intent.intent_engine import IntentEngine

    print(f"[TaskQueue] Loaded {len(tasks)} tasks")
    print()

    registry = SkillRegistry()
    planner = TaskPlanner()
    intent_engine = IntentEngine()

    goal_agent = GoalAgent(
        planner=planner,
        skill_registry=registry,
        intent_engine=intent_engine,
        max_retries=1,
        max_steps=20,
    )

    queue = TaskQueue(
        goal_agent,
        stop_on_first_failure=False,
        max_recovery_attempts=2,
    )

    report = await queue.run(tasks, verbose=True)
    return report


async def interactive():
    print("=" * 60)
    print("  Axis TaskQueue - 任务清单执行器")
    print("=" * 60)
    print()
    print("输入任务清单（每行一个，输入空行结束）：")
    print("(示例: 搜索 AI 新闻 | 用 Python 写快速排序 | 分析目录结构)")
    print()

    tasks = []
    while True:
        try:
            line = input(f"[{len(tasks)}] ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not line:
            break
        tasks.append(line)

    if not tasks:
        print("No tasks. Goodbye.")
        return

    report = await run_from_tasks(tasks)

    print("\n" + "=" * 60)
    print("Final Result")
    print("=" * 60)
    print(f"  Completed: {report.completed_tasks}/{report.total_tasks}")
    print(f"  Failed:    {report.failed_tasks}")
    print(f"  Duration:  {report.total_duration_ms / 1000:.1f}s")
    print(f"  Success:   {report.success_rate:.0%}")


async def from_file(filepath: str):
    path = Path(filepath)
    if not path.exists():
        print(f"File not found: {filepath}")
        return

    tasks = []
    if path.suffix == ".json":
        import json
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            if all(isinstance(d, dict) for d in data):
                tasks = [d.get("task", d.get("description", "")) for d in data]
            else:
                tasks = [str(d) for d in data]
    else:
        with open(path, "r", encoding="utf-8") as f:
            tasks = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    print("=" * 60)
    print(f"  Axis TaskQueue - File: {filepath}")
    print("=" * 60)
    report = await run_from_tasks(tasks)

    print("\n" + "=" * 60)
    print("Final Result")
    print("=" * 60)
    print(f"  Completed: {report.completed_tasks}/{report.total_tasks}")
    print(f"  Failed:    {report.failed_tasks}")
    print(f"  Duration:  {report.total_duration_ms / 1000:.1f}s")
    print(f"  Success:   {report.success_rate:.0%}")


async def demo():
    """内置演示任务"""
    tasks = [
        "搜索 AI 最新新闻",
        "用 Python 写一个快速排序",
        "分析 ./src/core 目录的代码结构",
    ]
    print("=" * 60)
    print("  Axis TaskQueue - Demo Mode")
    print("=" * 60)
    report = await run_from_tasks(tasks)

    print("\n" + "=" * 60)
    print("Final Result")
    print("=" * 60)
    print(f"  Completed: {report.completed_tasks}/{report.total_tasks}")
    print(f"  Failed:    {report.failed_tasks}")
    print(f"  Duration:  {report.total_duration_ms / 1000:.1f}s")
    print(f"  Success:   {report.success_rate:.0%}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Axis TaskQueue")
    parser.add_argument("file", nargs="?", help="Task file (.txt or .json)")
    parser.add_argument("--demo", action="store_true", help="Run demo tasks")
    args = parser.parse_args()

    if args.demo:
        asyncio.run(demo())
    elif args.file:
        asyncio.run(from_file(args.file))
    else:
        asyncio.run(interactive())


if __name__ == "__main__":
    main()
