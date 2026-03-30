"""
Feishu Mail Client - 飞书邮件 API 集成

支持：
- 获取邮件列表
- 读取邮件内容
- 发送邮件

API 文档: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/mail-v1/mailbox/list
"""

import os
import json
import urllib.request
import urllib.error
import urllib.parse
import base64
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional, List, Dict, Any


# ============================================================
# 数据模型
# ============================================================

@dataclass
class FeishuMail:
    """飞书邮件"""
    mail_id: str
    subject: str
    sender: str           # 发件人邮箱
    to_recipients: List[str]   # 收件人列表
    cc_recipients: List[str] = field(default_factory=list)   # 抄送
    body: str = ""       # 邮件正文（纯文本）
    body_html: str = ""   # HTML 正文
    receive_time: str = ""    # 收到时间
    is_read: bool = False
    has_attachments: bool = False
    attachments: List[Dict] = field(default_factory=list)
    labels: List[str] = field(default_factory=list)
    starred: bool = False
    provider: str = "feishu"

    @classmethod
    def from_feishu_response(cls, data: dict) -> "FeishuMail":
        """从飞书 API 响应构建邮件对象"""
        sender_info = data.get("sender", {})
        
        return cls(
            mail_id=data.get("mail_id", ""),
            subject=data.get("subject", "(No subject)"),
            sender=sender_info.get("email", ""),
            to_recipients=[r.get("email", "") for r in data.get("to_recipients", [])],
            cc_recipients=[r.get("email", "") for r in data.get("cc_recipients", [])],
            body=data.get("body", ""),
            body_html=data.get("body_html", ""),
            receive_time=data.get("receive_time", ""),
            is_read=data.get("is_read", False),
            has_attachments=data.get("has_attachments", False),
            attachments=data.get("attachments", []),
            labels=data.get("labels", []),
            starred=data.get("is_starred", False),
        )
    
    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 飞书邮件客户端
# ============================================================

class FeishuMailClient:
    """
    飞书邮件 API 客户端
    
    使用方式:
    1. 设置 app_id 和 app_secret（环境变量或直接传入）
    2. 调用 ensure_token() 获取访问令牌
    3. 使用各方法操作邮件
    
    注意：飞书邮件 API 需要开通"邮件"权限
    """
    
    BASE_URL = "https://open.feishu.cn/open-apis"
    API_VERSION = "v1"
    
    ENDPOINTS = {
        "token": "/auth/v3/tenant_access_token/internal",
        "mailbox": "/mail/v1/mailbox",
        "mails": "/mail/v1/mails",
        "send_mail": "/mail/v1/send_mail",
        "attachment": "/mail/v1/attachments/{attachment_id}/download",
    }
    
    def __init__(
        self,
        app_id: Optional[str] = None,
        app_secret: Optional[str] = None,
        user_access_token: Optional[str] = None,
    ):
        self.app_id = app_id or os.getenv("FEISHU_APP_ID")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET")
        self.user_access_token = user_access_token
        
        self._tenant_access_token: Optional[str] = None
        self._token_expires_at: float = 0
    
    # ==================== 认证 ====================
    
    def ensure_token(self) -> str:
        """确保拥有有效的访问令牌"""
        if self.user_access_token:
            return self.user_access_token
        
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
            f"{self.BASE_URL}{self.ENDPOINTS['token']}",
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
        self._token_expires_at = time.time() + 7200
        
        return self._tenant_access_token
    
    # ==================== 工具方法 ====================
    
    def _request(
        self,
        method: str,
        url: str,
        payload: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> dict:
        """发送 API 请求"""
        token = self.ensure_token()
        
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
    
    # ==================== 邮箱操作 ====================
    
    def get_mailbox(self) -> Dict:
        """
        获取邮箱信息
        GET /mail/v1/mailbox
        """
        return self._request("GET", f"{self.BASE_URL}{self.ENDPOINTS['mailbox']}")
    
    def list_mails(
        self,
        mailbox_type: str = "inbox",
        page_size: int = 50,
        page_token: Optional[str] = None,
    ) -> Dict:
        """
        获取邮件列表
        GET /mail/v1/mails
        
        Args:
            mailbox_type: 邮箱类型 (inbox | sent | draft | starred)
            page_size: 每页数量
            page_token: 分页令牌
        """
        url = f"{self.BASE_URL}{self.ENDPOINTS['mails']}"
        params: Dict[str, Any] = {
            "page_size": page_size,
            "mailbox_type": mailbox_type,
        }
        if page_token:
            params["page_token"] = page_token
        
        return self._request("GET", url, params=params)
    
    def get_mail(self, mail_id: str) -> FeishuMail:
        """
        获取邮件详情
        GET /mail/v1/mails/{mail_id}
        """
        url = f"{self.BASE_URL}{self.ENDPOINTS['mails']}/{mail_id}"
        data = self._request("GET", url)
        return FeishuMail.from_feishu_response(data)
    
    def send_mail(
        self,
        to: List[str],
        subject: str,
        body: str,
        cc: Optional[List[str]] = None,
        sender_email: Optional[str] = None,
    ) -> FeishuMail:
        """
        发送邮件
        POST /mail/v1/send_mail
        
        Args:
            to: 收件人邮箱列表
            subject: 邮件主题
            body: 邮件正文（纯文本）
            cc: 抄送列表
            sender_email: 发件人邮箱（不填则使用默认）
        """
        url = f"{self.BASE_URL}{self.ENDPOINTS['send_mail']}"
        
        payload: Dict[str, Any] = {
            "to_emails": to,
            "subject": subject,
            "body": base64.b64encode(body.encode("utf-8")).decode("utf-8"),
            "is_important": False,
        }
        
        if cc:
            payload["cc_emails"] = cc
        
        if sender_email:
            payload["sender_email"] = sender_email
        
        data = self._request("POST", url, payload=payload)
        return FeishuMail.from_feishu_response(data)
    
    def search_mails(
        self,
        query: str,
        mailbox_type: str = "inbox",
        page_size: int = 50,
    ) -> List[FeishuMail]:
        """
        搜索邮件（按主题/发件人/正文）
        注意：需要搜索权限
        """
        # 先获取所有邮件再过滤（简化实现）
        all_mails = []
        page_token = None
        
        for _ in range(10):  # 最多10页
            result = self.list_mails(
                mailbox_type=mailbox_type,
                page_size=page_size,
                page_token=page_token,
            )
            
            items = result.get("mails", [])
            for item in items:
                mail = FeishuMail.from_feishu_response(item)
                q_lower = query.lower()
                if (q_lower in mail.subject.lower() or 
                    q_lower in mail.sender.lower() or
                    q_lower in mail.body.lower()):
                    all_mails.append(mail)
            
            page_token = result.get("page_token")
            if not page_token:
                break
        
        return all_mails


# ============================================================
# 异常类
# ============================================================

class FeishuAPIError(Exception):
    """飞书 API 错误"""
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def create_feishu_mail_client() -> FeishuMailClient:
    """创建飞书邮件客户端（从环境变量）"""
    return FeishuMailClient()
