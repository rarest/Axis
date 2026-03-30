"""
Feishu Bot Client - 飞书机器人客户端

功能：
- 长连接 WebSocket 接收飞书消息事件
- 发送消息到飞书（私聊/群聊）
- 自动重连 + 心跳维持

使用方式：

```python
from integrations.feishu.bot_client import FeishuBotClient, FeishuBotHandler

class MyBotHandler(FeishuBotHandler):
    async def handle_text_message(self, event):
        text = event.message_text
        chat_id = event.chat_id
        return f"收到: {text}"

client = FeishuBotClient(
    app_id="cli_xxx",
    app_secret="xxx",
    handler=MyBotHandler(),
)
await client.run()  # 阻塞，运行在长连接上
```

需要配置（飞书开放平台）：
1. 创建企业自建应用，启用机器人
2. 权限：im:message、im:message:send_as_bot
3. 开启长连接（无需公网地址）
"""

import asyncio
import json
import time
import uuid
import threading
import urllib.request
import urllib.error
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable, Any, Optional


BASE_URL = "https://open.feishu.cn/open-apis"
WS_BASE = "wss://open.feishu.cn/event-callback-endpoint"


# ============================================================
# 事件模型
# ============================================================

@dataclass
class FeishuMessageEvent:
    """飞书消息事件"""
    event_type: str = "im.message.receive_v1"
    message_id: str = ""
    chat_id: str = ""
    sender_id: str = ""
    sender_type: str = ""  # user / bot
    message_type: str = ""  # text / image / card ...
    content: str = ""       # 原始 content JSON 字符串
    text: str = ""          # 解析后的纯文本
    create_time: int = 0

    @property
    def is_bot_message(self) -> bool:
        return self.sender_type == "bot"


@dataclass
class FeishuMessage:
    """待发送的消息"""
    receive_id: str       # chat_id 或 user_id
    receive_id_type: str = "chat_id"
    msg_type: str = "text"
    content: dict = field(default_factory=dict)
    uuid: str = ""


# ============================================================
# Bot Handler（用户继承实现）
# ============================================================

class FeishuBotHandler:
    """
    飞书 Bot 事件处理器

    继承并覆盖 handle_xxx 方法来处理不同事件。
    """

    async def handle_text_message(self, event: FeishuMessageEvent) -> str:
        """
        处理文本消息

        Args:
            event: 解析后的事件对象

        Returns:
            回复文本（空字符串表示不回复）
        """
        return ""

    async def handle_event(self, event_data: dict) -> Any:
        """
        统一事件入口（分发到具体 handler）
        """
        event_type = event_data.get("event_type", "")

        if event_type == "im.message.receive_v1":
            return await self._handle_message_receive(event_data)

        # 其他事件类型：日历等
        return None

    async def _handle_message_receive(self, data: dict) -> Any:
        """处理消息接收事件"""
        sender = data.get("sender", {})
        message = data.get("message", {})

        try:
            content = json.loads(message.get("content", "{}"))
        except Exception:
            content = {}

        text = content.get("text", "") if isinstance(content, dict) else str(content)

        event = FeishuMessageEvent(
            event_type="im.message.receive_v1",
            message_id=message.get("message_id", ""),
            chat_id=data.get("chat_id", ""),
            sender_id=sender.get("sender_id", {}).get("open_id", ""),
            sender_type=sender.get("sender_type", ""),
            message_type=message.get("msg_type", "text"),
            content=message.get("content", "{}"),
            text=text,
            create_time=int(message.get("create_time", 0)),
        )

        return await self.handle_text_message(event)


# ============================================================
# Bot Client
# ============================================================

