"""
Email Skill - 邮件管理

支持飞书邮件（真实）和 Mock fallback。
"""

import os
import sys
from typing import Optional

SKILL_NAME = "email"

FEISHU_MAIL_AVAILABLE = False
try:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
    from integrations.feishu.feishu_email_skill import FeishuEmailSkill
    FEISHU_MAIL_AVAILABLE = True
except ImportError:
    pass

from core.skill.email_skill import EmailSkill as MockEmailSkill

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "enum": ["send", "read", "list", "search", "mark_read", "count_unread"]},
        "to": {"type": "array"},
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "cc": {"type": "array"},
        "email_id": {"type": "string"},
        "query": {"type": "string"},
        "label": {"type": "string"},
        "folder": {"type": "string"},
        "unread_only": {"type": "boolean"}
    },
    "required": ["operation"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "emails": {"type": "array"},
        "email": {"type": "object"},
        "message": {"type": "string"}
    }
}


def register(registry):
    """将 Email Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    if FEISHU_MAIL_AVAILABLE:
        try:
            email_instance = FeishuEmailSkill()
            handler = email_instance.execute
            description = "发送、读取、搜索邮件（飞书邮件）"
        except Exception:
            email_instance = MockEmailSkill()
            handler = email_instance.execute
            description = "发送、读取、搜索邮件（Mock模式）"
    else:
        email_instance = MockEmailSkill()
        handler = email_instance.execute
        description = "发送、读取、搜索邮件（Mock模式）"
    
    registry.register(Skill(
        name=SKILL_NAME,
        description=description,
        category="communication",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["email", "mail", "send", "receive", "邮件", "发送"],
        handler=handler
    ))
