"""
Memory Skill - 记忆管理

由 MemoryStore 提供支持，在 SkillRegistry 中特殊处理。
这里只定义元数据，实际操作由 registry._execute_memory_skill 处理。
"""

SKILL_NAME = "memory"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "enum": ["add", "search", "get", "update", "delete"]},
        "content": {"type": "string"},
        "category": {"type": "string", "default": "personal"},
        "tags": {"type": "array"},
        "query": {"type": "string"},
        "id": {"type": "string"},
        "limit": {"type": "integer", "default": 5}
    },
    "required": ["operation"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "entries": {"type": "array"},
        "entry": {"type": "object"}
    }
}


def register(registry):
    """
    注册 Memory Skill
    
    注意：handler 设为 None，因为 memory 操作由 SkillRegistry
    的 _execute_memory_skill 特殊处理。
    """
    from core.skill.skill_registry import Skill
    
    registry.register(Skill(
        name=SKILL_NAME,
        description="存储和检索用户的重要记忆信息",
        category="memory",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["remember", "store", "recall", "memory", "记住", "记忆"],
        handler=None  # 特殊处理，由 registry.execute 路由
    ))
