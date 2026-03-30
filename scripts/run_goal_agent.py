"""
GoalAgent Demo - 自主目标执行演示

使用方式：
    python scripts/run_goal_agent.py

输入一个大目标，GoalAgent 自动制定计划并连续执行，
遇到问题主动解决，一项完成后继续下一项。

按 Ctrl+C 可随时终止。
"""

import sys
import asyncio
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from dotenv import load_dotenv

load_dotenv(dotenv_path=str(project_root / ".env"), override=True)


async def main():
    from core.goal_agent import GoalAgent
    from core.planner.task_planner import TaskPlanner
    from core.skill.skill_registry import SkillRegistry
    from core.intent.intent_engine import IntentEngine

    print("=" * 60)
    print("  Axis GoalAgent - 自主目标执行")
    print("=" * 60)
    print()
    print("给一个大目标，Axis 自动制定计划并连续执行。")
    print("遇到问题会自动尝试修复，完成后继续下一步。")
    print()
    print("示例目标：")
    print("  - 搜索 AI 最新新闻，并把结果存到记忆")
    print("  - 分析 ./src/core 目录的代码结构")
    print("  - 用 Python 写一个快速排序算法")
    print()

    registry = SkillRegistry()
    planner = TaskPlanner()
    intent_engine = IntentEngine()

    agent = GoalAgent(
        planner=planner,
        skill_registry=registry,
        intent_engine=intent_engine,
        max_retries=2,
        max_steps=30,
    )

    while True:
        try:
            print("-" * 40)
            goal = input("\n[You] 请输入目标（或 quit 退出）: ").strip()
            if not goal:
                continue
            if goal.lower() in ("quit", "exit", "q"):
                print("[Axis] 再见！")
                break

            print()
            report = await agent.run(goal, verbose=True)

            print(f"\n[Axis] 执行完成:")
            print(f"  状态: {report.status.value}")
            print(f"  完成: {report.completed_steps}/{report.total_steps} 步")
            print(f"  耗时: {report.total_duration_ms / 1000:.1f}s")

            if report.failed_steps > 0:
                print(f"  失败: {report.failed_steps} 步")
                for err in report.all_errors[:3]:
                    print(f"    - {err[:80]}")

        except KeyboardInterrupt:
            print("\n[Axis] 已终止")
            break


if __name__ == "__main__":
    asyncio.run(main())
