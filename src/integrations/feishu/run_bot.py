"""
飞书 Bot 启动脚本

将 Axis 作为飞书机器人接入飞书群聊/私聊。

使用方式：
    python -m integrations.feishu.run_bot

前置条件：
1. 在飞书开放平台创建企业自建应用
2. 开启"机器人"功能
3. 申请权限：im:message、im:message:send_as_bot
4. 事件订阅：im.message.receive_v1（长连接模式，无需公网地址）

环境变量：
    FEISHU_APP_ID=cli_xxx
    FEISHU_APP_SECRET=xxx
"""

import sys
import asyncio
import os
from pathlib import Path

project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from dotenv import load_dotenv
load_dotenv(dotenv_path=str(project_root / ".env"), override=True)

from integrations.feishu.bot_client import FeishuBotClient, FeishuBotHandler
from core.goal_agent import GoalAgent, GoalStatus
from core.planner.task_planner import TaskPlanner
from core.skill.skill_registry import SkillRegistry
from core.intent.intent_engine import IntentEngine


class AxisBotHandler(FeishuBotHandler):
    """
    Axis Bot 事件处理器

    接收飞书消息 → 交给 GoalAgent 执行 → 结果发回飞书
    """

    def __init__(self, goal_agent: GoalAgent):
        self.goal_agent = goal_agent
        self._processing = set()  # message_id -> 防止重复处理

    async def handle_text_message(self, event) -> str:
        """处理文本消息，返回回复文本"""
        text = event.text.strip()
        message_id = event.message_id
        chat_id = event.chat_id

        # 防重：同一 message_id 不处理两次
        if message_id in self._processing:
            return ""  # 已处理过
        self._processing.add(message_id)

        if not text:
            return ""

        # 过滤：忽略 bot 自己的消息
        if event.is_bot_message:
            return ""

        print(f"\n[FeishuBot] Received from {event.sender_id}: {text[:80]}")

        try:
            # 交给 GoalAgent 执行
            report = await self.goal_agent.run(text, verbose=False)

            # 生成回复
            if report.status == GoalStatus.COMPLETED:
                reply = (
                    f"OK! {report.completed_steps} steps done in {report.total_duration_ms/1000:.1f}s\n"
                )
                if report.executions:
                    for e in report.executions:
                        reply += f"\n- [{e.status.value}] {e.description[:50]}"
                return reply

            elif report.status == GoalStatus.ABORTED:
                reply = f"部分完成：{report.completed_steps}/{report.total_steps} steps"
                if report.all_errors:
                    reply += f"\n问题：{report.all_errors[0][:80]}"
                return reply

            else:
                return f"执行失败：{report.status.value}"

        except Exception as e:
            return f"执行出错：{str(e)[:100]}"

        finally:
            # 清理
            self._processing.discard(message_id)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Axis Feishu Bot")
    parser.add_argument("--app-id", type=str, default=None, help="Feishu App ID")
    parser.add_argument("--app-secret", type=str, default=None, help="Feishu App Secret")
    parser.add_argument("--test", action="store_true", help="Test mode: echo back received messages")
    args = parser.parse_args()

    print("=" * 60)
    print("  Axis Feishu Bot - 飞书机器人")
    print("=" * 60)

    app_id = args.app_id or os.getenv("FEISHU_APP_ID")
    app_secret = args.app_secret or os.getenv("FEISHU_APP_SECRET")

    if not app_id or not app_secret:
        print("ERROR: FEISHU_APP_ID and FEISHU_APP_SECRET must be set")
        print("  export FEISHU_APP_ID=cli_xxx")
        print("  export FEISHU_APP_SECRET=xxx")
        return

    if args.test:
        print("\n[TEST MODE] Echo back all messages")
        handler = FeishuBotHandler.__new__(FeishuBotHandler)
        handler.goal_agent = None
        handler._processing = set()

        async def echo_handler(event):
            if not event.text.strip() or event.is_bot_message:
                return ""
            print(f"  -> Echo: {event.text[:50]}")
            return f"Echo: {event.text}"

        handler.handle_text_message = echo_handler
    else:
        print("\n[GOAL AGENT MODE] Execute with GoalAgent")
        registry = SkillRegistry()
        planner = TaskPlanner()
        intent_engine = IntentEngine()

        goal_agent = GoalAgent(
            planner=planner,
            skill_registry=registry,
            intent_engine=intent_engine,
            max_retries=1,
            max_steps=20,
        )
        handler = AxisBotHandler(goal_agent)

    client = FeishuBotClient(
        app_id=app_id,
        app_secret=app_secret,
        handler=handler,
    )

    print(f"\nApp ID: {app_id}")
    print("Connecting to Feishu...\n")

    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\n[FeishuBot] Shutting down...")
        client.stop()


if __name__ == "__main__":
    main()
