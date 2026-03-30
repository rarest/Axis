"""
Feishu Bot Skill - 飞书机器人接入

让 Axis 作为飞书 Bot 接入群聊/私聊。

功能：
- 接收飞书消息事件（长连接 WebSocket）
- 接收消息后交给 GoalAgent 执行
- 执行结果自动发回飞书

使用方式（作为独立服务运行）：

```bash
# 1. 配置环境变量
# .env 中添加：
FEISHU_BOT_APP_ID=cli_xxx
FEISHU_BOT_APP_SECRET=xxx

# 2. 运行 Bot
python -m integrations.feishu.run_bot
```

或者在代码中：

```python
from integrations.feishu.bot_client import FeishuBotClient, FeishuBotHandler
from core.goal_agent import GoalAgent

class AxisBotHandler(FeishuBotHandler):
    def __init__(self, goal_agent):
        self.goal_agent = goal_agent

    async def handle_text_message(self, event):
        text = event.text.strip()
        if not text:
            return ""

        # 交给 GoalAgent 执行
        report = await self.goal_agent.run(text, verbose=False)

        # 生成回复
        if report.status == GoalStatus.COMPLETED:
            return f"OK! {report.completed_steps} steps done in {report.total_duration_ms/1000:.1f}s"
        elif report.status == GoalStatus.ABORTED:
            return f"Partially done: {report.completed_steps}/{report.total_steps} steps. Error: {report.all_errors[0] if report.all_errors else 'unknown'}"
        else:
            return f"Failed: {report.status.value}"

# 启动
handler = AxisBotHandler(goal_agent)
client = FeishuBotClient(app_id=os.getenv("FEISHU_BOT_APP_ID"),
                          app_secret=os.getenv("FEISHU_BOT_APP_SECRET"),
                          handler=handler)
asyncio.run(client.run())
```

权限配置（飞书开放平台）：
1. 开启"机器人"功能
2. 权限：im:message、im:message:send_as_bot
3. 事件订阅：im.message.receive_v1
"""

import os
import json
import asyncio
from typing import Optional

SKILL_NAME = "feishu_bot"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {
            "type": "string",
            "enum": ["send", "send_text", "start_listener"],
            "description": "操作类型"
        },
        "receive_id": {"type": "string", "description": "接收者 ID（chat_id 或 open_id）"},
        "receive_id_type": {
            "type": "string",
            "enum": ["chat_id", "open_id"],
            "default": "chat_id",
            "description": "接收者 ID 类型"
        },
        "message": {"type": "string", "description": "消息内容（文本）"},
        "app_id": {"type": "string", "description": "App ID（可选，默认读环境变量）"},
        "app_secret": {"type": "string", "description": "App Secret（可选，默认读环境变量）"},
    },
    "required": ["operation"],
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "message_id": {"type": "string"},
        "error": {"type": "string"},
    }
}


# ============================================================
# 注册函数
# ============================================================

def register(registry):
    from core.skill.skill_registry import Skill
    from integrations.feishu.bot_client import FeishuBotClient

    # 懒加载，避免循环依赖
    _client: Optional[FeishuBotClient] = None

    def get_client(app_id: str = None, app_secret: str = None) -> FeishuBotClient:
        nonlocal _client
        if _client is None:
            _client = FeishuBotClient(
                app_id=app_id or os.getenv("FEISHU_APP_ID"),
                app_secret=app_secret or os.getenv("FEISHU_APP_SECRET"),
            )
        return _client

    def handler(params: dict) -> dict:
        operation = params.get("operation", "send")

        if operation == "send":
            receive_id = params.get("receive_id", "")
            message = params.get("message", "")
            if not receive_id or not message:
                return {"success": False, "error": "receive_id and message are required"}

            client = get_client(params.get("app_id"), params.get("app_secret"))
            result = client.send_message(receive_id, message, params.get("receive_id_type", "chat_id"))
            return {
                "success": result.get("code") == 0,
                "message_id": result.get("data", {}).get("message_id", ""),
                "error": result.get("msg", ""),
            }

        elif operation == "send_text":
            receive_id = params.get("receive_id", "")
            message = params.get("message", "")
            if not receive_id or not message:
                return {"success": False, "error": "receive_id and message are required"}

            client = get_client(params.get("app_id"), params.get("app_secret"))
            result = client.send_message(receive_id, message)
            return {
                "success": result.get("code") == 0,
                "message_id": result.get("data", {}).get("message_id", ""),
                "error": result.get("msg", ""),
            }

        elif operation == "start_listener":
            # 注意：这个操作会阻塞，不适合 skill handler
            return {
                "success": False,
                "error": "start_listener is not supported in handler mode. "
                         "Use: python -m integrations.feishu.run_bot"
            }

        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}

    registry.register(Skill(
        name=SKILL_NAME,
        description="飞书机器人：发送消息到飞书群/私聊",
        category="communication",
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["feishu", "bot", "send_message", "im"],
        handler=handler,
    ))
