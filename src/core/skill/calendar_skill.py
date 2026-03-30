"""
Calendar Skill - 日历技能

与 Google Calendar / 飞书日历 集成
Phase 1: 模拟实现
"""

import os
from typing import Optional
from datetime import datetime, timedelta


class CalendarSkill:
    """日历技能"""
    
    name = "calendar"
    description = "管理日程安排、创建会议、设置提醒"
    category = "productivity"
    
    def __init__(self, provider: str = "mock"):
        self.provider = provider
        self.events = []  # Phase 1: 内存存储
    
    def execute(self, params: dict) -> dict:
        """
        执行日历操作
        
        Args:
            params: {
                "operation": str,       # create | list | update | delete
                "title": str,          # 日程标题
                "description": str,    # 描述
                "start_time": str,     # 开始时间 ISO 格式
                "end_time": str,       # 结束时间 ISO 格式
                "attendees": list,     # 参与者邮箱
                "event_id": str,       # 事件ID（用于 update/delete）
            }
        """
        operation = params.get("operation", "list")
        
        if operation == "create":
            return self._create_event(params)
        elif operation == "list":
            return self._list_events(params)
        elif operation == "update":
            return self._update_event(params)
        elif operation == "delete":
            return self._delete_event(params)
        elif operation == "search":
            return self._search_events(params)
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}
    
    def _create_event(self, params: dict) -> dict:
        """创建日程"""
        import uuid
        
        title = params.get("title", "Untitled Event")
        description = params.get("description", "")
        start_time = params.get("start_time")
        end_time = params.get("end_time")
        attendees = params.get("attendees", [])
        
        event_id = str(uuid.uuid4())[:8]
        
        event = {
            "id": event_id,
            "title": title,
            "description": description,
            "start_time": start_time or datetime.now().isoformat(),
            "end_time": end_time or (datetime.now() + timedelta(hours=1)).isoformat(),
            "attendees": attendees,
            "created_at": datetime.now().isoformat()
        }
        
        self.events.append(event)
        
        return {
            "success": True,
            "event": event,
            "message": f"Event '{title}' created successfully"
        }
    
    def _list_events(self, params: dict) -> dict:
        """列出日程"""
        date_str = params.get("date")  # e.g., "2026-03-26"
        
        if date_str:
            filtered = [e for e in self.events if e["start_time"].startswith(date_str)]
        else:
            filtered = self.events
        
        # 按时间排序
        filtered.sort(key=lambda e: e["start_time"])
        
        return {
            "success": True,
            "events": filtered,
            "count": len(filtered)
        }
    
    def _update_event(self, params: dict) -> dict:
        """更新日程"""
        event_id = params.get("event_id")
        
        for event in self.events:
            if event["id"] == event_id:
                if "title" in params:
                    event["title"] = params["title"]
                if "description" in params:
                    event["description"] = params["description"]
                if "start_time" in params:
                    event["start_time"] = params["start_time"]
                if "end_time" in params:
                    event["end_time"] = params["end_time"]
                
                return {
                    "success": True,
                    "event": event,
                    "message": f"Event '{event['title']}' updated"
                }
        
        return {
            "success": False,
            "error": f"Event '{event_id}' not found"
        }
    
    def _delete_event(self, params: dict) -> dict:
        """删除日程"""
        event_id = params.get("event_id")
        
        for i, event in enumerate(self.events):
            if event["id"] == event_id:
                deleted = self.events.pop(i)
                return {
                    "success": True,
                    "message": f"Event '{deleted['title']}' deleted"
                }
        
        return {
            "success": False,
            "error": f"Event '{event_id}' not found"
        }
    
    def _search_events(self, params: dict) -> dict:
        """搜索日程"""
        query = params.get("query", "").lower()
        
        results = [
            e for e in self.events
            if query in e["title"].lower() or query in e.get("description", "").lower()
        ]
        
        return {
            "success": True,
            "events": results,
            "count": len(results)
        }
    
    def get_capabilities(self) -> list:
        return ["calendar", "schedule", "meeting", "event", "日程", "会议"]
