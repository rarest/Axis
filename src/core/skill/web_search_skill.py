"""
Web Search Skill - 真正的 Tavily 搜索实现
"""

import os
import requests
from typing import Optional


class WebSearchSkill:
    """Tavily 搜索技能"""
    
    name = "web_search"
    description = "搜索网络获取最新信息、新闻、研究成果等"
    category = "search"
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        self.base_url = base_url or "https://api.tavily.com/search"
    
    def execute(self, params: dict) -> dict:
        """
        执行搜索
        
        Args:
            params: {
                "query": str,          # 搜索关键词
                "max_results": int,    # 最大结果数，默认5
                "search_depth": str,   # "basic" 或 "advanced"
                "include_answer": bool # 是否包含AI摘要
            }
        """
        query = params.get("query", "")
        max_results = params.get("max_results", 5)
        search_depth = params.get("search_depth", "basic")
        include_answer = params.get("include_answer", True)
        
        if not query:
            return {"success": False, "error": "query is required"}
        
        if not self.api_key:
            return {"success": False, "error": "TAVILY_API_KEY not configured"}
        
        payload = {
            "api_key": self.api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": search_depth,
            "include_answer": include_answer,
            "include_images": False,
            "include_raw_content": False
        }
        
        try:
            response = requests.post(
                self.base_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "answer": data.get("answer", ""),
                    "results": [
                        {
                            "title": r.get("title", ""),
                            "url": r.get("url", ""),
                            "description": r.get("description", ""),
                            "score": r.get("score", 0)
                        }
                        for r in data.get("results", [])
                    ],
                    "response_time": data.get("response_time", 0)
                }
            else:
                return {
                    "error": f"HTTP {response.status_code}: {response.text}"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def get_capabilities(self) -> list:
        return ["search", "web_search", "news", "information", "research"]
