"""
Feishu Event Client - 飞书事件订阅（WebSocket 长连接）

支持：
- 实时接收飞书消息事件
- 日历事件变更通知
- 长连接心跳维持
- 自动重连

使用方式（需要在飞书开放平台配置）：
1. 在 open.feishu.cn 创建企业自建应用
2. 配置事件订阅（需要申请权限）
3. 开启长连接接收事件

参考：
- 事件订阅文档: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/event-subscription-guide/event-list
- 卡片消息: https://open.feishu.cn/document/ukTMukTMukTM/uADOwUjLwgQ14DgMQMTN

事件类型：
- im.message.receive_v1: 收到消息
- calendar.v4.event.updated: 日历事件更新
- calendar.v4.event.created: 日历事件创建
- calendar.v4.event.deleted: 日历事件删除
"""

import asyncio
import json
import time
import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, Any, Optional, List


# ============================================================
# 事件模型
# ============================================================

@dataclass
class FeishuEvent:
    """飞书事件"""
    event_type: str
    event_id: str
    event_time: int
    schema: str
    headers: Dict[str, str] = field(default_factory=dict)
    payload: Dict[str, Any] = field(default_factory=dict)

    @property
    def message_text(self) -> str:
        """如果是消息事件，提取文本内容"""
        if self.event_type == "im.message.receive_v1":
            message = self.payload.get("message", {})
            content_str = message.get("content", "{}")
            try:
                content = json.loads(content_str)
                return content.get("text", "")
            except Exception:
                return content_str
        return ""


# ============================================================
# 事件处理器
# ============================================================

class FeishuEventHandler:
    """
    飞书事件处理器

    继承此类并覆盖 handle_xxx 方法来处理特定事件。
    """

    def handle_event(self, event: FeishuEvent) -> Any:
        """
        统一事件入口（分发到具体 handle_xxx）

        Returns:
            处理结果
        """
        handler_name = f"handle_{event.event_type.replace('.', '_')}"
        handler = getattr(self, handler_name, None)

        if handler and callable(handler):
            return handler(event)
        else:
            return self.handle_unknown(event)

    def handle_unknown(self, event: FeishuEvent) -> Any:
        """处理未知类型事件"""
        print(f"[FeishuEvent] Unknown event: {event.event_type}")

    # ---- 消息事件 ----

    def handle_im_message_receive_v1(self, event: FeishuEvent) -> Any:
        """收到消息"""
        message = event.payload.get("message", {})
        sender = event.payload.get("sender", {})
        chat_id = message.get("chat_id")
        content = event.message_text

        print(f"[FeishuEvent] Message from {sender.get('id')}: {content[:50]}")

        return {"handled": True, "event": event.event_type}

    # ---- 日历事件 ----

    def handle_calendar_v4_event_updated(self, event: FeishuEvent) -> Any:
        """日历事件更新"""
        calendar_event = event.payload.get("calendar_event", {})
        print(f"[FeishuEvent] Calendar updated: {calendar_event.get('summary', 'untitled')}")
        return {"handled": True}

    def handle_calendar_v4_event_created(self, event: FeishuEvent) -> Any:
        """日历事件创建"""
        calendar_event = event.payload.get("calendar_event", {})
        print(f"[FeishuEvent] Calendar created: {calendar_event.get('summary', 'untitled')}")
        return {"handled": True}

    def handle_calendar_v4_event_deleted(self, event: FeishuEvent) -> Any:
        """日历事件删除"""
        print(f"[FeishuEvent] Calendar deleted")
        return {"handled": True}


# ============================================================
# WebSocket 客户端
# ============================================================

