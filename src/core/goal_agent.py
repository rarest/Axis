"""
GoalAgent - 自主目标执行代理

给定一个大目标，自动完成以下循环：
    制定计划 → 执行步骤 → 遇到问题主动解决 → 继续下一个 → 直到完成

核心特性：
1. 持续执行：不等待用户输入，一步完成自动下一步
2. 主动解决问题：步骤失败时自动尝试修复（重试/替换/跳过）
3. 进度追踪：每步实时输出状态
4. 执行报告：完成后生成详细报告

使用方式：
    agent = GoalAgent(planner, registry, intent_engine, memory_store)
    report = await agent.run("帮我写一个博客系统")
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum

from core.planner.task_planner import TaskPlanner, TaskPlan, TaskStep, TaskStepStatus
from core.skill.skill_registry import SkillRegistry
from core.intent.intent_engine import IntentEngine
from core.agentic_loop import AgenticLoop, ExecutionStatus, StepResult


# ============================================================
# 任务状态
# ============================================================

class GoalStatus(Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


@dataclass
class StepExecution:
    """步骤执行记录"""
    step_id: int
    description: str
    skill_name: str
    status: TaskStepStatus
    attempt: int
    output: Any = None
    error: str = ""
    duration_ms: float = 0.0
    recovery_attempted: bool = False
    recovery_action: str = ""


@dataclass
class GoalReport:
    """执行报告"""
    goal: str
    status: GoalStatus
    total_steps: int
    completed_steps: int
    failed_steps: int
    skipped_steps: int
    total_duration_ms: float
    executions: List[StepExecution]
    final_output: Any = None
    all_errors: List[str] = field(default_factory=list)
    milestone_summary: str = ""


# ============================================================
# 问题修复策略
# ============================================================

class RecoveryStrategy(Enum):
    NONE = "none"
    RETRY_SAME = "retry_same"          # 同参数重试
    RETRY_SIMPLIFIED = "retry_simplified"  # 简化参数重试
    FALLBACK_SKILL = "fallback_skill"  # 换 skill
    SKIP_CONTINUE = "skip_continue"    # 跳过继续
    REPLAN = "replan"                  # 重新规划


# ============================================================
# GoalAgent
# ============================================================

class GoalAgent:
    """
    自主目标执行代理

    给定一个大目标，持续执行直到完成或失败。
    遇到问题时自动尝试修复策略，不等待用户干预。
    """

    def __init__(
        self,
        planner: TaskPlanner,
        skill_registry: SkillRegistry,
        intent_engine: Optional[IntentEngine] = None,
        memory_store=None,
        max_retries: int = 2,
        max_steps: int = 30,
    ):
        self.planner = planner
        self.registry = skill_registry
        self.intent_engine = intent_engine
        self.memory = memory_store

        # 配置
        self.max_retries = max_retries
        self.max_steps = max_steps  # 全局最大步数（防止死循环）
        self.step_max_retries = 2   # 单步最大重试次数

        # 内部状态
        self._executions: List[StepExecution] = []
        self._completed_steps: set = set()
        self._failed_step_ids: set = set()
        self._current_goal: str = ""

    # ============================================================
    # 主入口
    # ============================================================

    async def run(
        self,
        goal: str,
        verbose: bool = True,
    ) -> GoalReport:
        """
        执行大目标（完全自主，不等待用户）

        Args:
            goal: 大目标描述，如 "帮我写一个博客系统"
            verbose: 是否打印执行过程

        Returns:
            GoalReport: 执行报告
        """
        t0 = time.time()
        self._current_goal = goal
        self._executions = []
        self._completed_steps = set()
        self._failed_step_ids = set()

        if verbose:
            self._print_header(goal)

        # Step 1: 制定计划
        plan = self._plan(goal, verbose=verbose)
        if not plan or not plan.steps:
            return self._make_report(
                goal, GoalStatus.FAILED, t0,
                error="无法生成执行计划"
            )

        # Step 2: 执行所有步骤
        await self._execute_plan(plan, verbose=verbose)

        # Step 3: 生成报告
        report = self._make_report(goal, GoalStatus.RUNNING, t0)

        if verbose:
            self._print_report(report)

        return report

    # ============================================================
    # 制定计划
    # ============================================================

    def _plan(self, goal: str, verbose: bool = False) -> Optional[TaskPlan]:
        """制定执行计划"""
        if verbose:
            print("\n[PLAN] Creating execution plan...")

        try:
            plan = self.planner.plan(goal)
            if verbose:
                print(f"   Plan: {len(plan.steps)} steps")
                for step in plan.steps:
                    deps = f" (depends on {step.depends_on})" if step.depends_on else ""
                    print(f"   [{step.id}] {step.description} -> {step.skill_name}{deps}")
            return plan
        except Exception as e:
            print(f"   [ERROR] Planning failed: {e}")
            return None

    # ============================================================
    # 执行计划
    # ============================================================

    async def _execute_plan(self, plan: TaskPlan, verbose: bool = False):
        """持续执行所有计划步骤"""

        # 用拓扑排序分层，同层可以并行
        layers = self._compute_layers(plan)

        for layer_idx, layer in enumerate(layers):
            if verbose:
                print(f"\n{'='*60}")
                print(f"[LAYER {layer_idx + 1}/{len(layers)}] {len(layer)} steps")

            # 同层步骤：检查依赖，收集可执行的
            tasks_to_run = []
            for step in layer:
                if step.id in self._failed_step_ids:
                    # 已经明确失败的步骤，跳过其下游
                    if verbose:
                        print(f"  [SKIP][{step.id}] {step.description} - already failed")
                    self._executions.append(StepExecution(
                        step_id=step.id, description=step.description,
                        skill_name=step.skill_name, status=TaskStepStatus.SKIPPED,
                        attempt=0, error="前置步骤失败"
                    ))
                    continue

                if step.id in self._completed_steps:
                    if verbose:
                        print(f"  [DONE][{step.id}] {step.description} - already completed")
                    continue

                tasks_to_run.append(step)

            # 并行执行当前层（无依赖的步骤）
            if tasks_to_run:
                results = await asyncio.gather(
                    *[self._execute_step_with_recovery(step, verbose=verbose)
                      for step in tasks_to_run],
                    return_exceptions=True,
                )

                for result in results:
                    if isinstance(result, Exception):
                        continue
                    self._executions.append(result)

    # ============================================================
    # 单步执行（带自动修复）
    # ============================================================

    async def _execute_step_with_recovery(
        self, step: TaskStep, verbose: bool = False
    ) -> StepExecution:
        """执行单步，失败时自动尝试修复策略"""

        execution = StepExecution(
            step_id=step.id,
            description=step.description,
            skill_name=step.skill_name,
            status=TaskStepStatus.PENDING,
            attempt=1,
        )

        attempt = 1
        max_attempts = self.step_max_retries

        while attempt <= max_attempts:
            t0 = time.time()

            if verbose:
                retry_note = f" (retry {attempt})" if attempt > 1 else ""
                print(f"  [RUN ][{step.id}] {step.description}{retry_note}")

            # 执行步骤
            result = await self._do_execute_step(step)
            execution.duration_ms += (time.time() - t0) * 1000
            execution.output = result.output
            execution.error = result.error
            execution.attempt = attempt

            if result.status == ExecutionStatus.SUCCESS:
                execution.status = TaskStepStatus.COMPLETED
                self._completed_steps.add(step.id)
                if verbose:
                    print(f"  [OK  ][{step.id}] done ({execution.duration_ms:.0f}ms)")
                return execution

            # 执行失败 → 尝试修复
            if verbose:
                print(f"  [FAIL][{step.id}] {result.error[:80]}")

            if attempt < max_attempts:
                strategy = self._decide_recovery_strategy(
                    step, result.error, attempt
                )
                execution.recovery_attempted = True
                execution.recovery_action = strategy.value

                if verbose:
                    print(f"     [RECOVERY] {strategy.value}")

                step = self._apply_recovery_strategy(step, strategy)
                attempt += 1
            else:
                execution.status = TaskStepStatus.FAILED
                self._failed_step_ids.add(step.id)
                if verbose:
                    print(f"  [FAIL][{step.id}] permanently failed")
                return execution

        execution.status = TaskStepStatus.FAILED
        return execution

    async def _do_execute_step(self, step: TaskStep) -> StepResult:
        """实际执行单个步骤（直接调用 handler，绕过 registry.execute 的 enum bug）"""
        t0 = time.time()

        skill = self.registry.get(step.skill_name)
        if not skill:
            return StepResult(
                step_id=str(step.id),
                skill_name=step.skill_name,
                status=ExecutionStatus.FAILED,
                error=f"Skill not found: {step.skill_name}",
                duration_ms=0,
            )

        # 操作名验证 + 模糊匹配 + 自动换 skill
        params = dict(step.input_params)
        operation = params.get("operation", "")

        # 特殊处理 code_executor: code 参数为空 → 换 general_conversation
        if step.skill_name == "code_executor" and not params.get("code"):
            fallback_skill = self.registry.get("general_conversation")
            if fallback_skill:
                step = TaskStep(
                    id=step.id, description=step.description,
                    skill_name="general_conversation", input_params={"message": step.description},
                    depends_on=list(step.depends_on),
                )
                skill = fallback_skill

        if hasattr(skill, "input_schema"):
            schema = getattr(skill, "input_schema", {})
            enum_ops = schema.get("properties", {}).get("operation", {}).get("enum", [])
            if enum_ops and operation:
                matched = self._match_operation(operation, enum_ops)
                if not matched:
                    # 操作名不在 enum 中 → 尝试找支持该操作的 skill
                    alt_skill = self._find_skill_for_operation(operation)
                    if alt_skill:
                        # 换 skill，重新获取
                        skill = self.registry.get(alt_skill)
                        if skill:
                            params["operation"] = self._find_matching_op(operation, getattr(skill, "input_schema", {}))
                            step = TaskStep(
                                id=step.id, description=step.description,
                                skill_name=alt_skill, input_params=params,
                                depends_on=list(step.depends_on),
                            )
                    else:
                        return StepResult(
                            step_id=str(step.id),
                            skill_name=step.skill_name,
                            status=ExecutionStatus.FAILED,
                            error=f"Unsupported operation '{operation}' for {step.skill_name}. Available: {enum_ops}",
                            duration_ms=0,
                        )
                else:
                    params["operation"] = matched

        try:
            # 直接调用 handler（避开 SkillStatus enum 比较 bug）
            params = dict(step.input_params)
            result = skill.handler(params)

            # handler 可能返回 coroutine（异步）或直接结果
            if asyncio.iscoroutine(result):
                result = await result

            duration_ms = (time.time() - t0) * 1000

            # 统一结果格式
            if isinstance(result, dict):
                if result.get("success") is False:
                    return StepResult(
                        step_id=str(step.id),
                        skill_name=step.skill_name,
                        status=ExecutionStatus.FAILED,
                        error=result.get("error", "unknown"),
                        duration_ms=duration_ms,
                    )
                else:
                    return StepResult(
                        step_id=str(step.id),
                        skill_name=step.skill_name,
                        status=ExecutionStatus.SUCCESS,
                        output=result,
                        duration_ms=duration_ms,
                    )
            else:
                return StepResult(
                    step_id=str(step.id),
                    skill_name=step.skill_name,
                    status=ExecutionStatus.SUCCESS,
                    output=result,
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

    # ============================================================
    # 修复策略决策
    # ============================================================

    def _decide_recovery_strategy(
        self, step: TaskStep, error: str, attempt: int
    ) -> RecoveryStrategy:
        """
        根据错误类型决定修复策略

        优先级：
        1. 如果是 skill not found → 尝试 fallback skill
        2. 如果是参数问题 → 简化参数重试
        3. 如果是超时 → 重试一次
        4. 其他错误 → 尝试简化重试，再失败则跳过
        """
        error_lower = error.lower()

        if "not found" in error_lower or "不存在" in error:
            return RecoveryStrategy.FALLBACK_SKILL

        if "timeout" in error_lower or "超时" in error:
            return RecoveryStrategy.RETRY_SAME

        if "permission" in error_lower or "权限" in error:
            return RecoveryStrategy.SKIP_CONTINUE

        # 普通错误：先简化重试
        if attempt == 1:
            return RecoveryStrategy.RETRY_SIMPLIFIED
        else:
            return RecoveryStrategy.SKIP_CONTINUE

    def _apply_recovery_strategy(
        self, step: TaskStep, strategy: RecoveryStrategy
    ) -> TaskStep:
        """应用修复策略，返回修改后的 step"""

        new_step = TaskStep(
            id=step.id,
            description=step.description,
            skill_name=step.skill_name,
            input_params=dict(step.input_params),
            depends_on=list(step.depends_on),
        )

        if strategy == RecoveryStrategy.RETRY_SIMPLIFIED:
            # 简化参数：去掉可选参数，保留核心
            simplified = self._simplify_params(step.input_params)
            new_step.input_params = simplified

        elif strategy == RecoveryStrategy.FALLBACK_SKILL:
            # 找同类 fallback skill
            fallback = self._find_fallback_skill(step.skill_name)
            if fallback:
                new_step.skill_name = fallback

        # SKIP_CONTINUE 和 RETRY_SAME 不修改 step

        return new_step

    def _simplify_params(self, params: dict) -> dict:
        """简化参数，保留核心"""
        simplified = {}
        # 保留前两个参数（通常是 path 和 operation）
        keys = list(params.keys())[:2]
        for k in keys:
            simplified[k] = params[k]
        return simplified

    def _find_fallback_skill(self, skill_name: str) -> Optional[str]:
        """找同类 fallback skill"""
        fallback_map = {
            "web_search": "general_conversation",
            "calendar": "general_conversation",
            "email": "general_conversation",
            "code_executor": "general_conversation",
            "file_ops": "general_conversation",
        }
        return fallback_map.get(skill_name)

    def _match_operation(self, requested: str, available: list) -> Optional[str]:
        """模糊匹配操作名，解决 Planner LLM 生成不存在操作名的问题"""
        if requested in available:
            return requested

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
            "read_directory_structure": "list",
            "create_directory": "write",
        }
        if requested in alias_map and alias_map[requested] in available:
            return alias_map[requested]

        return None

    def _find_skill_for_operation(self, operation: str) -> Optional[str]:
        """找支持给定操作的 skill"""
        # 尝试从 skill registry 的 capability 列表里找
        for skill in self.registry.list_all():
            cap_list = getattr(skill, "capabilities", [])
            for cap in cap_list:
                if operation.lower() in cap.lower() or cap.lower() in operation.lower():
                    return skill.name
        return None

    def _find_matching_op(self, operation: str, schema: dict) -> str:
        """从 schema 里找最匹配的操作名"""
        enum_ops = schema.get("properties", {}).get("operation", {}).get("enum", [])
        for op in enum_ops:
            if operation.lower() in op.lower() or op.lower() in operation.lower():
                return op
        return enum_ops[0] if enum_ops else "list"

    # ============================================================
    # 辅助方法
    # ============================================================

    def _compute_layers(self, plan: TaskPlan) -> List[List[TaskStep]]:
        """拓扑分层：同层步骤可以并行，不同层有依赖顺序"""
        layers = []
        remaining = set(range(len(plan.steps)))
        completed: set = set()

        while remaining:
            # 找所有依赖都已完成（但还未执行的）步骤
            current_layer = []
            for sid in remaining:
                step = plan.steps[sid]
                if all(dep in completed for dep in step.depends_on):
                    current_layer.append(step)

            if not current_layer:
                # 环形依赖或其他异常，剩余全部作为一层
                current_layer = [plan.steps[sid] for sid in remaining]

            layers.append(current_layer)

            for step in current_layer:
                remaining.discard(step.id)
                completed.add(step.id)

        return layers

    def _make_report(
        self, goal: str, status: GoalStatus, t0: float, error: str = ""
    ) -> GoalReport:
        """生成执行报告"""
        completed = sum(1 for e in self._executions if e.status == TaskStepStatus.COMPLETED)
        failed = sum(1 for e in self._executions if e.status == TaskStepStatus.FAILED)
        skipped = sum(1 for e in self._executions if e.status == TaskStepStatus.SKIPPED)

        if error:
            status = GoalStatus.FAILED
        elif completed == len(self._executions):
            status = GoalStatus.COMPLETED
        elif failed > 0:
            status = GoalStatus.ABORTED

        return GoalReport(
            goal=goal,
            status=status,
            total_steps=len(self._executions),
            completed_steps=completed,
            failed_steps=failed,
            skipped_steps=skipped,
            total_duration_ms=(time.time() - t0) * 1000,
            executions=self._executions,
            all_errors=[e.error for e in self._executions if e.error],
        )

    # ============================================================
    # 打印输出
    # ============================================================

    def _print_header(self, goal: str):
        print(f"\n{'='*60}")
        print(f"[GOAL] {goal}")
        print(f"{'='*60}")

    def _print_report(self, report: GoalReport):
        """打印执行报告"""
        status_icon = {
            GoalStatus.COMPLETED: "[OK]",
            GoalStatus.FAILED: "[FAIL]",
            GoalStatus.ABORTED: "[WARN]",
            GoalStatus.RUNNING: "[RUN]",
        }.get(report.status, "?")

        print(f"\n{'='*60}")
        print(f"{status_icon} Report: {report.status.value.upper()}")
        print(f"{'='*60}")
        print(f"  Goal: {report.goal}")
        print(f"  Total steps: {report.total_steps}")
        print(f"  Completed: {report.completed_steps}")
        print(f"  Failed: {report.failed_steps}")
        print(f"  Skipped: {report.skipped_steps}")
        print(f"  Duration: {report.total_duration_ms / 1000:.1f}s")

        if report.all_errors:
            print(f"\n  Errors encountered:")
            for err in report.all_errors:
                print(f"    - {err[:80]}")

        print(f"{'='*60}")


# ============================================================
# Demo
# ============================================================

async def demo():
    """Demo GoalAgent"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

    from dotenv import load_dotenv
    load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env", override=True)

    from core.planner.task_planner import TaskPlanner
    from core.skill.skill_registry import SkillRegistry
    from core.intent.intent_engine import IntentEngine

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

    # 测试：让 Axis 分析自己
    goal = "分析 ./src/core 目录的代码结构，总结每个模块的功能"
    report = await agent.run(goal, verbose=True)

    print(f"Final: {report.status.value} | {report.completed_steps}/{report.total_steps} steps")


if __name__ == "__main__":
    asyncio.run(demo())
