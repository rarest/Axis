"""
Intent Engine - 意图理解层

将用户自然语言输入转化为结构化的意图对象。
支持 MiniMax (Anthropic兼容) 和 OpenAI 两种 LLM Provider。

健壮性优化：
- JSON 解析容错（提取 markdown 中的 JSON）
- MiniMax API 错误兜底
- intent_type/action 精确路由
- 意图类型体系扩展（code, file_op, calendar, email, image_gen, search）
"""

import json
import os
import re
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Optional, Tuple


@dataclass
class Intent:
    """结构化意图对象"""
    intent_type: str          # search | schedule | code | file_op | general | calendar | email | image_gen
    action: str              # 具体动作
    entities: dict = field(default_factory=dict)
    constraints: dict = field(default_factory=dict)
    confidence: float = 0.0
    requires_confirmation: bool = False
    reasoning: str = ""


# ============================================================
# 意图类型体系
# ============================================================

INTENT_TYPES = {
    "search": "搜索查询",
    "schedule": "日程管理",
    "calendar": "日历操作",
    "email": "邮件操作",
    "code": "代码执行",
    "file_op": "文件操作",
    "image_gen": "图片生成",
    "video_gen": "视频生成",
    "voice": "语音合成",
    "memory": "记忆存取",
    "general": "通用对话",
}

# intent_type 关键词映射（快速路由，不走 LLM）
TYPE_KEYWORDS = {
    "calendar": ["日历", "会议", "日程", "calendar", "schedule", "event", "会议"],
    "email": ["邮件", "邮箱", "email", "mail", "发邮件", "收邮件"],
    "code": ["代码", "code", "编程", "python", "javascript", "写代码", "执行代码"],
    "file_op": ["文件", "file", "读取", "写入", "read", "write", "目录", "文件夹"],
    "image_gen": ["图片", "生成图片", "image", "画", "生成图像", "文生图"],
    "video_gen": ["视频", "生成视频", "video"],
    "voice": ["语音", "tts", "speech", "合成语音"],
    "search": ["搜索", "search", "查找", "新闻", "最新", "热"],
    "schedule": ["安排", "计划", "plan"],
    "memory": ["记忆", "memory", "记住", "回忆"],
}


