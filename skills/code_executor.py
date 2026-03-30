"""
Code Executor Skill - 代码执行技能（增强版）

支持：
- Python / JavaScript 代码执行
- 目录结构分析（递归树、文件类型统计）
- Git 操作（status/log/diff/branch/add/commit/push/pull）
- 代码搜索（grep + 文件类型过滤）

委托给 core/skill/code_executor_skill.py 的增强版 CodeExecutorSkill
"""

SKILL_NAME = "code_executor"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {
            "type": "string",
            "enum": ["code", "analyze_directory", "git", "search_code"],
            "description": "操作类型：code=执行代码, analyze_directory=分析目录结构, git=Git操作, search_code=代码搜索"
        },
        # 代码执行参数
        "language": {"type": "string", "enum": ["python", "javascript"]},
        "code": {"type": "string", "description": "要执行的代码"},
        "timeout": {"type": "integer", "default": 30, "description": "超时秒数"},
        # 目录分析参数
        "path": {"type": "string", "description": "目录路径或文件路径"},
        "max_depth": {"type": "integer", "default": 3, "description": "目录树最大深度"},
        # Git 操作参数
        "git_command": {
            "type": "string",
            "enum": ["status", "log", "diff", "branch", "add", "commit", "push", "pull", "remote", "stash", "current_branch"],
            "description": "Git子命令"
        },
        "git_args": {"type": "object", "description": "Git命令参数"},
        # 代码搜索参数
        "pattern": {"type": "string", "description": "搜索模式（正则或字符串）"},
        "file_pattern": {"type": "string", "default": "*", "description": "文件类型过滤，如*.py"},
        "search_path": {"type": "string", "description": "搜索根目录"},
    },
    "required": ["operation"],
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "output": {"type": "string"},
        "error": {"type": "string"},
        "tree": {"type": "string", "description": "目录树结构（analyze_directory时）"},
        "stats": {"type": "object", "description": "统计信息"},
        "branch": {"type": "string", "description": "Git分支（git操作时）"},
        "is_dirty": {"type": "boolean", "description": "是否有未提交变更"},
        "matches_by_file": {"type": "object", "description": "搜索结果（search_code时）"},
        "summary": {"type": "string", "description": "摘要信息"},
    }
}


class CodeExecutorSkill:
    """代理到 core/skill/code_executor_skill.py 的增强版"""
    name = SKILL_NAME
    description = "执行代码、分析目录结构、Git操作、代码搜索"
    category = "code"
    capabilities = [
        "code", "execute", "python", "javascript",
        "analyze_directory", "directory", "structure", "tree",
        "git", "status", "log", "diff", "branch", "add", "commit", "push",
        "search", "grep", "find", "search_code",
    ]

    def __init__(self):
        # 延迟导入，避免循环依赖
        from core.skill.code_executor_skill import CodeExecutorSkill as EnhancedSkill
        self._impl = EnhancedSkill()

    def execute(self, params: dict) -> dict:
        return self._impl.execute(params)

    def handler(self, params: dict) -> dict:
        """SkillRegistry 要求的 handler 签名"""
        return self.execute(params)


# 实例（全局单例，延迟初始化）
_skill_instance = None

def _get_instance():
    global _skill_instance
    if _skill_instance is None:
        _skill_instance = CodeExecutorSkill()
    return _skill_instance


def _handle(params: dict) -> dict:
    """SkillRegistry 的 handler 函数"""
    return _get_instance().execute(params)


def register(registry):
    """将 Code Executor Skill 注册到注册表"""
    from core.skill.skill_registry import Skill

    instance = _get_instance()

    registry.register(Skill(
        name=SKILL_NAME,
        description=instance.description,
        category=instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=instance.capabilities,
        handler=instance.handler,
        metadata={"enhanced": True, "version": "2.0"}
    ))
