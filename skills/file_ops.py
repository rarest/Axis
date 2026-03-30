"""
File Operations Skill - 文件操作

内置文件读写搜索。
"""

import os

SKILL_NAME = "file_ops"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "enum": ["read", "write", "search", "list"]},
        "path": {"type": "string"},
        "content": {"type": "string"},
        "pattern": {"type": "string"}
    },
    "required": ["operation", "path"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "content": {"type": "string"},
        "files": {"type": "array"}
    }
}


def _handle(params: dict) -> dict:
    """文件操作处理函数"""
    operation = params.get("operation", "read")
    path = params.get("path", "")
    
    if not path:
        return {"success": False, "error": "path is required"}
    
    if operation == "read":
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return {"success": True, "content": f.read()}
            except Exception as e:
                return {"success": False, "error": str(e)}
        return {"success": False, "error": "File not found"}
    
    elif operation == "write":
        try:
            os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(params.get("content", ""))
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    elif operation == "list":
        if os.path.exists(path) and os.path.isdir(path):
            try:
                files = sorted(os.listdir(path))
                return {"success": True, "files": files}
            except Exception as e:
                return {"success": False, "error": str(e)}
        return {"success": False, "error": "Directory not found"}
    
    elif operation == "search":
        import fnmatch
        root = params.get("path", ".")
        pattern = params.get("pattern", "*")
        matches = []
        try:
            for dirpath, dirnames, filenames in os.walk(root):
                for filename in filenames:
                    if fnmatch.fnmatch(filename, pattern):
                        matches.append(os.path.join(dirpath, filename))
            return {"success": True, "files": matches[:100]}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    return {"success": False, "error": f"Unknown operation: {operation}"}


def register(registry):
    """将 File Ops Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    registry.register(Skill(
        name=SKILL_NAME,
        description="读取、写入、搜索文件",
        category="file",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["file", "read", "write", "search", "文件"],
        handler=_handle
    ))
