"""
Calendar Skill - 日历管理

支持飞书日历（真实）和 Mock fallback。
"""

import os
import sys
from typing import Optional

SKILL_NAME = "calendar"

# 尝试导入飞书日历客户端
FEISHU_CALENDAR_AVAILABLE = False
try:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
    from integrations.feishu.feishu_calendar_skill import FeishuCalendarSkill
    FEISHU_CALENDAR_AVAILABLE = True
except ImportError:
    pass

# 内置 mock 日历 skill
from core.skill.calendar_skill import CalendarSkill as MockCalendarSkill

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "enum": ["create", "list", "update", "delete", "search"]},
        "title": {"type": "string"},
        "description": {"type": "string"},
        "start_time": {"type": "string"},
        "end_time": {"type": "string"},
        "attendees": {"type": "array"},
        "location": {"type": "string"},
        "event_id": {"type": "string"},
        "date": {"type": "string"},
        "query": {"type": "string"}
    },
    "required": ["operation"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "events": {"type": "array"},
        "event": {"type": "object"},
        "message": {"type": "string"}
    }
}


def register(registry):
    """将 Calendar Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    # 优先使用飞书日历
    if FEISHU_CALENDAR_AVAILABLE:
        try:
            calendar_instance = FeishuCalendarSkill()
            handler = calendar_instance.execute
            description = "管理日程安排、创建会议（飞书日历）"
        except Exception:
            calendar_instance = MockCalendarSkill()
            handler = calendar_instance.execute
            description = "管理日程安排（Mock模式）"
    else:
        calendar_instance = MockCalendarSkill()
        handler = calendar_instance.execute
        description = "管理日程安排（Mock模式）"
    
    registry.register(Skill(
        name=SKILL_NAME,
        description=description,
        category="productivity",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["calendar", "schedule", "meeting", "event", "日程", "会议"],
        handler=handler
    ))
