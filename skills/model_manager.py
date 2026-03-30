"""
Model Manager Skill - 大模型管理

切换、配置、测试 AI 大模型。
"""

import os
import sys

SKILL_NAME = "model_manager"

# 尝试从 core 导入
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
try:
    from core.skill.model_manager_skill import ModelManagerSkill
    _ModelManagerSkill = ModelManagerSkill
except ImportError:
    _ModelManagerSkill = None

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "enum": ["list", "switch", "info", "test", "add", "remove", "update_key", "check_local", "cost"]},
        "model_name": {"type": "string"},
        "provider": {"type": "string"},
        "api_key": {"type": "string"},
        "base_url": {"type": "string"},
        "is_local": {"type": "boolean"},
        "local_endpoint": {"type": "string"},
        "input_tokens": {"type": "integer"},
        "output_tokens": {"type": "integer"}
    }
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "message": {"type": "string"},
        "models": {"type": "array"}
    }
}


def register(registry):
    """将 Model Manager Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    if _ModelManagerSkill:
        handler = _ModelManagerSkill().execute
    else:
        def mock_handler(params):
            return {"success": False, "error": "ModelManagerSkill not available"}
        handler = mock_handler
    
    registry.register(Skill(
        name=SKILL_NAME,
        description="管理AI大模型：切换模型、配置API Key、测试连接",
        category="system",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["model_manager", "切换模型", "查看模型", "管理大模型", "模型配置"],
        handler=handler
    ))
