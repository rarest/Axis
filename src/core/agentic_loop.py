"""
Agentic Loop - 自主任务执行循环

核心思想：
  传统 Pipeline: Intent → Plan → Execute → Return
  Agentic Loop:  Intent → Plan → Execute → Reflect → Consolidate → Return

三个关键机制：
1. Reflection（反思）: 执行结果好不好？是否需要重试或调整？
2. Consolidation（记忆固化）: 把成功的执行路径写回 VectorMemory
3. Self-Correction（自我纠正）: 如果结果不好，尝试备用方案

使用方式:
    loop = AgenticLoop()
    result = await loop.run("帮我分析 ./src/core/planner 目录的代码结构")
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional  # noqa: F401
from enum import Enum


# ============================================================
# Agentic Loop Enums
# ============================================================

class ExecutionStatus(Enum):
    """执行状态"""
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    RETRY = "retry"
    ABORTED = "aborted"


@dataclass
class StepResult:
    """单步执行结果"""
    step_id: str
    skill_name: str
    status: ExecutionStatus
    output: Any = None
    error: str = ""
    duration_ms: float = 0.0
    reflection: str = ""


@dataclass
class TaskResult:
    """完整任务结果"""
    task: str
    status: ExecutionStatus
    steps: List[StepResult] = field(default_factory=list)
    final_output: Any = None
    total_duration_ms: float = 0.0
    reflections: List[str] = field(default_factory=list)
    memory_written: bool = False
    improvement_notes: str = ""


# ============================================================
# Reflection Engine
# ============================================================

class ReflectionEngine:
    """
    反思引擎 - 判断执行结果质量
    """

    def __init__(self):
        self.max_retries = 2

    def assess_step(self, step_result: StepResult) -> str:
        """
        评估单步执行质量

        Returns:
            "good" | "bad" | "retry" | "abort"
        """
        if step_result.status == ExecutionStatus.SUCCESS:
            if not step_result.output:
                return "bad"
            return "good"

        if step_result.status == ExecutionStatus.FAILED:
            return "abort"

        if step_result.status == ExecutionStatus.PARTIAL:
            if step_result.output:
                return "good"
            return "retry"

        return "retry"

    def should_retry(self, step_result: StepResult, attempt: int) -> bool:
        """是否应该重试"""
        if attempt >= self.max_retries:
            return False
        assessment = self.assess_step(step_result)
        return assessment in ("retry", "bad")

    def generate_reflection(self, step_result: StepResult, attempt: int) -> str:
        """生成反思文本"""
        assessment = self.assess_step(step_result)

        if assessment == "good":
            return f"Step {step_result.step_id} ({step_result.skill_name}) 执行成功，输出质量良好"
        elif assessment == "bad":
            return f"Step {step_result.step_id} ({step_result.skill_name}) 执行成功但输出为空，可能需要调整参数"
        elif assessment == "retry":
            return f"Step {step_result.step_id} ({step_result.skill_name}) 需要重试 (attempt {attempt+1}/{self.max_retries})"
        elif assessment == "abort":
            return f"Step {step_result.step_id} ({step_result.skill_name}) 失败: {step_result.error[:100]}"

        return f"Step {step_result.step_id} 状态: {step_result.status.value}"

    def global_reflection(self, task_result: TaskResult) -> str:
        """对整个任务做全局反思"""
        n_steps = len(task_result.steps)
        n_success = sum(1 for s in task_result.steps if s.status == ExecutionStatus.SUCCESS)
        n_failed = sum(1 for s in task_result.steps if s.status == ExecutionStatus.FAILED)

        if n_failed == 0:
            return f"任务全部成功 ({n_success} steps)"
        elif n_failed < n_steps / 2:
            return f"部分失败 ({n_failed}/{n_steps} steps)，建议检查失败的步骤"
        else:
            return f"大量失败 ({n_failed}/{n_steps} steps)，建议重新设计执行计划"


# ============================================================
# Memory Consolidation
# ============================================================

class MemoryConsolidator:
    """
    记忆固化引擎 - 把成功执行的结果写入 VectorMemory
    """

    def __init__(self, memory_store=None):
        self.memory = memory_store

    def should_consolidate(self, task_result: TaskResult) -> bool:
        """判断是否需要固化记忆"""
        if task_result.status == ExecutionStatus.FAILED:
            return False
        if not task_result.steps:
            return False
        return True

    def consolidate(self, task_result: TaskResult, query: str) -> Dict[str, Any]:
        """固化任务执行结果到 VectorMemory"""
        if not self.should_consolidate(task_result):
            return {"consolidated": False, "reason": "not needed or failed"}

        if not self.memory:
            return {"consolidated": False, "reason": "no memory store"}

        step_summaries = []
        for step in task_result.steps:
            if step.output:
                output_str = str(step.output)[:200]
                step_summaries.append(f"Step {step.step_id} [{step.skill_name}]: {output_str}")

        memory_content = f"## 任务执行记录\n\n**原始任务**: {task_result.task}\n\n"
        memory_content += f"**执行状态**: {task_result.status.value}\n\n"
        memory_content += f"**执行步骤**:\n" + "\n".join(f"- {s}" for s in step_summaries) + "\n\n"
        memory_content += f"**反思**: {task_result.improvement_notes or '无'}\n"

        try:
            entry = self.memory.add(
                content=memory_content,
                category="execution_log",
                tags=["execution", task_result.task[:20]],
                metadata={
                    "task": task_result.task,
                    "status": task_result.status.value,
                    "n_steps": str(len(task_result.steps)),
                }
            )
            return {
                "consolidated": True,
                "memory_id": entry.id,
                "content_length": len(memory_content),
            }
        except Exception as e:
            return {"consolidated": False, "reason": str(e)}


# ============================================================
# Agentic Loop
# ============================================================

class AgenticLoop:
    """
    Agentic Loop - 自主任务执行循环

    核心流程:
        1. Intent Parse (理解任务)
        2. Plan (规划步骤)
        3. Execute (执行步骤，支持重试)
        4. Reflect (反思执行质量)
        5. Consolidate (记忆固化)
        6. Return (返回结果)
    """

    def __init__(
        self,
        planner=None,
        skill_registry=None,
        memory_store=None,
        intent_engine=None,
    ):
        self.planner = planner
        self.skill_registry = skill_registry
        self.memory = memory_store
        self.intent_engine = intent_engine

        self.reflection_engine = ReflectionEngine()
        self.consolidator = MemoryConsolidator(memory_store)

    async def run(self, task: str, context: Dict[str, Any] = None) -> TaskResult:
        """
        执行完整 Agentic Loop

        Args:
            task: 用户任务描述
            context: 额外上下文

        Returns:
            TaskResult
        """
        t0 = time.time()
        context = context or {}
        steps: List[StepResult] = []
        reflections: List[str] = []

        # 1. Intent Parse
        intent = None
        if self.intent_engine:
            try:
                intent = self.intent_engine.parse(task)
                reflections.append(
                    f"意图识别: {intent.intent_type} / {intent.action} (conf={intent.confidence:.2f})"
                )
            except Exception as e:
                reflections.append(f"意图识别失败: {e}")

        # 2. Plan
        plan = None
        if self.planner:
            try:
                plan = self.planner.plan(task)
                reflections.append(f"执行计划: {len(plan.steps)} steps")
            except Exception as e:
                reflections.append(f"规划失败: {e}")
                return TaskResult(
                    task=task,
                    status=ExecutionStatus.FAILED,
                    reflections=reflections,
                    total_duration_ms=(time.time() - t0) * 1000,
                )

        if not plan or not plan.steps:
            return TaskResult(
                task=task,
                status=ExecutionStatus.SUCCESS,
                final_output="无执行计划",
                reflections=reflections + ["无步骤可执行"],
                total_duration_ms=(time.time() - t0) * 1000,
            )

        # 3. Execute + Reflect (逐步)
        for step in plan.steps:
            step_result = await self._execute_step(step, context)
            steps.append(step_result)

            reflection = self.reflection_engine.generate_reflection(step_result, attempt=0)
            step_result.reflection = reflection
            reflections.append(reflection)

            if step_result.status == ExecutionStatus.FAILED:
                reflections.append(f"步骤 {step.id} 失败，终止执行")
                break

        # 4. Consolidate
        overall_status = self._compute_overall_status(steps)
        improvement_notes = self.reflection_engine.global_reflection(
            TaskResult(task=task, status=overall_status, steps=steps)
        )
        reflections.append(improvement_notes)

        task_result = TaskResult(
            task=task,
            status=overall_status,
            steps=steps,
            final_output=self._extract_final_output(steps),
            reflections=reflections,
            total_duration_ms=(time.time() - t0) * 1000,
            improvement_notes=improvement_notes,
        )

        consolidation_result = self.consolidator.consolidate(task_result, task)
        task_result.memory_written = consolidation_result.get("consolidated", False)

        if consolidation_result.get("consolidated"):
            reflections.append(
                f"记忆固化成功 (id={str(consolidation_result.get('memory_id', ''))[:8]})"
            )

        return task_result

    async def _execute_step(self, step, context: Dict[str, Any]) -> StepResult:
        """执行单个步骤"""
        t0 = time.time()

        if not self.skill_registry:
            return StepResult(
                step_id=str(step.id),
                skill_name=step.skill_name or "unknown",
                status=ExecutionStatus.FAILED,
                error="No skill registry",
                duration_ms=(time.time() - t0) * 1000,
            )

        skill = self.skill_registry.get(step.skill_name)
        if not skill:
            return StepResult(
                step_id=str(step.id),
                skill_name=step.skill_name or "unknown",
                status=ExecutionStatus.FAILED,
                error=f"Skill not found: {step.skill_name}",
                duration_ms=(time.time() - t0) * 1000,
            )

        params = {}
        if hasattr(step, "input_params") and step.input_params:
            params.update(step.input_params)

        # 操作名验证：如果 skill 有 INPUT_SCHEMA，检查 operation 是否在 enum 中
        operation = params.get("operation", "")
        skill_name = step.skill_name
        if hasattr(skill, "input_schema"):
            schema = getattr(skill, "input_schema", {})
            enum_ops = schema.get("properties", {}).get("operation", {}).get("enum", [])
            if enum_ops and operation and operation not in enum_ops:
                # 尝试模糊匹配
                matched = self._match_operation(operation, enum_ops)
                if matched:
                    params["operation"] = matched
                    operation = matched
                else:
                    return StepResult(
                        step_id=str(step.id),
                        skill_name=skill_name,
                        status=ExecutionStatus.FAILED,
                        error=f"Unsupported operation '{operation}' for skill '{skill_name}'. Available: {enum_ops}",
                        duration_ms=(time.time() - t0) * 1000,
                    )

        try:
            result = skill.handler(params)
            duration_ms = (time.time() - t0) * 1000

            if isinstance(result, dict):
                if result.get("success") is False:
                    status = ExecutionStatus.FAILED
                    error = result.get("error", "unknown error")
                    output = None
                else:
                    status = ExecutionStatus.SUCCESS
                    output = result
                    error = ""
            else:
                status = ExecutionStatus.SUCCESS
                output = result
                error = ""

            return StepResult(
                step_id=str(step.id),
                skill_name=step.skill_name,
                status=status,
                output=output,
                error=error,
                duration_ms=duration_ms,
            )

        except Exception as e:
            return StepResult(
                step_id=str(step.id),
                skill_name=step.skill_name,
                status=ExecutionStatus.FAILED,
                error=str(e)[:200],
                duration_ms=(time.time() - t0) * 1000,
            )

    def _match_operation(self, requested: str, available: list) -> Optional[str]:
        """模糊匹配操作名"""
        # 精确匹配
        if requested in available:
            return requested

        # 子串匹配
        for op in available:
            if requested.lower() in op.lower() or op.lower() in requested.lower():
                return op

        # 常见别名映射
        alias_map = {
            "list_directory": "list",
            "read_file": "read",
            "write_file": "write",
            "search_files": "search",
            "analyze_directory_structure": "list",
            "create_directory": "write",
        }
        if requested in alias_map and alias_map[requested] in available:
            return alias_map[requested]

        return None

    def _compute_overall_status(self, steps: List[StepResult]) -> ExecutionStatus:
        """计算整体执行状态"""
        if not steps:
            return ExecutionStatus.SUCCESS
        failed = sum(1 for s in steps if s.status == ExecutionStatus.FAILED)
        partial = sum(1 for s in steps if s.status == ExecutionStatus.PARTIAL)
        n = len(steps)

        if failed == 0 and partial == 0:
            return ExecutionStatus.SUCCESS
        elif failed == n:
            return ExecutionStatus.FAILED
        elif failed == 0:
            return ExecutionStatus.PARTIAL
        elif failed <= n / 2:
            return ExecutionStatus.PARTIAL
        else:
            return ExecutionStatus.FAILED

    def _extract_final_output(self, steps: List[StepResult]) -> Any:
        """提取最终输出"""
        for step in reversed(steps):
            if step.output and step.status in (ExecutionStatus.SUCCESS, ExecutionStatus.PARTIAL):
                return step.output
        return None


# ============================================================
# Demo
# ============================================================

async def demo():
    """演示 Agentic Loop"""
    print("=" * 60)
    print("Agentic Loop Demo")
    print("=" * 60)

    from core.skill.skill_registry import SkillRegistry
    from core.planner.task_planner import TaskPlanner
    from core.intent.intent_engine import IntentEngine
    from dotenv import load_dotenv
    from pathlib import Path

    load_dotenv(dotenv_path=Path("E:/Axis/.env"), override=True)

    registry = SkillRegistry()
    planner = TaskPlanner()
    intent_engine = IntentEngine()

    loop = AgenticLoop(
        planner=planner,
        skill_registry=registry,
        intent_engine=intent_engine,
        memory_store=None,
    )

    test_tasks = [
        "帮我分析 ./src/core/planner 目录的代码结构",
    ]

    for task in test_tasks:
        print(f"\n{'='*60}")
        print(f"任务: {task}")
        print(f"{'='*60}")

        result = await loop.run(task)

        print(f"\n状态: {result.status.value}")
        print(f"耗时: {result.total_duration_ms:.0f}ms")
        print(f"记忆固化: {'是' if result.memory_written else '否'}")

        print(f"\n反思:")
        for r in result.reflections:
            print(f"  - {r}")

        if result.steps:
            print(f"\n执行步骤:")
            for step in result.steps:
                icon = "OK" if step.status == ExecutionStatus.SUCCESS else "FAIL"
                print(f"  [{icon}] [{step.step_id}] {step.skill_name} ({step.duration_ms:.0f}ms)")
                if step.error:
                    print(f"      Error: {step.error[:80]}")


if __name__ == "__main__":
    asyncio.run(demo())
