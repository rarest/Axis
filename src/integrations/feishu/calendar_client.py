"""
Feishu Calendar Client - 飞书日历 API 集成

支持：
- 获取日历列表
- 创建/查询/更新/删除日程事件
- 花生API文档: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/calendar-v1/calendar/list
"""

import os
import json
import urllib.request
import urllib.error
import urllib.parse
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import Optional, List, Any, Dict


# ============================================================
# 数据模型
# ============================================================

@dataclass
class FeishuEvent:
    """飞书日历事件"""
    calendar_id: str
    event_id: str
    title: str
    description: str = ""
    start_time: str = ""  # RFC3339格式
    end_time: str = ""
    attendees: List[str] = field(default_factory=list)
    location: str = ""
    status: str = "pending"  # pending | confirmed | cancelled
    recurrence: str = ""  # RRULE 字符串
    reminders: List[Dict] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    
    @classmethod
    def from_feishu_response(cls, calendar_id: str, data: dict) -> "FeishuEvent":
        """从飞书 API 响应构建事件对象"""
        start = data.get("start_time", {})
        end = data.get("end_time", {})
        
        # v4 API: start_time may have "timestamp" (Unix) or "datetime" (RFC3339)
        start_time = start.get("timestamp", start.get("datetime", ""))
        end_time = end.get("timestamp", end.get("datetime", ""))
        
        # Convert Unix timestamp to readable format
        if start_time and start_time.isdigit():
            import datetime
            start_dt = datetime.datetime.fromtimestamp(int(start_time))
            start_time = start_dt.isoformat()
        if end_time and end_time.isdigit():
            import datetime
            end_dt = datetime.datetime.fromtimestamp(int(end_time))
            end_time = end_dt.isoformat()
        
        return cls(
            calendar_id=calendar_id,
            event_id=data.get("event_id", ""),
            title=data.get("summary", "Untitled"),
            description=data.get("description", ""),
            start_time=start_time,
            end_time=end_time,
            location=data.get("location", {}).get("name", ""),
            status=data.get("status", "pending"),
            recurrence=data.get("recurrence", ""),
            reminders=data.get("reminders", []),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )
    
    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 飞书日历客户端
# ============================================================

