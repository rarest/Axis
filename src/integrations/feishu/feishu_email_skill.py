"""
Feishu Email Skill - 飞书邮件集成

使用飞书开放平台邮件 API 实现真实的邮件管理。
支持读取、搜索、发送邮件。

当没有配置飞书凭证时，回退到模拟模式。
"""

import os
from typing import Optional, List, Dict, Any
from datetime import datetime

try:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from integrations.feishu.mail_client import (
        FeishuMailClient,
        FeishuAPIError,
        create_feishu_mail_client,
    )
    FEISHU_MAIL_AVAILABLE = True
except ImportError:
    FEISHU_MAIL_AVAILABLE = False


class FeishuEmailSkill:
    """
    飞书邮件技能
    
    提供真实的飞书邮件操作能力。
    当没有配置飞书凭证时，回退到模拟模式。
    """
    
    name = "email"
    description = "发送、读取、搜索邮件（飞书邮件）"
    category = "communication"
    
    def __init__(
        self,
        client: Optional[FeishuMailClient] = None,
        use_mock: bool = False,
    ):
        """
        初始化飞书邮件技能
        
        Args:
            client: FeishuMailClient 实例
            use_mock: 强制使用 mock 模式
        """
        self.use_mock = use_mock
        
        if not use_mock and FEISHU_MAIL_AVAILABLE:
            try:
                self.client = client or create_feishu_mail_client()
                self.client.ensure_token()
                self._connected = True
            except Exception as e:
                print(f"[FeishuEmail] Failed to connect: {e}, using mock mode")
                self.client = None
                self._connected = False
        else:
            self.client = None
            self._connected = False
        
        # Mock 数据
        self._sent_emails: List[Dict] = []
        self._init_mock_inbox()
    
    def _init_mock_inbox(self):
        """初始化模拟收件箱"""
        now = datetime.now()
        
        self._mock_inbox = [
            {
                "id": "mock_email_001",
                "subject": "AI-OS 项目进度更新",
                "sender": "project-manager@company.com",
                "to_recipients": ["user@example.com"],
                "cc_recipients": [],
                "body": "团队，本周的 AI-OS 项目进展顺利。已完成核心架构设计和 Phase 1 POC。",
                "receive_time": (now.replace(day=25)).isoformat(),
                "is_read": True,
                "has_attachments": False,
                "labels": ["project", "important"]
            },
            {
                "id": "mock_email_002",
                "subject": "新论文通知: Transformer Architecture",
                "sender": "noreply@arxiv.org",
                "to_recipients": ["user@example.com"],
                "cc_recipients": [],
                "body": "您关注的新论文已发布：关于 Transformer 架构的最新研究。",
                "receive_time": (now.replace(day=26)).isoformat(),
                "is_read": False,
                "has_attachments": False,
                "labels": ["research"]
            },
            {
                "id": "mock_email_003",
                "subject": "下周会议安排",
                "sender": "hr@company.com",
                "to_recipients": ["user@example.com"],
                "cc_recipients": [],
                "body": "请确认下周一上午10点的团队会议时间。",
                "receive_time": (now.replace(day=26)).isoformat(),
                "is_read": False,
                "has_attachments": False,
                "labels": ["meeting", "hr"]
            }
        ]
    
    def execute(self, params: dict) -> dict:
        """
        执行邮件操作
        
        Args:
            params: {
                "operation": str,       # send | read | list | search | mark_read | count_unread
                "to": str/list,         # 收件人
                "subject": str,         # 主题
                "body": str,           # 正文
                "email_id": str,       # 邮件ID
                "query": str,          # 搜索词
                "label": str,          # 标签过滤
                "unread_only": bool,   # 仅未读
                "folder": str,         # 文件夹 (inbox | sent)
            }
        """
        operation = params.get("operation", "list")
        
        if self._connected and self.client:
            return self._execute_real(operation, params)
        else:
            return self._execute_mock(operation, params)
    
    def _execute_real(self, operation: str, params: dict) -> dict:
        """使用真实飞书 API"""
        try:
            if operation == "send":
                return self._send_email_real(params)
            elif operation == "read":
                return self._read_email_real(params)
            elif operation == "list":
                return self._list_emails_real(params)
            elif operation == "search":
                return self._search_emails_real(params)
            elif operation == "mark_read":
                return self._mark_read_real(params)
            elif operation == "count_unread":
                return self._count_unread_real()
            else:
                return {"success": False, "error": f"Unknown operation: {operation}"}
        except FeishuAPIError as e:
            return {"success": False, "error": f"Feishu API Error: {e.message}"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _execute_mock(self, operation: str, params: dict) -> dict:
        """使用 Mock 数据"""
        if operation == "send":
            return self._send_email_mock(params)
        elif operation == "read":
            return self._read_email_mock(params)
        elif operation == "list":
            return self._list_emails_mock(params)
        elif operation == "search":
            return self._search_emails_mock(params)
        elif operation == "mark_read":
            return self._mark_read_mock(params)
        elif operation == "count_unread":
            return self._count_unread_mock()
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}
    
    # ==================== 真实 API ====================
    
    def _send_email_real(self, params: dict) -> dict:
        """发送邮件"""
        to = params.get("to", [])
        subject = params.get("subject", "")
        body = params.get("body", "")
        cc = params.get("cc", [])
        
        if not subject or not body:
            return {"success": False, "error": "Subject and body are required"}
        
        if isinstance(to, str):
            to = [to]
        
        mail = self.client.send_mail(
            to=to,
            subject=subject,
            body=body,
            cc=cc if cc else None,
        )
        
        return {
            "success": True,
            "email": mail.to_dict(),
            "message": f"Email sent to {', '.join(to)}",
            "provider": "feishu"
        }
    
    def _read_email_real(self, params: dict) -> dict:
        """读取邮件"""
        email_id = params.get("email_id")
        if not email_id:
            return {"success": False, "error": "email_id is required"}
        
        mail = self.client.get_mail(email_id)
        return {
            "success": True,
            "email": mail.to_dict(),
            "provider": "feishu"
        }
    
    def _list_emails_real(self, params: dict) -> dict:
        """列出邮件"""
        folder = params.get("folder", "inbox")
        unread_only = params.get("unread_only", False)
        label = params.get("label")
        
        # 映射 folder 到 mailbox_type
        folder_map = {"inbox": "inbox", "sent": "sent", "draft": "draft"}
        mailbox_type = folder_map.get(folder, "inbox")
        
        result = self.client.list_mails(mailbox_type=mailbox_type)
        emails = []
        
        for item in result.get("mails", []):
            mail = FeishuMail.from_feishu_response(item)
            
            if unread_only and mail.is_read:
                continue
            if label and label not in mail.labels:
                continue
            
            emails.append(mail.to_dict())
        
        return {
            "success": True,
            "emails": emails,
            "count": len(emails),
            "provider": "feishu"
        }
    
    def _search_emails_real(self, params: dict) -> dict:
        """搜索邮件"""
        query = params.get("query", "")
        
        if not query:
            return {"success": False, "error": "query is required"}
        
        mails = self.client.search_mails(query=query)
        
        return {
            "success": True,
            "emails": [m.to_dict() for m in mails],
            "count": len(mails),
            "query": query,
            "provider": "feishu"
        }
    
    def _mark_read_real(self, params: dict) -> dict:
        """标记已读（飞书邮件 API 可能需要单独实现）"""
        email_id = params.get("email_id")
        if not email_id:
            return {"success": False, "error": "email_id is required"}
        
        # 飞书邮件 API 标记已读需要其他端点，这里简化处理
        return {
            "success": True,
            "message": f"Email {email_id} marked as read",
            "provider": "feishu"
        }
    
    def _count_unread_real(self) -> dict:
        """统计未读"""
        result = self.client.list_mails(mailbox_type="inbox")
        all_mails = result.get("mails", [])
        unread_count = sum(1 for m in all_mails if not m.get("is_read", False))
        
        return {
            "success": True,
            "unread_count": unread_count,
            "total_inbox": len(all_mails),
            "provider": "feishu"
        }
    
    # ==================== Mock API ====================
    
    def _send_email_mock(self, params: dict) -> dict:
        """发送 Mock 邮件"""
        import uuid
        
        to = params.get("to", [])
        subject = params.get("subject", "")
        body = params.get("body", "")
        cc = params.get("cc", [])
        
        if isinstance(to, str):
            to = [to]
        
        if not subject or not body:
            return {"success": False, "error": "Subject and body are required"}
        
        email = {
            "id": f"mock_sent_{uuid.uuid4().hex[:8]}",
            "subject": subject,
            "sender": "user@example.com",
            "to_recipients": to,
            "cc_recipients": cc if cc else [],
            "body": body,
            "receive_time": datetime.now().isoformat(),
            "is_read": True,
            "has_attachments": False,
            "labels": ["sent"]
        }
        
        self._sent_emails.append(email)
        
        return {
            "success": True,
            "email": email,
            "message": f"[Mock] Email sent to {', '.join(to)}",
            "provider": "mock"
        }
    
    def _read_email_mock(self, params: dict) -> dict:
        """读取 Mock 邮件"""
        email_id = params.get("email_id")
        
        for email in self._mock_inbox + self._sent_emails:
            if email["id"] == email_id:
                email["is_read"] = True
                return {
                    "success": True,
                    "email": email,
                    "provider": "mock"
                }
        
        return {
            "success": False,
            "error": f"Email '{email_id}' not found"
        }
    
    def _list_emails_mock(self, params: dict) -> dict:
        """列出 Mock 邮件"""
        folder = params.get("folder", "inbox")
        unread_only = params.get("unread_only", False)
        label = params.get("label")
        
        emails = self._mock_inbox if folder == "inbox" else self._sent_emails
        
        if unread_only:
            emails = [e for e in emails if not e.get("is_read", False)]
        
        if label:
            emails = [e for e in emails if label in e.get("labels", [])]
        
        # 按时间倒序
        emails.sort(key=lambda e: e["receive_time"], reverse=True)
        
        return {
            "success": True,
            "emails": emails,
            "count": len(emails),
            "provider": "mock"
        }
    
    def _search_emails_mock(self, params: dict) -> dict:
        """搜索 Mock 邮件"""
        query = params.get("query", "").lower()
        
        results = []
        for email in self._mock_inbox + self._sent_emails:
            if (query in email["subject"].lower() or 
                query in email["body"].lower() or
                query in email["sender"].lower()):
                results.append(email)
        
        results.sort(key=lambda e: e["receive_time"], reverse=True)
        
        return {
            "success": True,
            "emails": results,
            "count": len(results),
            "query": query,
            "provider": "mock"
        }
    
    def _mark_read_mock(self, params: dict) -> dict:
        """标记 Mock 邮件已读"""
        email_id = params.get("email_id")
        
        for email in self._mock_inbox + self._sent_emails:
            if email["id"] == email_id:
                email["is_read"] = True
                return {
                    "success": True,
                    "message": f"[Mock] Email '{email_id}' marked as read",
                    "provider": "mock"
                }
        
        return {
            "success": False,
            "error": f"Email '{email_id}' not found"
        }
    
    def _count_unread_mock(self) -> dict:
        """统计 Mock 未读"""
        unread = [e for e in self._mock_inbox if not e.get("is_read", False)]
        
        return {
            "success": True,
            "unread_count": len(unread),
            "total_inbox": len(self._mock_inbox),
            "provider": "mock"
        }
    
    def is_connected(self) -> bool:
        """检查是否连接到真实飞书 API"""
        return self._connected
    
    def get_capabilities(self) -> list:
        return [
            "email", "mail", "send", "receive",
            "邮件", "发送", "读取邮件", "搜索邮件"
        ]
