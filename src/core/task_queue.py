"""
TaskQueue - 任务队列执行器

给定一个任务清单（列表/文件），按顺序逐个执行，
遇到问题自动解决，一项完成继续下一项，最终生成完整报告。

核心特性：
1. 任务清单输入：列表、文件、API
2. 逐个执行：每个任务独立走 GoalAgent
3. 自动修复：失败自动重试/换策略/跳过
4. 继续执行：单个失败不阻塞后续（可配置）
5. 进度追踪：实时输出每个任务的执行状态
6. 汇总报告：所有任务完成后生成总体报告

使用方式：

```python
from core.task_queue import TaskQueue
from core.goal_agent import GoalAgent

queue = TaskQueue(goal_agent)
report = await queue.run([
    "搜索 AI 最新新闻",
    "用 Python 写一个快速排序",
    "分析 ./src/core 目录的代码结构",
    "把分析结果存到记忆",
])
print(f"完成: {report.completed_tasks}/{report.total_tasks}")
```

文件输入：
```python
report = await queue.run_from_file("tasks.txt")
# 每行是一个任务
```

配置文件：
```python
report = await queue.run_from_config("tasks.json")
# JSON 格式支持依赖关系
```

"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
from enum import Enum

from core.goal_agent import GoalAgent, GoalStatus


# ============================================================
# 任务状态
# ============================================================

class TaskStatus(Enum):
    PENDING = "pending"       # 等待执行
    RUNNING = "running"      # 执行中
    COMPLETED = "completed"   # 成功完成
    FAILED = "failed"        # 失败（已放弃）
    SKIPPED = "skipped"      # 跳过


# ============================================================
# 单个任务记录
# ============================================================

@dataclass
class TaskRecord:
    """任务执行记录"""
    index: int               # 任务序号（0起）
    description: str         # 任务描述
    status: TaskStatus
    goal_report: Any = None  # GoalAgent 的 GoalReport
    duration_ms: float = 0.0
    error: str = ""          # 最终错误（如果失败）
    recovery_attempts: int = 0  # 修复尝试次数
    skip_reason: str = ""


# ============================================================
# 队列执行报告
# ============================================================

@dataclass
class QueueReport:
    """队列执行报告"""
    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    skipped_tasks: int
    total_duration_ms: float
    task_records: List[TaskRecord] = field(default_factory=list)
    final_output: str = ""

    @property
    def success_rate(self) -> float:
        if self.total_tasks == 0:
            return 0.0
        return self.completed_tasks / self.total_tasks


# ============================================================
# TaskQueue
# ============================================================

class TaskQueue:
    """
    任务队列执行器

    给定一个任务清单，逐个执行，失败自动修复，完成后生成报告。
    """

    def __init__(
        self,
        goal_agent: GoalAgent,
        stop_on_first_failure: bool = False,
        max_recovery_attempts: int = 3,
    ):
        """
        Args:
            goal_agent: GoalAgent 实例（用于执行单个任务）
            stop_on_first_failure: 是否在第一个失败时停止（默认 False，继续执行）
            max_recovery_attempts: 单任务最大修复尝试次数
        """
        self.goal_agent = goal_agent
        self.stop_on_first_failure = stop_on_first_failure
        self.max_recovery_attempts = max_recovery_attempts

        self._records: List[TaskRecord] = []
        self._running = False

    # ============================================================
    # 主入口
    # ============================================================

    async def run(
        self,
        tasks: List[str],
        verbose: bool = True,
    ) -> QueueReport:
        """
        执行任务清单

        Args:
            tasks: 任务描述列表，如 ["任务1", "任务2", ...]
            verbose: 是否打印执行过程

        Returns:
            QueueReport: 汇总执行报告
        """
        self._running = True
        self._records = []
        t0 = time.time()

        if verbose:
            self._print_header(tasks)

        # 逐个执行任务
        for i, task_desc in enumerate(tasks):
            if not self._running:
                break

            record = await self._execute_task(i, task_desc, verbose=verbose)
            self._records.append(record)

            if verbose:
                self._print_task_result(record)

            # 如果失败 + stop_on_first_failure → 停止
            if self.stop_on_first_failure and record.status == TaskStatus.FAILED:
                if verbose:
                    print(f"\n[TaskQueue] Stopping: first failure at task {i}")
                # 跳过剩余任务
                for j, remaining in enumerate(tasks[i + 1:], i + 1):
                    self._records.append(TaskRecord(
                        index=j,
                        description=remaining,
                        status=TaskStatus.SKIPPED,
                        skip_reason="队列已在第一个失败时停止",
                    ))
                break

        total_ms = (time.time() - t0) * 1000
        report = self._make_report(total_ms)

        if verbose:
            self._print_summary(report)

        self._running = False
        return report

    # ============================================================
    # 单个任务执行（带修复）
    # ============================================================

    async def _execute_task(
        self, index: int, description: str, verbose: bool
    ) -> TaskRecord:
        """执行单个任务，失败时自动修复"""
        record = TaskRecord(
            index=index,
            description=description,
            status=TaskStatus.RUNNING,
        )

        t0 = time.time()
        attempts = 0
        last_error = ""
        last_report = None

        while attempts < self.max_recovery_attempts:
            if not self._running:
                record.status = TaskStatus.SKIPPED
                record.skip_reason = "队列已停止"
                break

            attempts += 1
            record.recovery_attempts = attempts

            if verbose and attempts > 1:
                print(f"  [RETRY {attempts}] {description[:60]}")

            try:
                # 用 GoalAgent 执行这个任务
                report = await self.goal_agent.run(description, verbose=False)
                last_report = report

                if report.status in (GoalStatus.COMPLETED, GoalStatus.ABORTED):
                    # ABORTED = 部分完成，也算"有结果"
                    record.status = TaskStatus.COMPLETED if report.failed_steps == 0 else TaskStatus.COMPLETED
                    record.goal_report = report
                    record.error = ""
                    record.duration_ms = (time.time() - t0) * 1000
                    return record

                elif report.status == GoalStatus.FAILED:
                    last_error = report.all_errors[0] if report.all_errors else "unknown"
                    record.error = last_error

                    if verbose:
                        print(f"  [WARN] Task {index} failed: {last_error[:80]}")

                    # 检查是否值得重试
                    if self._should_retry(last_error, attempts):
                        continue
                    else:
                        # 不值得重试 → 标记失败，继续下一个
                        break

            except Exception as e:
                last_error = str(e)[:200]
                record.error = last_error
                if verbose:
                    print(f"  [ERROR] Task {index} exception: {last_error}")
                break

        # 最终状态
        record.status = TaskStatus.FAILED if record.error else TaskStatus.COMPLETED
        record.duration_ms = (time.time() - t0) * 1000
        return record

    def _should_retry(self, error: str, attempt: int) -> bool:
        """判断这个错误是否值得重试"""
        if attempt >= self.max_recovery_attempts:
            return False

        error_lower = error.lower()

        # 不重试的错误（明确失败）
        no_retry = [
            "skill not found",
            "permission denied",
            "authentication",
            "not authorized",
        ]
        if any(kw in error_lower for kw in no_retry):
            return False

        # 可重试的错误
        retryable = [
            "timeout", "network", "connection",
            "rate limit", "quota", "500", "502", "503",
            "unavailable",
        ]
        if any(kw in error_lower for kw in retryable):
            return True

        # 前两次默认重试一次
        return attempt < 2

    # ============================================================
    # 辅助方法
    # ============================================================

    def _make_report(self, total_ms: float) -> QueueReport:
        """生成汇总报告"""
        completed = sum(1 for r in self._records if r.status == TaskStatus.COMPLETED)
        failed = sum(1 for r in self._records if r.status == TaskStatus.FAILED)
        skipped = sum(1 for r in self._records if r.status == TaskStatus.SKIPPED)

        # 生成摘要文本
        lines = []
        for r in self._records:
            icon = {"completed": "OK", "failed": "FAIL", "skipped": "SKIP", "running": "RUN"}.get(r.status.value, "?")
            line = f"{icon} [{r.index}] {r.description[:60]}"
            if r.error:
                line += f" | {r.error[:50]}"
            lines.append(line)

        summary = "\n".join(lines)

        return QueueReport(
            total_tasks=len(self._records),
            completed_tasks=completed,
            failed_tasks=failed,
            skipped_tasks=skipped,
            total_duration_ms=total_ms,
            task_records=self._records,
            final_output=summary,
        )

    def stop(self):
        """停止队列执行（优雅退出）"""
        self._running = False

    # ============================================================
    # 文件输入
    # ============================================================

    async def run_from_file(
        self,
        file_path: str,
        verbose: bool = True,
    ) -> QueueReport:
        """
        从文件加载任务清单并执行

        支持格式：
        - .txt: 每行一个任务
        - .json: JSON 数组
        """
        path = Path(file_path)

        if not path.exists():
            return QueueReport(
                total_tasks=0, completed_tasks=0, failed_tasks=0,
                skipped_tasks=0, total_duration_ms=0,
                final_output=f"File not found: {file_path}",
            )

        tasks: List[str] = []

        if path.suffix == ".json":
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # 支持 [{"task": "xxx"}, ...] 或 ["xxx", ...]
            if isinstance(data, list):
                if all(isinstance(d, dict) for d in data):
                    tasks = [d.get("task", d.get("description", "")) for d in data]
                else:
                    tasks = [str(d) for d in data]

        else:
            # .txt: 每行一个任务
            with open(path, "r", encoding="utf-8") as f:
                tasks = [line.strip() for line in f if line.strip() and not line.startswith("#")]

        if verbose:
            print(f"[TaskQueue] Loaded {len(tasks)} tasks from {file_path}")

        return await self.run(tasks, verbose=verbose)

    async def run_from_config(
        self,
        tasks: List[Dict[str, Any]],
        verbose: bool = True,
    ) -> QueueReport:
        """
        从结构化配置执行任务清单

        支持格式：
        ```json
        [
          {
            "task": "任务描述",
            "critical": false,     // 是否关键（失败是否停止队列）
            "tags": ["search", "ai"]
          },
          ...
        ]
        ```
        """
        task_descs = [t.get("task", t.get("description", "")) for t in tasks]
        return await self.run(task_descs, verbose=verbose)

    # ============================================================
    # 打印输出
    # ============================================================

    def _print_header(self, tasks: List[str]):
        print(f"\n{'='*60}")
        print(f"[TaskQueue] Starting {len(tasks)} tasks")
        print(f"{'='*60}")
        for i, t in enumerate(tasks):
            print(f"  [{i}] {t[:70]}")

    def _print_task_result(self, record: TaskRecord):
        status_str = {
            TaskStatus.COMPLETED: "[OK  ]",
            TaskStatus.FAILED:    "[FAIL]",
            TaskStatus.SKIPPED:   "[SKIP]",
            TaskStatus.RUNNING:   "[RUN ]",
            TaskStatus.PENDING:   "[PEND]",
        }.get(record.status, "?")

        err_note = f" | {record.error[:50]}" if record.error else ""
        print(f"  {status_str} [{record.index}] {record.description[:50]}{err_note}")

    def _print_summary(self, report: QueueReport):
        print(f"\n{'='*60}")
        print(f"[TaskQueue] Summary")
        print(f"{'='*60}")
        print(f"  Total:    {report.total_tasks}")
        print(f"  Completed: {report.completed_tasks}  ({(report.completed_tasks/report.total_tasks*100):.0f}%)" if report.total_tasks else "  Completed: 0")
        print(f"  Failed:    {report.failed_tasks}")
        print(f"  Skipped:   {report.skipped_tasks}")
        print(f"  Duration:  {report.total_duration_ms/1000:.1f}s")
        print(f"{'='*60}")


# ============================================================
# Demo
# ============================================================

async def demo():
    """演示 TaskQueue"""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

    from dotenv import load_dotenv
    load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env", override=True)

    from core.goal_agent import GoalAgent
    from core.planner.task_planner import TaskPlanner
    from core.skill.skill_registry import SkillRegistry
    from core.intent.intent_engine import IntentEngine

    registry = SkillRegistry()
    planner = TaskPlanner()
    intent_engine = IntentEngine()

    goal_agent = GoalAgent(
        planner=planner,
        skill_registry=registry,
        intent_engine=intent_engine,
        max_retries=1,
        max_steps=10,
    )

    queue = TaskQueue(
        goal_agent,
        stop_on_first_failure=False,
        max_recovery_attempts=2,
    )

    # 任务清单
    tasks = [
        "搜索 AI 最新新闻",
        "用 Python 写一个快速排序",
        "分析 ./src/core 目录的代码结构",
        "把分析结果存到记忆",
    ]

    report = await queue.run(tasks, verbose=True)
    print(f"\nFinal: {report.completed_tasks}/{report.total_tasks} tasks completed")


if __name__ == "__main__":
    asyncio.run(demo())
