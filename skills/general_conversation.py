"""
General Conversation Skill - 一般对话处理

处理问候、自我介绍、闲聊等一般性对话意图。
"""

import os
import json
import urllib.request
import urllib.error

SKILL_NAME = "general_conversation"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "description": "用户输入的消息"},
        "context": {"type": "string", "description": "相关上下文"}
    },
    "required": ["message"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "response": {"type": "string"},
        "error": {"type": "string"}
    }
}


SYSTEM_PROMPT = """你是一个友好、有用的 AI 助手，名叫 Euler。你具有以下特点：
- 严谨、专业，但不失亲和
- 擅长技术问题，尤其擅长 AI/ML、系统架构、代码
- 回答简洁有力，不废话
- 可以进行日常闲聊

请用中文回答用户的问题。"""


class GeneralConversationSkill:
    """一般对话处理器"""
    
    name = SKILL_NAME
    description = "处理问候、闲聊、一般性对话"
    category = "conversation"
    capabilities = ["greeting", "chat", "conversation", "hello", "hi", "你好", "问候", "闲聊"]
    
    def __init__(self, api_key: str = None, model: str = "MiniMax-M2.7", provider: str = "minimax"):
        self.api_key = api_key or os.getenv(f"{provider.upper()}_API_KEY")
        self.model = model
        self.provider = provider
    
    def execute(self, params: dict) -> dict:
        # 支持多种参数名：message, query, input, text
        message = params.get("message") or params.get("query") or params.get("input") or params.get("text") or ""
        context = params.get("context", "")
        
        if not message:
            return {"success": False, "error": "message is required"}
        
        if not self.api_key:
            # Fallback to simple response when no API key
            return {
                "success": True,
                "response": "你好！我是 Euler，一个 AI 助手。我擅长处理技术问题，也可以进行日常对话。有什么我可以帮助你的吗？"
            }
        
        try:
            response = self._call_llm(message, context)
            return {
                "success": True,
                "response": response
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def _call_llm(self, message: str, context: str) -> str:
        """调用 LLM"""
        if self.provider == "minimax":
            return self._call_minimax(message, context)
        elif self.provider == "openai":
            return self._call_openai(message, context)
        else:
            raise NotImplementedError(f"Provider {self.provider} not supported")
    
    def _call_minimax(self, message: str, context: str) -> str:
        """调用 MiniMax API"""
        url = "https://api.minimaxi.com/anthropic/v1/messages"
        
        user_content = message
        if context:
            user_content = f"上下文: {context}\n\n用户: {message}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content}
            ],
            "temperature": 0.7,
            "max_tokens": 500
        }
        
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "anthropic-version": "2023-06-01"
            },
            method="POST"
        )
        
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
        
        for item in result.get("content", []):
            if item.get("type") == "text":
                return item.get("text", "")
        
        raise ValueError("No text in response")
    
    def _call_openai(self, message: str, context: str) -> str:
        """调用 OpenAI API"""
        from openai import OpenAI
        
        client = OpenAI(api_key=self.api_key)
        
        user_content = message
        if context:
            user_content = f"上下文: {context}\n\n用户: {message}"
        
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content}
            ],
            temperature=0.7,
            max_tokens=500
        )
        
        return response.choices[0].message.content


_instance = None


def get_instance() -> GeneralConversationSkill:
    global _instance
    if _instance is None:
        _instance = GeneralConversationSkill()
    return _instance


def register(registry):
    """将 General Conversation Skill 注册到注册表"""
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
