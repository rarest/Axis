"""
Axis Observability - 结构化日志 + Tracing + Metrics

集成:
- AxisLogger: JSON+Console 双输出，组件标签
- TraceContext: 调用链追踪（trace_id, span_id）
- MetricsCollector: 指标收集（latency, count, error rate）

使用方式:
    from core.observability import get_logger, trace_span

    logger = get_logger("planner", component="Planner")
    logger.info("Planning started", task=task)

    with trace_span("planner.plan", task=task) as span:
        plan = planner.plan(task)
        span.set_output(steps=len(plan.steps))
"""

import logging
import time
import json
import uuid
import threading
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum

from core.logger import AxisLogger, get_logger


# ============================================================
# Trace Context
# ============================================================

_trace_id: ContextVar[Optional[str]] = ContextVar("trace_id", default=None)
_span_id_counter: ContextVar[int] = ContextVar("span_id_counter", default=0)


class TraceStatus(Enum):
    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"


@dataclass
class Span:
    """一个操作单元"""
    trace_id: str
    span_id: str
    name: str
    start_ms: float
    end_ms: float = 0.0
    status: TraceStatus = TraceStatus.OK
    error: str = ""
    attrs: Dict[str, Any] = field(default_factory=dict)
    children: List["Span"] = field(default_factory=list)

    @property
    def duration_ms(self) -> float:
        return self.end_ms - self.start_ms


class TraceCollector:
    """
    调用链收集器 - 收集同一请求的所有 span

    使用 thread-local 存储，每个线程独立收集
    """

    def __init__(self):
        self._thread_spans: Dict[int, List[Span]] = {}  # thread_id -> spans
        self._lock = threading.Lock()

    def start_span(self, name: str, attrs: Dict[str, Any] = None) -> Span:
        """开始一个 span"""
        tid = threading.get_ident()
        trace_id = _trace_id.get() or str(uuid.uuid4())[:8]
        _trace_id.set(trace_id)

        counter = _span_id_counter.get() or 0
        _span_id_counter.set(counter + 1)

        span = Span(
            trace_id=trace_id,
            span_id=f"{counter:04d}",
            name=name,
            start_ms=time.time() * 1000,
            attrs=attrs or {},
        )

        with self._lock:
            if tid not in self._thread_spans:
                self._thread_spans[tid] = []
            self._thread_spans[tid].append(span)

        return span

    def end_span(self, span: Span, status: TraceStatus = TraceStatus.OK, error: str = ""):
        """结束一个 span"""
        span.end_ms = time.time() * 1000
        span.status = status
        if error:
            span.error = error

    def get_trace(self) -> List[Span]:
        """获取当前线程的所有 span"""
        tid = threading.get_ident()
        with self._lock:
            return self._thread_spans.get(tid, [])

    def clear_trace(self):
        """清空当前线程的 trace"""
        tid = threading.get_ident()
        with self._lock:
            self._thread_spans.pop(tid, None)


# 全局 collector
_collector = TraceCollector()


def trace_span(name: str, attrs: Dict[str, Any] = None):
    """
    Tracing context manager

    Example:
        with trace_span("planner.plan", task=task) as span:
            plan = planner.plan(task)
            span.set_output(n_steps=len(plan.steps))
    """
    return _TraceContext(name, attrs)


class _TraceContext:
    """trace_span 的实现"""

    def __init__(self, name: str, attrs: Dict[str, Any] = None):
        self.name = name
        self.attrs = attrs or {}
        self.span: Optional[Span] = None
        self.logger: Optional[AxisLogger] = None

    def __enter__(self):
        self.span = _collector.start_span(self.name, self.attrs)
        return self.span

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            _collector.end_span(self.span, TraceStatus.ERROR, error=str(exc_val)[:200])
            self.logger = get_logger(self.name.split(".")[0] if "." in self.name else self.name)
            self.logger.error(f"{self.name} failed", error=str(exc_val)[:100], duration_ms=self.span.duration_ms)
        else:
            _collector.end_span(self.span, TraceStatus.OK)
        return False

    def set_output(self, **kwargs):
        """设置输出属性"""
        if self.span:
            self.span.attrs.update(kwargs)


# ============================================================
# Metrics Collector
# ============================================================

@dataclass
class MetricBucket:
    """单个指标桶"""
    count: int = 0
    errors: int = 0
    total_ms: float = 0.0
    min_ms: float = float("inf")
    max_ms: float = 0.0

    @property
    def avg_ms(self) -> float:
        return self.total_ms / self.count if self.count > 0 else 0.0

    @property
    def error_rate(self) -> float:
        return self.errors / self.count if self.count > 0 else 0.0


