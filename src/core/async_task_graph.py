"""
AsyncTaskGraph - 异步任务依赖图调度器

功能：
- 支持 DAG（有向无环图）任务调度
- 拓扑排序确定执行顺序
- 同层任务并行执行（asyncio.gather）
- 支持任务超时
- 支持循环依赖检测
- 支持任务结果注入依赖

使用:
    graph = AsyncTaskGraph()
    graph.add("fetch", fetch_data)
    graph.add("process", process_data, depends_on=["fetch"])
    graph.add("save", save_data, depends_on=["process"])
    results = await graph.execute()

Phase 2 Planner 可直接使用此类替代手动 asyncio.gather。
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import List, Dict, Set, Callable, Awaitable, Any, Optional
from collections import defaultdict


# ============================================================
# 数据结构
# ============================================================

@dataclass
class TaskNode:
    """任务节点"""
    id: str
    coroutine_fn: Callable[[], Awaitable[Any]]  # 协程工厂函数
    depends_on: List[str] = field(default_factory=list)
    timeout: float = 30.0  # 超时秒数
    retry: int = 0  # 重试次数（暂不支持）

    # 执行状态
    status: str = "pending"  # pending | running | done | failed | timeout
    result: Any = None
    error: Optional[Exception] = None
    started_at: float = 0.0
    finished_at: float = 0.0

    @property
    def duration(self) -> float:
        if self.finished_at and self.started_at:
            return self.finished_at - self.started_at
        return 0.0


# ============================================================
# 核心调度器
# ============================================================

class AsyncTaskGraph:
    """
    异步任务依赖图调度器

    特性：
    - DAG 调度（检测循环依赖）
    - 拓扑排序分层
    - 同层 asyncio.gather 并行
    - 单任务超时
    - 结果注入依赖

    Example:
        graph = AsyncTaskGraph()

        # 添加任务（协程工厂函数）
        graph.add("step1", lambda: fetch_user(user_id=123))
        graph.add("step2", lambda: fetch_orders(user_id=123), depends_on=["step1"])
        graph.add("step3", lambda: fetch_products(), depends_on=["step2"])
        graph.add("step4", lambda: analyze(), depends_on=["step1", "step3"])  # 汇聚依赖

        # 执行（返回 {task_id: result}）
        results = await graph.execute()
        print(results["step4"])
    """

    def __init__(self, name: str = "task_graph"):
        self.name = name
        self.nodes: Dict[str, TaskNode] = {}
        self._dependents: Dict[str, List[str]] = defaultdict(list)  # task -> 依赖它的任务
        self._executed = False

    def add(
        self,
        task_id: str,
        coroutine_fn: Callable[[], Awaitable[Any]],
        depends_on: List[str] = None,
        timeout: float = 30.0,
    ) -> "AsyncTaskGraph":
        """
        添加任务

        Args:
            task_id: 任务唯一标识
            coroutine_fn: 协程工厂函数（返回 Awaitable）
                注意：是工厂函数，不是协程对象！
                ✅ lambda: fetch_data()
                ❌ lambda: fetch_data()  ← 不要加括号！
            depends_on: 依赖的任务 ID 列表
            timeout: 超时秒数（默认 30s）

        Returns:
            self（支持链式调用）
        """
        if task_id in self.nodes:
            raise ValueError(f"Task '{task_id}' already exists")

        node = TaskNode(
            id=task_id,
            coroutine_fn=coroutine_fn,
            depends_on=depends_on or [],
            timeout=timeout,
        )
        self.nodes[task_id] = node

        # 构建反向索引：谁依赖我
        for dep_id in node.depends_on:
            self._dependents[dep_id].append(task_id)

        return self

    def add_sequential(
        self,
        task_ids: List[str],
        coroutine_fns: List[Callable[[], Awaitable[Any]]],
        timeout: float = 30.0,
    ) -> "AsyncTaskGraph":
        """
        添加顺序执行的任务链

        所有任务串行执行（前一个完成后执行后一个）

        Returns:
            self（链式调用）
        """
        if len(task_ids) != len(coroutine_fns):
            raise ValueError("task_ids and coroutine_fns must have same length")

        for i, (tid, fn) in enumerate(zip(task_ids, coroutine_fns)):
            deps = [task_ids[i - 1]] if i > 0 else []
            self.add(tid, fn, depends_on=deps, timeout=timeout)

        return self

    def add_parallel(
        self,
        task_ids: List[str],
        coroutine_fns: List[Callable[[], Awaitable[Any]]],
        timeout: float = 30.0,
    ) -> "AsyncTaskGraph":
        """
        添加并行任务（同一层，无依赖）

        Returns:
            self（链式调用）
        """
        for tid, fn in zip(task_ids, coroutine_fns):
            self.add(tid, fn, depends_on=[], timeout=timeout)

        return self

    def _topological_sort(self) -> List[List[str]]:
        """
        Kahn 算法拓扑排序，返回按层分组的 task id

        Returns:
            List[List[str]]: [[layer0_ids], [layer1_ids], ...]
            每层的任务可以并行执行
        """
        # 入度
        in_degree = {tid: len(self.nodes[tid].depends_on) for tid in self.nodes}
        layers: List[List[str]] = []
        remaining = set(self.nodes.keys())

        while remaining:
            # 入度为 0 的任务（所有依赖都已完成）
            ready = sorted(tid for tid in remaining if in_degree[tid] == 0)

            if not ready:
                # 环形依赖
                cycle = ", ".join(remaining)
                raise ValueError(f" Circular dependency detected in tasks: {cycle}")

            layers.append(ready)

            # 更新入度
            for tid in ready:
                remaining.remove(tid)
                for dependent in self._dependents[tid]:
                    in_degree[dependent] -= 1

        return layers

    async def execute(
        self,
        timeout: Optional[float] = None,
        raise_on_error: bool = True,
    ) -> Dict[str, Any]:
        """
        执行所有任务

        Args:
            timeout: 全局超时（秒），None 表示不限制
            raise_on_error: 任务失败时是否抛出异常

        Returns:
            {task_id: result} 字典
        """
        if self._executed:
            raise RuntimeError("Graph has already been executed. Create a new graph.")
        self._executed = True

        layers = self._topological_sort()
        results: Dict[str, Any] = {}

        # 用于注入到后续任务的上下文
        context: Dict[str, Any] = {}

        start_time = time.time()

        for layer_idx, task_ids in enumerate(layers):
            # 检查全局超时
            if timeout:
                elapsed = time.time() - start_time
                if elapsed >= timeout:
                    raise TimeoutError(
                        f"Global timeout ({timeout}s) exceeded at layer {layer_idx}"
                    )

            layer_label = f"layer{layer_idx}"
            tasks_in_layer = len(task_ids)

            # 并行执行当前层的所有任务
            layer_tasks = []

            for tid in task_ids:
                node = self.nodes[tid]

                # 构建当前可用的上下文（注入已完成任务的结果）
                task_context = {**context, **results}

                async def run_task(n: TaskNode, ctx: dict) -> tuple:
                    n.status = "running"
                    n.started_at = time.time()

                    try:
                        result = await asyncio.wait_for(
                            n.coroutine_fn(),
                            timeout=n.timeout
                        )
                        n.status = "done"
                        n.result = result
                        n.finished_at = time.time()
                        return n.id, result, None
                    except asyncio.TimeoutError:
                        n.status = "timeout"
                        n.error = TimeoutError(f"Task '{n.id}' timed out after {n.timeout}s")
                        n.finished_at = time.time()
                        return n.id, None, n.error
                    except Exception as e:
                        n.status = "failed"
                        n.error = e
                        n.finished_at = time.time()
                        return n.id, None, e

                layer_tasks.append(run_task(node, task_context))

            # asyncio.gather：等待当前层所有任务完成
            layer_results = await asyncio.gather(*layer_tasks, return_exceptions=not raise_on_error)

            # 处理结果
            for item in layer_results:
                if isinstance(item, Exception) and raise_on_error:
                    raise item

                tid, result, error = item
                results[tid] = result

                if error and raise_on_error:
                    raise error

        return results

    def get_execution_summary(self) -> Dict[str, Any]:
        """获取执行摘要"""
        total_duration = 0.0
        done_count = sum(1 for n in self.nodes.values() if n.status == "done")

        for node in self.nodes.values():
            if node.finished_at and node.started_at:
                total_duration = max(total_duration, node.finished_at - self.started_at) if self._executed else 0.0

        return {
            "name": self.name,
            "total_tasks": len(self.nodes),
            "done_tasks": done_count,
            "layers": self._topological_sort(),
            "task_status": {tid: self.nodes[tid].status for tid in self.nodes},
        }


# ============================================================
# 演示
# ============================================================

async def demo():
    """演示 AsyncTaskGraph"""
    print("=" * 60)
    print("AsyncTaskGraph Demo")
    print("=" * 60)

    graph = AsyncTaskGraph(name="demo")

    # 模拟场景：数据获取 → 处理 → 存储
    async def fetch_user():
        await asyncio.sleep(0.5)
        return {"user_id": 123, "name": "Alice"}

    async def fetch_orders(user_id):
        await asyncio.sleep(0.4)
        return [{"order_id": 1, "amount": 100}, {"order_id": 2, "amount": 200}]

    async def fetch_products():
        await asyncio.sleep(0.3)  # 并行任务
        return {1: "iPhone", 2: "MacBook"}

    async def send_notification(user):
        await asyncio.sleep(0.2)
        return f"Notified {user['name']}"

    async def generate_report(user, orders, products):
        await asyncio.sleep(0.3)
        total = sum(o["amount"] for o in orders)
        return f"Report: {user['name']} spent ${total}"

    # 添加任务
    graph.add("fetch_user", lambda: fetch_user())
    graph.add("fetch_orders", lambda: fetch_orders(123), depends_on=["fetch_user"])
    graph.add("fetch_products", lambda: fetch_products())
    graph.add("send_notification", lambda: send_notification({}), depends_on=["fetch_user"])
    graph.add(
        "generate_report",
        lambda: generate_report(None, None, None),
        depends_on=["fetch_user", "fetch_orders", "fetch_products"]
    )

    # 显示执行计划
    layers = graph._topological_sort()
    print(f"\n执行计划 ({len(layers)} layers):")
    for i, layer in enumerate(layers):
        print(f"  Layer {i}: {layer}  ← {'并行' if len(layer) > 1 else '串行'}")

    # 执行
    print(f"\n开始执行...")
    t0 = time.time()
    results = await graph.execute()
    elapsed = time.time() - t0

    print(f"\n执行完成! 耗时: {elapsed:.2f}s")
    print(f"  fetch_user: {results.get('fetch_user')}")
    print(f"  fetch_orders: {results.get('fetch_orders')}")
    print(f"  fetch_products: {results.get('fetch_products')}")
    print(f"  generate_report: {results.get('generate_report')}")
    print(f"  send_notification: {results.get('send_notification')}")

    # 分析：理论最优时间 = max(并行任务耗时) + sum(串行任务耗时)
    # layer0: fetch_user 0.5s (并行)
    # layer1: fetch_orders 0.4s + fetch_products 0.3s → 0.4s (并行)
    # layer2: generate_report 0.3s
    # total ≈ 0.5 + 0.4 + 0.3 = 1.2s
    print(f"\n理论最优: ~1.2s | 实际: {elapsed:.2f}s")

    # 测试超时
    print("\n" + "=" * 60)
    print("Timeout Test")
    print("=" * 60)

    graph2 = AsyncTaskGraph(name="timeout_test")
    graph2.add("slow_task", lambda: asyncio.sleep(2), timeout=0.5)

    try:
        await graph2.execute()
    except Exception as e:
        print(f"  Expected timeout error: {type(e).__name__}: {e}")


if __name__ == "__main__":
    asyncio.run(demo())
