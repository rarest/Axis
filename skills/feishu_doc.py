"""
Feishu Document Skill

飞书云文档读取 Skill

Params:
    operation: "read" | "info" | "search"
    document_id: 文档 ID（read/info 时需要，从 URL 中提取）
    query: 搜索关键词（search 时使用）

Usage:
    skill = registry.get("feishu_doc")
    result = skill.handler({"operation": "read", "document_id": "BsxNbH3Kh..."})
"""

SKILL_NAME = "feishu_doc"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {
            "type": "string",
            "enum": ["read", "info", "search"],
            "description": "操作：read=读取文档, info=获取元信息, search=搜索文档"
        },
        "document_id": {
            "type": "string",
            "description": "飞书文档 ID（从 URL 中提取，如 BsxNbH3KhJeG9dl3VGdcOWnNhc）"
        },
        "query": {
            "type": "string",
            "description": "搜索关键词（search 时使用）"
        }
    },
    "required": ["operation"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "document_id": {"type": "string"},
        "title": {"type": "string"},
        "word_count": {"type": "integer"},
        "text": {"type": "string"},
        "preview": {"type": "string"},
        "error": {"type": "string"},
    }
}


class FeishuDocSkill:
    name = SKILL_NAME
    description = "读取飞书云文档内容、获取文档信息、搜索云文档"
    category = "knowledge"
    capabilities = ["read_doc", "get_info", "search_docs", "docx", "feishu"]

    def __init__(self):
        from integrations.feishu.doc_client import FeishuDocClient
        self._client = FeishuDocClient()

    def execute(self, params: dict) -> dict:
        from integrations.feishu.doc_client import FeishuDocClient

        client: FeishuDocClient = self._client
        operation = params.get("operation", "read")
        document_id = params.get("document_id")

        try:
            if operation == "read":
                if not document_id:
                    return {"success": False, "error": "document_id is required"}
                doc = client.read_doc(document_id)
                return {
                    "success": True,
                    "document_id": doc.document_id,
                    "title": doc.title,
                    "word_count": doc.word_count,
                    "text": doc.text[:5000],
                    "preview": doc.text[:300],
                }
            elif operation == "info":
                if not document_id:
                    return {"success": False, "error": "document_id is required"}
                info = client.get_document_info(document_id)
                return {"success": True, "info": info}
            elif operation == "search":
                query = params.get("query", "")
                results = client.search_docs(query)
                return {"success": True, "results": results, "count": len(results)}
            else:
                return {"success": False, "error": f"Unknown operation: {operation}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def handler(self, params: dict) -> dict:
        """SkillRegistry 要求的 handler 签名"""
        return self.execute(params)


# 全局单例
_skill_instance = None

def _get_instance():
    global _skill_instance
    if _skill_instance is None:
        _skill_instance = FeishuDocSkill()
    return _skill_instance


def register(registry):
    """注册到 SkillRegistry"""
    instance = _get_instance()
    from core.skill.skill_registry import Skill
    registry.register(Skill(
        name=SKILL_NAME,
        description=instance.description,
        category=instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=instance.capabilities,
        handler=instance.handler,
    ))