class FeishuCalendarClient:
    """
    飞书日历 API 客户端
    
    使用方式:
    1. 设置 app_id 和 app_secret（环境变量或直接传入）
    2. 调用 ensure_token() 获取访问令牌
    3. 使用各方法操作日历
    """
    
    BASE_URL = "https://open.feishu.cn/open-apis"
    API_VERSION = "v4"
    
    # 日历 API v4 端点
    ENDPOINTS = {
        "token": "/auth/v3/tenant_access_token/internal",
        "calendars": "/calendar/v4/calendars",
        "events": "/calendar/v4/calendars/{calendar_id}/events",
        "event": "/calendar/v4/calendars/{calendar_id}/events/{event_id}",
        "primary_calendar": "/calendar/v4/calendars/primary",
    }
    
    def __init__(
        self,
        app_id: Optional[str] = None,
        app_secret: Optional[str] = None,
        user_access_token: Optional[str] = None,
    ):
        """
        初始化飞书日历客户端
        
        Args:
            app_id: 飞书应用的 App ID
            app_secret: 飞书应用的 App Secret
            user_access_token: 用户访问令牌（OAuth获取，较长有效期）
                             如果提供则优先使用用户令牌
        """
        self.app_id = app_id or os.getenv("FEISHU_APP_ID")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET")
        self.user_access_token = user_access_token
        
        self._tenant_access_token: Optional[str] = None
        self._token_expires_at: float = 0
    
    # ==================== 认证 ====================
    
    def _get_token_url(self) -> str:
        return f"{self.BASE_URL}{self.ENDPOINTS['token']}"
    
    def ensure_token(self) -> str:
        """
        确保拥有有效的访问令牌
        优先使用用户令牌，否则获取 tenant 令牌
        """
        if self.user_access_token:
            return self.user_access_token
        
        # 检查 tenant token 是否过期（提前5分钟）
        import time
        if self._tenant_access_token and time.time() < self._token_expires_at - 300:
            return self._tenant_access_token
        
        return self._fetch_tenant_token()
    
    def _fetch_tenant_token(self) -> str:
        """获取 tenant 访问令牌"""
        if not self.app_id or not self.app_secret:
            raise ValueError(
                "FEISHU_APP_ID and FEISHU_APP_SECRET must be set. "
                "Get them from https://open.feishu.cn/app"
            )
        
        payload = json.dumps({
            "app_id": self.app_id,
            "app_secret": self.app_secret
        }).encode("utf-8")
        
        req = urllib.request.Request(
            self._get_token_url(),
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise FeishuAPIError(f"Failed to get token: HTTP {e.code}: {error_body}")
        
        if result.get("code") != 0:
            raise FeishuAPIError(f"Failed to get token: {result.get('msg')}")
        
        import time
        self._tenant_access_token = result["tenant_access_token"]
        # 飞书 token 有效期 2 小时
        self._token_expires_at = time.time() + 7200
        
        return self._tenant_access_token
    
    # ==================== 工具方法 ====================
    
    def _api_url(self, endpoint_key: str, **kwargs) -> str:
        """构建 API URL"""
        template = self.ENDPOINTS[endpoint_key]
        return f"{self.BASE_URL}{template.format(**kwargs)}"
    
    def _parse_time_to_timestamp(self, time_str: str) -> str:
        """
        将 RFC3339/ISO 时间字符串转换为 Unix 时间戳（秒级）
        支持格式: 2026-03-28T10:00:00, 2026-03-28T10:00:00+08:00, 1774674200
        """
        import re
        
        # 如果已经是纯数字字符串，直接返回（假设是秒级时间戳）
        if time_str.isdigit():
            return time_str
        
        # 解析时间字符串
        try:
            # 尝试 RFC3339 / ISO 格式
            from datetime import datetime, timezone, timedelta
            
            # 移除 UTC 偏移量来处理
            tz_offset = None
            if '+' in time_str:
                main_part, offset = time_str.rsplit('+', 1)
                if ':' in offset:
                    h, m = offset.split(':')
                    tz_offset = timedelta(hours=int(h), minutes=int(m))
                else:
                    tz_offset = timedelta(hours=int(offset))
            elif time_str.endswith('Z'):
                main_part = time_str[:-1]
                tz_offset = timezone.utc
            else:
                main_part = time_str
            
            if tz_offset is None:
                tz_offset = timedelta(hours=8)  # 默认 Asia/Shanghai
            
            dt = datetime.fromisoformat(main_part)
            dt = dt.replace(tzinfo=tz_offset)
            
            return str(int(dt.timestamp()))
        except Exception:
            # 回退：返回当前时间 + 1小时
            from datetime import datetime, timezone, timedelta
            dt = datetime.now(timezone.utc) + timedelta(hours=1)
            return str(int(dt.timestamp()))
    
    def _request(
        self,
        method: str,
        url: str,
        payload: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> dict:
        """
        发送 API 请求
        
        Args:
            method: HTTP 方法
            url: API URL
            payload: 请求体 dict
            params: URL 查询参数
        """
        token = self.ensure_token()
        
        # 构建 URL（带查询参数）
        if params:
            query = urllib.parse.urlencode(params)
            url = f"{url}?{query}"
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        data = None
        if payload:
            data = json.dumps(payload).encode("utf-8")
        
        req = urllib.request.Request(
            url,
            data=data,
            headers=headers,
            method=method
        )
        
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise FeishuAPIError(f"API request failed: HTTP {e.code}: {error_body}")
        
        if result.get("code") != 0:
            raise FeishuAPIError(f"API error: code={result.get('code')}, msg={result.get('msg')}")
        
        return result.get("data", {})
    
    # ==================== 日历操作 ====================
    
    def list_calendars(self) -> List[Dict]:
        """
        获取日历列表
        GET /calendar/v1/calendars
        """
        data = self._request("GET", self._api_url("calendars"))
        return data.get("calendar_list", [])
    
    def get_primary_calendar(self) -> Dict:
        """
        获取主日历
        GET /calendar/v4/calendars/primary
        
        Returns:
            {"calendar": {...}} 格式，与 v1 兼容
        """
        data = self._request("GET", self._api_url("primary_calendar"))
        # v4 API 直接返回日历对象，包装成与 v1 兼容的格式
        return {"calendar": data}
    
    # ==================== 事件操作 ====================
    
    def list_events(
        self,
        calendar_id: str = "primary",
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 500,
    ) -> List[FeishuEvent]:
        """
        获取日历事件列表
        GET /calendar/v4/calendars/{calendar_id}/events
        
        Args:
            calendar_id: 日历 ID，"primary" 表示主日历
            start_time: RFC3339 格式起始时间
            end_time: RFC3339 格式结束时间
            limit: 最大返回数量（v4 API 最小 50）
        """
        if calendar_id == "primary":
            primary = self.get_primary_calendar()
            calendar_id = primary.get("calendar", {}).get("calendar_id", "primary")
        
        # v4 API: page_size 最小 50, 需要 lang 参数
        page_size = max(limit, 50)
        params = {"page_size": page_size, "lang": "zh_cn"}
        if start_time:
            params["start_time"] = start_time
        if end_time:
            params["end_time"] = end_time
        
        data = self._request(
            "GET",
            self._api_url("events", calendar_id=calendar_id),
            params=params
        )
        
        items = data.get("items", [])
        return [
            FeishuEvent.from_feishu_response(calendar_id, item)
            for item in items
        ][:limit]  # 但返回最多 limit 条
    
    def get_event(
        self,
        event_id: str,
        calendar_id: str = "primary",
    ) -> FeishuEvent:
        """
        获取单个事件详情
        GET /calendar/v1/calendars/{calendar_id}/events/{event_id}
        """
        if calendar_id == "primary":
            primary = self.get_primary_calendar()
            calendar_id = primary.get("calendar", {}).get("calendar_id", "primary")
        
        data = self._request(
            "GET",
            self._api_url("event", calendar_id=calendar_id, event_id=event_id),
        )
        
        return FeishuEvent.from_feishu_response(calendar_id, data)
    
    def create_event(
        self,
        title: str,
        start_time: str,
        end_time: str,
        description: str = "",
        attendees: Optional[List[str]] = None,
        location: str = "",
        calendar_id: str = "primary",
        reminders: Optional[List[Dict]] = None,
        recurrence: str = "",
    ) -> FeishuEvent:
        """
        创建日历事件
        POST /calendar/v4/calendars/{calendar_id}/events
        
        Args:
            title: 事件标题
            start_time: RFC3339 格式开始时间（或 Unix 时间戳字符串）
            end_time: RFC3339 格式结束时间（或 Unix 时间戳字符串）
            description: 事件描述
            attendees: 参与者邮箱列表
            location: 地点
            calendar_id: 日历 ID
            reminders: 提醒设置
            recurrence: RRULE 重复规则
        """
        if calendar_id == "primary":
            primary = self.get_primary_calendar()
            calendar_id = primary.get("calendar", {}).get("calendar_id", "primary")
        
        # v4 API 使用 Unix 时间戳（秒级）
        # 如果传入的是 RFC3339 格式，先转换
        start_ts, end_ts = self._parse_time_to_timestamp(start_time), self._parse_time_to_timestamp(end_time)
        
        payload = {
            "summary": title,
            "description": description,
            "start_time": {
                "timestamp": start_ts,
                "timezone": "Asia/Shanghai",
            },
            "end_time": {
                "timestamp": end_ts,
                "timezone": "Asia/Shanghai",
            },
        }
        
        if location:
            payload["location"] = {"name": location}
        
        if attendees:
            payload["attendees"] = [
                {"type": "third_party", "third_party_email": email}
                for email in attendees
            ]
            payload["anyone_can_edit"] = True
        
        if reminders:
            payload["reminders"] = reminders
        else:
            # 默认提前15分钟提醒
            payload["reminders"] = [{"minutes": 15}]
        
        if recurrence:
            payload["recurrence"] = recurrence
        
        data = self._request(
            "POST",
            self._api_url("events", calendar_id=calendar_id),
            payload=payload,
        )
        
        # v4 API create 返回 { "event": {...} }
        event_data = data.get("event", data)
        return FeishuEvent.from_feishu_response(calendar_id, event_data)
    
    def update_event(
        self,
        event_id: str,
        calendar_id: str = "primary",
        title: Optional[str] = None,
        description: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        location: Optional[str] = None,
    ) -> FeishuEvent:
        """
        更新日历事件
        PUT /calendar/v1/calendars/{calendar_id}/events/{event_id}
        """
        if calendar_id == "primary":
            primary = self.get_primary_calendar()
            calendar_id = primary.get("calendar", {}).get("calendar_id", "primary")
        
        update_fields = {}
        
        if title is not None:
            update_fields["summary"] = title
        if description is not None:
            update_fields["description"] = description
        if location is not None:
            update_fields["location"] = {"name": location}
        
        if start_time:
            update_fields["start_time"] = {
                "datetime": start_time,
                "timezone": "Asia/Shanghai",
            }
        if end_time:
            update_fields["end_time"] = {
                "datetime": end_time,
                "timezone": "Asia/Shanghai",
            }
        
        payload = {"update_fields": list(update_fields.keys()), **update_fields}
        
        data = self._request(
            "PUT",
            self._api_url("event", calendar_id=calendar_id, event_id=event_id),
            payload=payload,
        )
        
        return FeishuEvent.from_feishu_response(calendar_id, data)
    
    def delete_event(
        self,
        event_id: str,
        calendar_id: str = "primary",
    ) -> bool:
        """
        删除日历事件
        DELETE /calendar/v1/calendars/{calendar_id}/events/{event_id}
        """
        if calendar_id == "primary":
            primary = self.get_primary_calendar()
            calendar_id = primary.get("calendar", {}).get("calendar_id", "primary")
        
        self._request(
            "DELETE",
            self._api_url("event", calendar_id=calendar_id, event_id=event_id),
        )
        return True
    
    def search_events(
        self,
        query: str,
        calendar_id: str = "primary",
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
    ) -> List[FeishuEvent]:
        """
        搜索日历事件（按标题）
        需要飞书多云搜索能力，fallback 到 list + filter
        """
        events = self.list_events(
            calendar_id=calendar_id,
            start_time=start_time,
            end_time=end_time,
            limit=500,
        )
        
        query_lower = query.lower()
        return [
            e for e in events
            if query_lower in e.title.lower() or query_lower in e.description.lower()
        ]


# ============================================================
# 异常类
# ============================================================

class FeishuAPIError(Exception):
    """飞书 API 错误"""
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# ============================================================
# 便捷函数
# ============================================================

def create_feishu_calendar_client() -> FeishuCalendarClient:
    """创建飞书日历客户端（从环境变量）"""
    return FeishuCalendarClient()
