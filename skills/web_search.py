"""
Web Search Skill - 网络搜索

基于 Tavily API 的网络搜索能力。
"""

import os
import json
import urllib.request
import urllib.error
from typing import Optional

SKILL_NAME = "web_search"

# 输入输出 Schema
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "搜索关键词"},
        "max_results": {"type": "integer", "default": 5},
        "search_depth": {"type": "string", "enum": ["basic", "advanced"], "default": "basic"},
        "include_answer": {"type": "boolean", "default": True}
    },
    "required": ["query"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "answer": {"type": "string"},
        "results": {"type": "array"}
    }
}


class WebSearchSkill:
    """Tavily Web Search"""
    
    name = SKILL_NAME
    description = "搜索网络获取最新信息、新闻、研究成果等"
    category = "search"
    capabilities = ["search", "web_search", "news", "information", "research"]
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        self.base_url = base_url or "https://api.tavily.com/search"
    
    def execute(self, params: dict) -> dict:
        query = params.get("query", "")
        max_results = params.get("max_results", 5)
        search_depth = params.get("search_depth", "basic")
        include_answer = params.get("include_answer", True)
        
        if not query:
            return {"success": False, "error": "query is required"}
        
        if not self.api_key:
            return {
                "success": False,
                "error": "TAVILY_API_KEY not configured. "
                         "Set TAVILY_API_KEY environment variable or configure in SkillsConfig."
            }
        
        try:
            # Tavily API payload
            payload = {
                "query": query,
                "search_depth": search_depth,
                "max_results": max_results,
                "include_answer": include_answer,
                "include_raw_content": False
            }
            
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self.base_url,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"
                },
                method="POST"
            )
            
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
            
            return {
                "success": True,
                "answer": result.get("answer", ""),
                "results": result.get("results", []),
                "query": query
            }
            
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            return {
                "success": False,
                "error": f"HTTP {e.code}: {error_body}"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }


# Skill 实例（延迟创建）
_instance: Optional[WebSearchSkill] = None


def get_instance() -> WebSearchSkill:
    global _instance
    if _instance is None:
        _instance = WebSearchSkill()
    return _instance


def register(registry):
    """将 Web Search Skill 注册到注册表"""
    skill_instance = get_instance()
    
    from core.skill.skill_registry import Skill
    registry.register(Skill(
        name=SKILL_NAME,
        description=skill_instance.description,
        category=skill_instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=skill_instance.capabilities,
        handler=skill_instance.execute
    ))