class IntentEngine:
    """
    意图理解引擎

    支持的 Provider：
    - minimax: MiniMax M2.7 (Anthropic API 兼容)
    - openai: OpenAI GPT-4o
    """

    SYSTEM_PROMPT = """你是一个意图分类专家。用户会输入一段自然语言，你需要：
1. 识别用户的核心意图（从以下类型中选择最合适的）
2. 提取关键实体和参数
3. 判断置信度

意图类型：
- search: 搜索网络获取信息
- calendar: 飞书日历操作（创建会议、查询日程）
- email: 飞书邮件操作（发邮件、查邮件）
- code: 代码执行、调试、分析
- file_op: 文件读写、目录分析
- image_gen: 图片生成
- general: 通用对话

请以 JSON 格式输出，字段如下：
- intent_type: 意图类型（从上面的列表中选择）
- action: 具体动作（如 search_news, create_event, send_email, execute_code, read_file, generate_image 等）
- entities: 提取的实体字典
- constraints: 约束条件
- confidence: 置信度 0.0-1.0
- reasoning: 你的简短推理过程

只输出 JSON，不要有其他内容。"""

    def __init__(self, model: str = "MiniMax-M2.7", provider: str = "minimax"):
        self.model = model
        self.provider = provider
        self.api_key = os.getenv(f"{provider.upper()}_API_KEY")

        if not self.api_key:
            raise ValueError(f"{provider.upper()}_API_KEY environment variable not set")

    def parse(self, user_input: str) -> Intent:
        """解析用户输入，返回结构化意图"""
        try:
            if self.provider == "minimax":
                return self._parse_with_minimax(user_input)
            elif self.provider == "openai":
                return self._parse_with_openai(user_input)
            else:
                raise NotImplementedError(f"Provider {self.provider} not implemented")
        except Exception as e:
            # 尝试快速路由
            fast_route = self._fast_route(user_input)
            if fast_route is not None:
                return fast_route

            return Intent(
                intent_type="general",
                action="unknown",
                entities={"error": str(e), "original_error": True},
                confidence=0.0,
                reasoning=f"Error: {str(e)[:50]}, falling back to general"
            )

    def _fast_route(self, user_input: str) -> Optional[Intent]:
        """
        快速路由：当 LLM 调用失败时，使用关键词匹配快速判断意图类型。
        比返回 general 更有用。
        """
        text = user_input.lower()

        for intent_type, keywords in TYPE_KEYWORDS.items():
            for kw in keywords:
                if kw.lower() in text:
                    return Intent(
                        intent_type=intent_type,
                        action=self._action_for_type(intent_type, user_input),
                        entities={"source": "fast_route", "keyword": kw},
                        confidence=0.5,
                        reasoning=f"Fast route: keyword '{kw}' matched {intent_type}"
                    )

        return None

    def _action_for_type(self, intent_type: str, user_input: str) -> str:
        """根据意图类型和用户输入推断具体 action"""
        text = user_input.lower()

        if intent_type == "calendar":
            if "创建" in user_input or "新建" in user_input or "add" in text:
                return "create_event"
            elif "查询" in user_input or "有什么" in user_input or "list" in text:
                return "list_events"
            elif "删除" in user_input or "remove" in text:
                return "delete_event"
            elif "修改" in user_input or "更新" in user_input or "update" in text:
                return "update_event"
            return "query_events"

        if intent_type == "email":
            if "发送" in user_input or "发" in user_input or "send" in text:
                return "send_email"
            elif "查询" in user_input or "查" in user_input or "search" in text:
                return "search_emails"
            return "read_emails"

        if intent_type == "code":
            if "分析" in user_input:
                return "analyze_code"
            elif "执行" in user_input or "运行" in user_input or "run" in text:
                return "execute_code"
            elif "搜索" in user_input or "找" in user_input:
                return "search_code"
            elif "目录" in user_input or "结构" in user_input:
                return "analyze_directory"
            return "code_execution"

        if intent_type == "file_op":
            if "读取" in user_input or "读" in user_input:
                return "read_file"
            elif "写入" in user_input or "写" in user_input:
                return "write_file"
            elif "目录" in user_input or "结构" in user_input:
                return "analyze_directory"
            return "file_operation"

        if intent_type == "image_gen":
            return "generate_image"

        if intent_type == "search":
            return "web_search"

        return "general_conversation"

    def _parse_with_minimax(self, user_input: str) -> Intent:
        """使用 MiniMax API 解析意图"""
        url = "https://api.minimaxi.com/anthropic/v1/messages"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": f"{self.SYSTEM_PROMPT}\n\nUser input: {user_input}"}
            ],
            "temperature": 0.1,
            "max_tokens": 600
        }

        data = json.dumps(payload).encode('utf-8')

        try:
            req = urllib.request.Request(
                url,
                data=data,
                headers={
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {self.api_key}',
                    'anthropic-version': '2023-06-01'
                },
                method='POST'
            )

            with urllib.request.urlopen(req, timeout=30) as response:
                raw_bytes = response.read()
                # 尝试 UTF-8，如果失败则尝试 GBK（MiniMax reasoning 字段有时返回 GBK）
                try:
                    result_text = raw_bytes.decode('utf-8')
                except UnicodeDecodeError:
                    result_text = raw_bytes.decode('gbk', errors='replace')

                result = json.loads(result_text)
        except urllib.error.HTTPError as e:
            error_body = e.read().decode('utf-8') if e.fp else ""
            raise ValueError(f"HTTP {e.code}: {error_body[:200]}")
        except urllib.error.URLError as e:
            raise ValueError(f"Network error: {e.reason}")

        # MiniMax returns content as array
        content_text = ""
        if isinstance(result.get("content"), list):
            for item in result["content"]:
                if isinstance(item, dict) and item.get("type") == "text":
                    content_text = item["text"]
                    break

        if not content_text:
            raise ValueError(f"No text content in response: {str(result)[:200]}")

        # 健壮 JSON 解析（处理各种格式问题）
        intent_data = self._parse_json_robust(content_text)

        return Intent(
            intent_type=intent_data.get("intent_type", "general"),
            action=intent_data.get("action", "unknown"),
            entities=intent_data.get("entities", {}),
            constraints=intent_data.get("constraints", {}),
            confidence=float(intent_data.get("confidence", 0.0)),
            requires_confirmation=bool(intent_data.get("requires_confirmation", False)),
            reasoning=intent_data.get("reasoning", "")
        )

    def _parse_json_robust(self, content: str) -> dict:
        """
        健壮的 JSON 解析。

        处理以下情况：
        - markdown 包裹 (```json ... ```)
        - 首尾空白
        - 单引号（不规范但 LLM 常犯）
        - 注释行
        """
        content = content.strip()

        # 去掉 markdown 代码块包裹
        if content.startswith("```"):
            # 去掉 ```json 或 ``` 或 ```python 等
            lines = content.split("\n")
            # 找到第一个 ``` 之后的内容
            start_idx = 0
            end_idx = len(lines)
            for i, line in enumerate(lines):
                if i > 0 and line.strip().startswith("```"):
                    end_idx = i
                    break
                if i == 0 and "```" in line:
                    start_idx = i + 1
                    lines[i] = line[line.index("```") + 3:]
            content = "\n".join(lines[start_idx:end_idx])
            content = content.strip()

        # 去掉注释行
        lines = []
        for line in content.split("\n"):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("#"):
                continue
            lines.append(line)
        content = "\n".join(lines)

        # 处理单引号为双引号（简单处理）
        # 只处理键和字符串值中的单引号
        # 这是一个简化处理，避免破坏 JSON
        # 策略：把 'key': 形式的单引号替换为 "key":
        content = re.sub(r"'([^']+)':", r'"\1":', content)
        content = re.sub(r":\s*'([^']*)'", r': "\1"', content)

        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            # 最后尝试：找第一个 { 到最后一个 }
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(content[start:end+1])
                except json.JSONDecodeError:
                    pass
            raise ValueError(f"JSON parse error after cleanup: {e}. Content: {content[:200]}")

    def _parse_with_openai(self, user_input: str) -> Intent:
        """使用 OpenAI API 解析意图"""
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key)

        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": user_input}
            ],
            temperature=0.1,
            response_format={"type": "json_object"}
        )

        content = response.choices[0].message.content
        intent_data = self._parse_json_robust(content)

        return Intent(
            intent_type=intent_data.get("intent_type", "general"),
            action=intent_data.get("action", "unknown"),
            entities=intent_data.get("entities", {}),
            constraints=intent_data.get("constraints", {}),
            confidence=float(intent_data.get("confidence", 0.0)),
            requires_confirmation=bool(intent_data.get("requires_confirmation", False)),
            reasoning=intent_data.get("reasoning", "")
        )


# ============================================================
# Tavily Searcher
# ============================================================

class TavilySearcher:
    """Tavily 搜索客户端（用于 Web Search Skill）"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")
        self.base_url = "https://api.tavily.com/search"

    def search(self, query: str, max_results: int = 5) -> dict:
        """执行 Tavily 搜索"""
        if not self.api_key:
            return {"error": "TAVILY_API_KEY not configured", "results": [], "answer": ""}

        import requests

        payload = {
            "api_key": self.api_key,
            "query": query,
            "max_results": max_results,
            "include_answer": True,
            "include_images": False
        }

        try:
            response = requests.post(
                self.base_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=30
            )

            if response.status_code == 200:
                return response.json()
            else:
                return {"error": f"HTTP {response.status_code}: {response.text[:100]}", "results": [], "answer": ""}
        except Exception as e:
            return {"error": str(e), "results": [], "answer": ""}
