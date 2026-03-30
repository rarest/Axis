"""
Feishu Calendar Skill - 飞书日历集成

使用飞书开放平台日历 API 实现真实的日程管理。
支持创建、查询、更新、删除日程事件。

API 文档: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/calendar-v1/calendar/list
"""

import os
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

# 飞书 Calendar Client
try:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from integrations.feishu.calendar_client import (
        FeishuCalendarClient,
        FeishuAPIError,
        create_feishu_calendar_client,
    )
    FEISHU_CALENDAR_AVAILABLE = True
except ImportError:
    FEISHU_CALENDAR_AVAILABLE = False


class FeishuCalendarSkill:
    """
    飞书日历技能
    
    提供真实的飞书日历操作能力。
    当没有配置飞书凭证时，回退到模拟模式。
    """
    
    name = "calendar"
    description = "管理日程安排、创建会议、设置提醒（飞书日历）"
    category = "productivity"
    
    def __init__(
        self,
        client: Optional[FeishuCalendarClient] = None,
        use_mock: bool = False,
    ):
        """
        初始化飞书日历技能
        
        Args:
            client: FeishuCalendarClient 实例，如果为 None 则自动创建
            use_mock: 强制使用 mock 模式
        """
        self.use_mock = use_mock
        
        if not use_mock and FEISHU_CALENDAR_AVAILABLE:
            try:
                self.client = client or create_feishu_calendar_client()
                # 测试连接
                self.client.ensure_token()
                self._connected = True
            except Exception as e:
                print(f"[FeishuCalendar] Failed to connect: {e}, using mock mode")
                self.client = None
                self._connected = False
        else:
            self.client = None
            self._connected = False
        
        # Mock 数据存储
        self._mock_events: List[Dict] = []
        self._init_mock_events()
    
    def _init_mock_events(self):
        """初始化模拟日程数据"""
        now = datetime.now()
        
        self._mock_events = [
            {
                "id": "mock_event_001",
                "title": "AI-OS 项目周会",
                "description": "讨论 Phase 2 开发进度",
                "start_time": (now + timedelta(days=1, hours=2)).isoformat(),
                "end_time": (now + timedelta(days=1, hours=3)).isoformat(),
                "attendees": ["user@example.com"],
                "location": "线上会议",
                "status": "confirmed"
            },
            {
                "id": "mock_event_002",
                "title": "Axis 产品规划评审",
                "description": "评审 Phase 2 产品路线图",
                "start_time": (now + timedelta(days=3, hours=10)).isoformat(),
                "end_time": (now + timedelta(days=3, hours=11)).isoformat(),
                "attendees": [],
                "location": "",
                "status": "pending"
            }
        ]
    
    def execute(self, params: dict) -> dict:
        """
        执行日历操作
        
        Args:
            params: {
                "operation": str,       # create | list | update | delete | search
                "title": str,           # 事件标题
                "description": str,     # 事件描述
                "start_time": str,      # 开始时间 ISO 格式
                "end_time": str,       # 结束时间 ISO 格式
                "attendees": list,      # 参与者邮箱
                "event_id": str,        # 事件ID
                "date": str,            # 查询日期 "YYYY-MM-DD"
                "query": str,           # 搜索关键词
            }
        """
        operation = params.get("operation", "list")
        
        if self._connected and self.client:
            return self._execute_real(operation, params)
        else:
            return self._execute_mock(operation, params)
    
    def _execute_real(self, operation: str, params: dict) -> dict:
        """使用真实飞书 API 执行"""
        try:
            if operation == "create":
                return self._create_event_real(params)
            elif operation == "list":
                return self._list_events_real(params)
            elif operation == "update":
                return self._update_event_real(params)
            elif operation == "delete":
                return self._delete_event_real(params)
            elif operation == "search":
                return self._search_events_real(params)
            else:
                return {"success": False, "error": f"Unknown operation: {operation}"}
        except FeishuAPIError as e:
            return {"success": False, "error": f"Feishu API Error: {e.message}"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _execute_mock(self, operation: str, params: dict) -> dict:
        """使用 Mock 数据执行"""
        if operation == "create":
            return self._create_event_mock(params)
        elif operation == "list":
            return self._list_events_mock(params)
        elif operation == "update":
            return self._update_event_mock(params)
        elif operation == "delete":
            return self._delete_event_mock(params)
        elif operation == "search":
            return self._search_events_mock(params)
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}
    
    # ==================== 真实 API 实现 ====================
    
    def _create_event_real(self, params: dict) -> dict:
        """创建真实事件"""
        title = params.get("title", "Untitled Event")
        description = params.get("description", "")
        start_time = params.get("start_time")
        end_time = params.get("end_time")
        attendees = params.get("attendees", [])
        location = params.get("location", "")
        
        if not start_time or not end_time:
            return {"success": False, "error": "start_time and end_time are required"}
        
        event = self.client.create_event(
            title=title,
            description=description,
            start_time=start_time,
            end_time=end_time,
            attendees=attendees if attendees else None,
            location=location,
        )
        
        return {
            "success": True,
            "event": event.to_dict(),
            "message": f"Event '{title}' created in Feishu Calendar",
            "provider": "feishu"
        }
    
    def _list_events_real(self, params: dict) -> dict:
        """列出真实事件"""
        date_str = params.get("date")
        
        start_time = None
        end_time = None
        
        if date_str:
            # 将日期字符串转为 ISO 格式时间范围
            try:
                date_obj = datetime.fromisoformat(date_str)
                start_time = date_obj.replace(hour=0, minute=0, second=0).isoformat()
                end_time = date_obj.replace(hour=23, minute=59, second=59).isoformat()
            except ValueError:
                # 假设是 YYYY-MM-DD 格式
                start_time = f"{date_str}T00:00:00"
                end_time = f"{date_str}T23:59:59"
        
        events = self.client.list_events(
            start_time=start_time,
            end_time=end_time,
        )
        
        return {
            "success": True,
            "events": [e.to_dict() for e in events],
            "count": len(events),
            "provider": "feishu"
        }
    
    def _update_event_real(self, params: dict) -> dict:
        """更新真实事件"""
        event_id = params.get("event_id")
        if not event_id:
            return {"success": False, "error": "event_id is required"}
        
        event = self.client.update_event(
            event_id=event_id,
            title=params.get("title"),
            description=params.get("description"),
            start_time=params.get("start_time"),
            end_time=params.get("end_time"),
            location=params.get("location"),
        )
        
        return {
            "success": True,
            "event": event.to_dict(),
            "message": f"Event '{event.title}' updated",
            "provider": "feishu"
        }
    
    def _delete_event_real(self, params: dict) -> dict:
        """删除真实事件"""
        event_id = params.get("event_id")
        if not event_id:
            return {"success": False, "error": "event_id is required"}
        
        self.client.delete_event(event_id)
        
        return {
            "success": True,
            "message": f"Event '{event_id}' deleted",
            "provider": "feishu"
        }
    
    def _search_events_real(self, params: dict) -> dict:
        """搜索真实事件"""
        query = params.get("query", "")
        date_str = params.get("date")
        
        start_time = None
        end_time = None
        
        if date_str:
            start_time = f"{date_str}T00:00:00"
            end_time = f"{date_str}T23:59:59"
        
        events = self.client.search_events(
            query=query,
            start_time=start_time,
            end_time=end_time,
        )
        
        return {
            "success": True,
            "events": [e.to_dict() for e in events],
            "count": len(events),
            "provider": "feishu"
        }
    
    # ==================== Mock 实现 ====================
    
    def _create_event_mock(self, params: dict) -> dict:
        """创建 Mock 事件"""
        import uuid
        
        title = params.get("title", "Untitled Event")
        description = params.get("description", "")
        start_time = params.get("start_time") or datetime.now().isoformat()
        end_time = params.get("end_time") or (datetime.now() + timedelta(hours=1)).isoformat()
        attendees = params.get("attendees", [])
        location = params.get("location", "")
        
        event = {
            "id": f"mock_{uuid.uuid4().hex[:8]}",
            "title": title,
            "description": description,
            "start_time": start_time,
            "end_time": end_time,
            "attendees": attendees,
            "location": location,
            "status": "confirmed"
        }
        
        self._mock_events.append(event)
        
        return {
            "success": True,
            "event": event,
            "message": f"[Mock] Event '{title}' created",
            "provider": "mock"
        }
    
    def _list_events_mock(self, params: dict) -> dict:
        """列出 Mock 事件"""
        date_str = params.get("date")
        
        if date_str:
            filtered = [e for e in self._mock_events if e["start_time"].startswith(date_str)]
        else:
            filtered = self._mock_events
        
        filtered.sort(key=lambda e: e["start_time"])
        
        return {
            "success": True,
            "events": filtered,
            "count": len(filtered),
            "provider": "mock"
        }
    
    def _update_event_mock(self, params: dict) -> dict:
        """更新 Mock 事件"""
        event_id = params.get("event_id")
        
        for event in self._mock_events:
            if event["id"] == event_id:
                if "title" in params:
                    event["title"] = params["title"]
                if "description" in params:
                    event["description"] = params["description"]
                if "start_time" in params:
                    event["start_time"] = params["start_time"]
                if "end_time" in params:
                    event["end_time"] = params["end_time"]
                if "location" in params:
                    event["location"] = params["location"]
                
                return {
                    "success": True,
                    "event": event,
                    "message": f"[Mock] Event '{event['title']}' updated",
                    "provider": "mock"
                }
        
        return {
            "success": False,
            "error": f"Event '{event_id}' not found"
        }
    
    def _delete_event_mock(self, params: dict) -> dict:
        """删除 Mock 事件"""
        event_id = params.get("event_id")
        
        for i, event in enumerate(self._mock_events):
            if event["id"] == event_id:
                deleted = self._mock_events.pop(i)
                return {
                    "success": True,
                    "message": f"[Mock] Event '{deleted['title']}' deleted",
                    "provider": "mock"
                }
        
        return {
            "success": False,
            "error": f"Event '{event_id}' not found"
        }
    
    def _search_events_mock(self, params: dict) -> dict:
        """搜索 Mock 事件"""
        query = params.get("query", "").lower()
        
        results = [
            e for e in self._mock_events
            if query in e["title"].lower() or query in e.get("description", "").lower()
        ]
        
        return {
            "success": True,
            "events": results,
            "count": len(results),
            "provider": "mock"
        }
    
    def is_connected(self) -> bool:
        """检查是否连接到真实飞书 API"""
        return self._connected
    
    def get_capabilities(self) -> list:
        return [
            "calendar", "schedule", "meeting", "event",
            "日程", "会议", "创建日程", "查看日程"
        ]