class FeishuBotClient:
    """
    飞书 Bot 客户端

    使用长连接模式（WebSocket），无需公网地址。
    """

    def __init__(
        self,
        app_id: Optional[str] = None,
        app_secret: Optional[str] = None,
        handler: Optional[FeishuBotHandler] = None,
    ):
        import os
        self.app_id = app_id or os.getenv("FEISHU_APP_ID")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET")
        self.handler = handler or FeishuBotHandler()

        self._tenant_access_token: Optional[str] = None
        self._token_expires_at: float = 0
        self._ws: Optional[Any] = None
        self._ws_url: str = ""
        self._running: bool = False
        self._ping_task: Optional[asyncio.Task] = None

        if not self.app_id or not self.app_secret:
            raise ValueError("FEISHU_APP_ID and FEISHU_APP_SECRET must be set")

    # ============================================================
    # Token 管理
    # ============================================================

    def ensure_token(self) -> str:
        """确保有有效的 tenant_access_token"""
        import time
        if self._tenant_access_token and time.time() < self._token_expires_at - 300:
            return self._tenant_access_token
        self._tenant_access_token = self._fetch_token()
        return self._tenant_access_token

    def _fetch_token(self) -> str:
        """获取 tenant_access_token"""
        url = f"{BASE_URL}/auth/v3/tenant_access_token/internal"
        payload = json.dumps({"app_id": self.app_id, "app_secret": self.app_secret}).encode()
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
                if data.get("code") != 0:
                    raise Exception(f"Token error: {data}")
                self._token_expires_at = time.time() + data.get("expire", 7200)
                return data["tenant_access_token"]
        except Exception as e:
            raise Exception(f"Failed to get token: {e}")

    # ============================================================
    # 消息发送
    # ============================================================

    def send_message(
        self,
        receive_id: str,
        text: str,
        receive_id_type: str = "chat_id",
    ) -> dict:
        """
        发送文本消息

        Args:
            receive_id: 接收者 ID（chat_id 或 open_id）
            text: 消息文本
            receive_id_type: "chat_id" 或 "open_id"

        Returns:
            API 响应 dict
        """
        token = self.ensure_token()
        url = f"{BASE_URL}/im/v1/messages?receive_id_type={receive_id_type}"
        payload = json.dumps({
            "receive_id": receive_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        }).encode()

        req = urllib.request.Request(
            url, data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8")
            return {"code": e.code, "msg": body}
        except Exception as e:
            return {"code": -1, "msg": str(e)}

    def send_text_reply(self, event: FeishuMessageEvent, text: str) -> dict:
        """便捷方法：回复消息事件（直接用 event 的 chat_id）"""
        return self.send_message(event.chat_id, text)

    # ============================================================
    # WebSocket 长连接
    # ============================================================

    async def run(self):
        """
        启动长连接（阻塞运行）
        """
        self._running = True
        reconnect_delay = 5

        while self._running:
            try:
                await self._connect_ws()
                reconnect_delay = 5  # 重置重连延迟
            except Exception as e:
                print(f"[FeishuBot] WebSocket error: {e}")
                if not self._running:
                    break
                print(f"[FeishuBot] Reconnecting in {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, 60)

    async def _connect_ws(self):
        """建立 WebSocket 长连接"""
        import websockets

        token = self.ensure_token()

        # 构建 WSS URL（飞书长连接格式）
        # wss://open.feishu.cn/event-callback-endpoint?app_id=xxx&app_secret=xxx
        params = urllib.parse.urlencode({
            "app_id": self.app_id,
            "app_secret": self.app_secret,
        })
        ws_url = f"{WS_BASE}?{params}"

        print(f"[FeishuBot] Connecting to Feishu WebSocket...")
        self._ws = await websockets.connect(ws_url, ping_interval=None)

        print(f"[FeishuBot] Connected. Waiting for events...")

        # 启动心跳
        self._ping_task = asyncio.create_task(self._ping_loop())

        async for raw in self._ws:
            try:
                msg = json.loads(raw)
                await self._dispatch(msg)
            except Exception as e:
                print(f"[FeishuBot] Error dispatching message: {e}")

    async def _dispatch(self, msg: dict):
        """分发消息到 handler"""
        try:
            result = await self.handler.handle_event(msg)

            # 如果 handler 返回文本，自动回复
            if result and isinstance(result, str) and result:
                # 尝试获取 chat_id
                chat_id = msg.get("chat_id", "")
                if not chat_id:
                    # 从 event payload 里取
                    event_data = msg.get("event", {})
                    chat_id = event_data.get("chat_id", "")

                if chat_id:
                    reply = self.send_message(chat_id, result)
                    if reply.get("code") == 0:
                        print(f"[FeishuBot] Reply sent: {result[:50]}...")
                    else:
                        print(f"[FeishuBot] Reply failed: {reply}")
        except Exception as e:
            print(f"[FeishuBot] Handler error: {e}")

    async def _ping_loop(self):
        """心跳保活"""
        import websockets
        while self._running and self._ws:
            try:
                await asyncio.sleep(25)
                if self._ws:
                    pong = await self._ws.ping()
            except Exception:
                break

    def stop(self):
        """停止客户端"""
        self._running = False
        if self._ws:
            asyncio.create_task(self._ws.close())
        if self._ping_task:
            self._ping_task.cancel()


# ============================================================
# 便捷函数
# ============================================================

def send_message(receive_id: str, text: str, app_id: str = None, app_secret: str = None) -> dict:
    """
    便捷函数：发送飞书消息（无需实例化）

    ```python
    from integrations.feishu.bot_client import send_message
    send_message("chat_xxx", "Hello from Axis!")
    ```
    """
    client = FeishuBotClient(app_id=app_id, app_secret=app_secret)
    return client.send_message(receive_id, text)
