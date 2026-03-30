"""
Axis 统一日志模块

- 结构化日志（JSON + Console）
- 多级别：DEBUG / INFO / WARNING / ERROR
- 组件标签（skill / planner / intent / api）
- 输出到文件 + 控制台
- 无外部依赖

使用:
    from core.logger import get_logger
    log = get_logger("planner")
    log.info("Starting plan", extra={"steps": 3})
"""

import os
import sys
import json
import logging
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional, Any


# ============================================================
# 日志级别
# ============================================================

class LogLevel:
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    CRITICAL = logging.CRITICAL


# ============================================================
# JSON Formatter
# ============================================================

class AxisJsonFormatter(logging.Formatter):
    """输出 JSON 格式日志"""

    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # 组件标签
        if hasattr(record, "component"):
            data["component"] = record.component

        # 额外字段
        if record.extra_fields:
            data.update(record.extra_fields)

        # 异常信息
        if record.exc_info:
            data["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]) if record.exc_info[1] else None,
                "traceback": traceback.format_exception(*record.exc_info),
            }

        return json.dumps(data, ensure_ascii=False, default=str)


# ============================================================
# Console Formatter
# ============================================================

class AxisConsoleFormatter(logging.Formatter):
    """带颜色的控制台日志格式"""

    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",     # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",    # Red
        "CRITICAL": "\033[35m",  # Magenta
        "RESET": "\033[0m",
    }

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        reset = self.COLORS["RESET"]

        # 时间
        ts = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")

        # 组件
        component = getattr(record, "component", record.name)
        component_str = f"[{component}]" if component else ""

        # 消息
        msg = record.getMessage()

        # 额外字段
        extra = ""
        if record.extra_fields:
            extras = " ".join(f"{k}={v}" for k, v in record.extra_fields.items())
            extra = f" | {extras}"

        return f"{color}{ts}{reset} {record.levelname:8s} {component_str:20s} {msg}{extra}"


# ============================================================
# Extra Fields LogRecord
# ============================================================

class ExtraFieldsLogRecord(logging.LogRecord):
    """支持 extra_fields 的 LogRecord"""
    def __init__(self, *args, extra_fields: Optional[dict] = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.extra_fields = extra_fields or {}


# ============================================================
# Logger Factory
# ============================================================

_loggers = {}
_log_dir: Optional[Path] = None


def setup_logging(
    level: int = logging.INFO,
    log_dir: Optional[str] = None,
    log_file: Optional[str] = "axis.log",
    enable_console: bool = True,
    enable_file: bool = True,
):
    """
    初始化全局日志配置

    Args:
        level: 日志级别
        log_dir: 日志目录（默认 ./data/logs）
        log_file: 日志文件名
        enable_console: 是否输出到控制台
        enable_file: 是否输出到文件
    """
    global _log_dir

    if log_dir:
        _log_dir = Path(log_dir)
    else:
        _log_dir = Path("./data/logs")

    _log_dir.mkdir(parents=True, exist_ok=True)

    # Root logger
    root_logger = logging.getLogger("axis")
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    # Console handler
    if enable_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(AxisConsoleFormatter())
        root_logger.addHandler(console_handler)

    # File handler (JSON)
    if enable_file and log_file:
        file_path = _log_dir / log_file
        file_handler = logging.FileHandler(file_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(AxisJsonFormatter())
        root_logger.addHandler(file_handler)

    return root_logger


def get_logger(
    name: str,
    component: Optional[str] = None,
    level: Optional[int] = None,
) -> "AxisLogger":
    """
    获取 Logger 实例

    Args:
        name: Logger 名称（通常用模块名）
        component: 组件标签（skill / planner / intent / api）
        level: 覆盖全局日志级别
    """
    global _loggers

    if name not in _loggers:
        base_logger = logging.getLogger(f"axis.{name}")
        _loggers[name] = AxisLogger(base_logger, component=component)

    if level is not None:
        _loggers[name]._logger.setLevel(level)

    return _loggers[name]


# ============================================================
# Axis Logger (带 extra fields 支持)
# ============================================================

class AxisLogger:
    """
    统一日志接口

    支持：
    - 标准日志级别
    - extra 字段（自动 JSON 序列化）
    - 组件标签

    Example:
        log = get_logger("planner", component="planner")
        log.info("Starting plan", extra={"steps": 3})
        log.error("Failed", extra={"error": "timeout", "step": 2}, exc_info=True)
    """

    def __init__(self, logger: logging.Logger, component: Optional[str] = None):
        self._logger = logger
        self._component = component or logger.name

    def _log(
        self,
        level: int,
        msg: str,
        exc_info: bool = False,
        extra: Optional[dict] = None,
        **kwargs,
    ):
        extra = extra or {}
        extra.update(kwargs)

        record = ExtraFieldsLogRecord(
            name=self._logger.name,
            level=level,
            pathname="",
            lineno=0,
            msg=msg,
            args=(),
            exc_info=exc_info if exc_info else None,
            extra_fields=extra,
        )
        record.component = self._component

        self._logger.handle(record)

    def debug(self, msg: str, exc_info: bool = False, extra: Optional[dict] = None, **kwargs):
        self._log(logging.DEBUG, msg, exc_info=exc_info, extra=extra, **kwargs)

    def info(self, msg: str, exc_info: bool = False, extra: Optional[dict] = None, **kwargs):
        self._log(logging.INFO, msg, exc_info=exc_info, extra=extra, **kwargs)

    def warning(self, msg: str, exc_info: bool = False, extra: Optional[dict] = None, **kwargs):
        self._log(logging.WARNING, msg, exc_info=exc_info, extra=extra, **kwargs)

    def error(self, msg: str, exc_info: bool = False, extra: Optional[dict] = None, **kwargs):
        self._log(logging.ERROR, msg, exc_info=exc_info, extra=extra, **kwargs)

    def critical(self, msg: str, exc_info: bool = False, extra: Optional[dict] = None, **kwargs):
        self._log(logging.CRITICAL, msg, exc_info=exc_info, extra=extra, **kwargs)

    @property
    def name(self) -> str:
        return self._logger.name

    @property
    def component(self) -> str:
        return self._component