class FeishuEventClient:
    """
    飞书事件订阅客户端（WebSocket 长连接）

    使用步骤：
    1. 创建客户端实例
    2. 注册事件处理器（继承 FeishuEventHandler）
    3. 调用 connect()

    Example:
        class MyHandler(FeishuEventHandler):
            def handle_im_message_receive_v1(self, event):
                print(f"收到消息: {event.message_text}")
                return {"ok": True}

        client = FeishuEventClient(
            app_id="cli_xxx",
            app_secret="xxx",
        )
        client.set_handler(MyHandler())
        await client.connect()
    """

    def __init__(
        self,
        app_id: str = None,
        app_secret: str = None,
        use_openclaw_config: bool = True,
    ):
        import os
        self.app_id = app_id
        self.app_secret = app_secret
        self.use_openclaw_config = use_openclaw_config

        self._handler: Optional[FeishuEventHandler] = None
        self._running = False
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._reconnect_delay = 5.0  # 重连延迟
        self._max_reconnect_delay = 60.0

        if use_openclaw_config:
            self._load_openclaw_config()

        if not self.app_id or not self.app_secret:
            raise ValueError("app_id and app_secret are required")

    def _load_openclaw_config(self):
        """从 openclaw.json 读取飞书配置"""
        import json
        from pathlib import Path

        possible_paths = [
            Path.home() / ".openclaw" / "openclaw.json",
        ]

        for path in possible_paths:
            if path.exists():
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        raw = f.read()
                    data = json.loads(raw)
                    if "channels" in data:
                        feishu = data["channels"].get("feishu", {})
                        self.app_id = feishu.get("appId") or self.app_id
                        self.app_secret = feishu.get("appSecret") or self.app_secret
                except Exception:
                    pass

    def set_handler(self, handler: FeishuEventHandler):
        """设置事件处理器"""
        self._handler = handler

    async def connect(self):
        """
        建立 WebSocket 长连接

        飞书事件订阅使用 WSS 协议：
        wss://open.feishu.cn/event/v1/ws
        """
        import websockets

        self._running = True
        reconnect_delay = self._reconnect_delay

        # 获取 WebSocket 端点
        ws_url = await self._get_websocket_url()

        print(f"[FeishuEvent] Connecting to {ws_url}")

        while self._running:
            try:
                async with websockets.connect(ws_url) as ws:
                    print("[FeishuEvent] Connected!")

                    # 接收并处理消息
                    async for raw_message in ws:
                        await self._handle_message(raw_message)

            except websockets.exceptions.ConnectionClosed as e:
                print(f"[FeishuEvent] Connection closed: {e}")
            except Exception as e:
                print(f"[FeishuEvent] Error: {e}")

            if self._running:
                print(f"[FeishuEvent] Reconnecting in {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, self._max_reconnect_delay)

    async def _get_websocket_url(self) -> str:
        """获取 WebSocket URL（需要先获取 access_token）"""
        import urllib.request

        # 获取 tenant access token
        token_url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        payload = json.dumps({
            "app_id": self.app_id,
            "app_secret": self.app_secret
        }).encode("utf-8")

        req = urllib.request.Request(
            token_url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))

        token = result.get("tenant_access_token", "")

        # 获取 WebSocket URL（challenge 模式）
        challenge_url = "https://open.feishu.cn/open-apis/event/v1/ws/endpoint"
        req2 = urllib.request.Request(
            challenge_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="GET"
        )

        with urllib.request.urlopen(req2, timeout=15) as resp:
            result2 = json.loads(resp.read().decode("utf-8"))

        return result2.get("ws_endpoint", "wss://open.feishu.cn/event/v1/ws")

    async def _handle_message(self, raw_message: str):
        """处理收到的 WebSocket 消息"""
        try:
            message = json.loads(raw_message)
            schema = message.get("schema", "")
            event_type = message.get("header", {}).get("event_type", "")

            if schema == "https://open.feishu.cn/schema/2.0/x509" or not event_type:
                # 可能是 challenge 响应，忽略
                return

            event = FeishuEvent(
                event_type=event_type,
                event_id=message.get("header", {}).get("event_id", ""),
                event_time=message.get("header", {}).get("create_time", 0),
                schema=schema,
                payload=message.get("event", {}),
                headers=message.get("header", {}),
            )

            print(f"[FeishuEvent] Received: {event.event_type}")

            if self._handler:
                try:
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None, self._handler.handle_event, event
                        ),
                        timeout=10.0
                    )
                except Exception as e:
                    print(f"[FeishuEvent] Handler error: {e}")

        except json.JSONDecodeError:
            print(f"[FeishuEvent] Invalid JSON: {raw_message[:100]}")

    def disconnect(self):
        """断开连接"""
        self._running = False
        if self._writer:
            self._writer.close()


# ============================================================
# 同步封装（用于非异步环境）
# ============================================================

class FeishuEventThread:
    """
    在独立线程中运行飞书事件客户端

    Example:
        handler = MyHandler()
        client = FeishuEventThread(handler=handler)
        client.start()
        # ...
        client.stop()
    """

    def __init__(
        self,
        handler: FeishuEventHandler = None,
        app_id: str = None,
        app_secret: str = None,
    ):
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._client: Optional[FeishuEventClient] = None

        if handler:
            self._client = FeishuEventClient(
                app_id=app_id,
                app_secret=app_secret,
            )
            self._client.set_handler(handler)

    def start(self):
        """启动事件监听线程"""
        def run():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            if self._client:
                self._loop.run_until_complete(self._client.connect())

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        print("[FeishuEventThread] Started")

    def stop(self):
        """停止事件监听"""
        if self._client:
            self._client.disconnect()
        if self._thread:
            self._thread.join(timeout=5)
        print("[FeishuEventThread] Stopped")