class MetricsCollector:
    """
    指标收集器 - 线程安全

    收集:
    - latency: 每个操作耗时
    - count: 每个操作调用次数
    - errors: 每个操作错误次数
    """

    def __init__(self):
        self._metrics: Dict[str, MetricBucket] = {}
        self._lock = threading.Lock()

    def record(self, operation: str, latency_ms: float, error: bool = False):
        """记录一次操作"""
        with self._lock:
            if operation not in self._metrics:
                self._metrics[operation] = MetricBucket()
            bucket = self._metrics[operation]
            bucket.count += 1
            bucket.total_ms += latency_ms
            bucket.min_ms = min(bucket.min_ms, latency_ms)
            bucket.max_ms = max(bucket.max_ms, latency_ms)
            if error:
                bucket.errors += 1

    def get(self, operation: str) -> MetricBucket:
        with self._lock:
            return self._metrics.get(operation, MetricBucket())

    def get_all(self) -> Dict[str, MetricBucket]:
        with self._lock:
            return dict(self._metrics)

    def summary(self) -> Dict[str, Any]:
        """获取所有指标摘要"""
        result = {}
        for op, bucket in self._metrics.items():
            result[op] = {
                "count": bucket.count,
                "errors": bucket.errors,
                "error_rate": f"{bucket.error_rate:.1%}",
                "avg_ms": f"{bucket.avg_ms:.1f}",
                "min_ms": f"{bucket.min_ms:.1f}" if bucket.min_ms < float("inf") else "N/A",
                "max_ms": f"{bucket.max_ms:.1f}",
            }
        return result

    def print_summary(self):
        """打印指标摘要"""
        print("\n" + "=" * 70)
        print("  Axis Metrics Summary")
        print("=" * 70)
        print(f"  {'Operation':<30} {'Count':>6} {'Errors':>6} {'Err%':>6} {'Avg(ms)':>8} {'Min':>8} {'Max':>8}")
        print("-" * 70)
        for op, m in self.summary().items():
            print(f"  {op:<30} {m['count']:>6} {m['errors']:>6} {m['error_rate']:>6} {m['avg_ms']:>8} {m['min_ms']:>8} {m['max_ms']:>8}")
        print("=" * 70)


# 全局 collector
_metrics = MetricsCollector()


def record_metric(operation: str, latency_ms: float, error: bool = False):
    """全局记录指标"""
    _metrics.record(operation, latency_ms, error)


# ============================================================
# Integrated Logger with Tracing
# ============================================================

class TracingLogger:
    """
    带 tracing 的 logger

    自动输出:
    - trace_id: 调用链 ID
    - span_id: 当前 span ID
    - 所有日志自动带上 trace context
    """

    def __init__(self, name: str, component: str = ""):
        self.name = name
        self.component = component
        self.logger = get_logger(name, component=component)
        self._tracer = _collector

    def _fmt(self, msg: str, **kwargs) -> str:
        """带 trace context 的格式化"""
        trace_id = _trace_id.get() or "-"
        span_id = f"{_span_id_counter.get() or 0:04d}"
        extras = ", ".join(f"{k}={v}" for k, v in kwargs.items())
        if extras:
            return f"[{trace_id}][{span_id}] {msg} | {extras}"
        return f"[{trace_id}][{span_id}] {msg}"

    def debug(self, msg: str, **kwargs):
        self.logger.debug(self._fmt(msg, **kwargs))

    def info(self, msg: str, **kwargs):
        self.logger.info(self._fmt(msg, **kwargs))

    def warning(self, msg: str, **kwargs):
        self.logger.warning(self._fmt(msg, **kwargs))

    def error(self, msg: str, **kwargs):
        self.logger.error(self._fmt(msg, **kwargs))


def get_tracing_logger(name: str, component: str = "") -> TracingLogger:
    return TracingLogger(name, component)


# ============================================================
# Decorators
# ============================================================

def traced(operation: str):
    """
    追踪装饰器

    Example:
        @traced("intent.parse")
        def parse(self, query):
            ...
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            t0 = time.time()
            error = None
            try:
                with trace_span(operation) as span:
                    result = func(*args, **kwargs)
                    span.set_output(type=type(result).__name__)
                    return result
            except Exception as e:
                error = e
                raise
            finally:
                elapsed = (time.time() - t0) * 1000
                record_metric(operation, elapsed, error is not None)

        return wrapper
    return decorator
