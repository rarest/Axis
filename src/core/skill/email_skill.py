"""
Email Skill - 邮件技能

支持发送、读取、搜索邮件
Phase 1: 模拟实现（SMTP/IMAP 接口预留）
"""

import os
from typing import Optional
from datetime import datetime


class EmailSkill:
    """邮件技能"""
    
    name = "email"
    description = "发送、读取、搜索邮件"
    category = "communication"
    
    def __init__(self, provider: str = "mock"):
        self.provider = provider
        self.sent_emails = []  # Phase 1: 内存存储
        self.inbox = self._create_demo_inbox()
    
    def _create_demo_inbox(self) -> list:
        """创建演示收件箱"""
        return [
            {
                "id": "email_001",
                "from": "project-manager@company.com",
                "to": ["user@example.com"],
                "subject": "AI-OS 项目进度更新",
                "body": "团队，本周的 AI-OS 项目进展顺利。已完成核心架构设计。",
                "timestamp": "2026-03-25T10:30:00",
                "read": True,
                "labels": ["project", "important"]
            },
            {
                "id": "email_002",
                "from": "noreply@arxiv.org",
                "to": ["user@example.com"],
                "subject": "新论文通知: Attention Is All You Need",
                "body": "您关注的新论文已发布：关于 Transformer 架构的最新研究。",
                "timestamp": "2026-03-26T08:00:00",
                "read": False,
                "labels": ["research", "paper"]
            },
            {
                "id": "email_003",
                "from": "hr@company.com",
                "to": ["user@example.com"],
                "subject": "下周会议安排",
                "body": "请确认下周一上午10点的团队会议时间。",
                "timestamp": "2026-03-26T09:15:00",
                "read": False,
                "labels": ["meeting", "hr"]
            }
        ]
    
    def execute(self, params: dict) -> dict:
        """
        执行邮件操作
        
        Args:
            params: {
                "operation": str,       # send | read | list | search | mark_read
                "to": str/list,         # 收件人
                "subject": str,         # 主题
                "body": str,           # 正文
                "email_id": str,       # 邮件ID（用于 read/mark_read）
                "query": str,          # 搜索词
            }
        """
        operation = params.get("operation", "list")
        
        if operation == "send":
            return self._send_email(params)
        elif operation == "read":
            return self._read_email(params)
        elif operation == "list":
            return self._list_emails(params)
        elif operation == "search":
            return self._search_emails(params)
        elif operation == "mark_read":
            return self._mark_read(params)
        elif operation == "count_unread":
            return self._count_unread()
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}
    
    def _send_email(self, params: dict) -> dict:
        """发送邮件"""
        import uuid
        
        to = params.get("to", [])
        subject = params.get("subject", "")
        body = params.get("body", "")
        
        if isinstance(to, str):
            to = [to]
        
        if not subject or not body:
            return {"success": False, "error": "Subject and body are required"}
        
        email = {
            "id": f"sent_{uuid.uuid4().hex[:8]}",
            "from": "user@example.com",
            "to": to,
            "subject": subject,
            "body": body,
            "timestamp": datetime.now().isoformat(),
            "read": True,
            "labels": ["sent"]
        }
        
        self.sent_emails.append(email)
        
        return {
            "success": True,
            "email": email,
            "message": f"Email sent to {', '.join(to)}"
        }
    
    def _read_email(self, params: dict) -> dict:
        """读取邮件"""
        email_id = params.get("email_id")
        
        # 搜索所有邮件
        for email in self.inbox + self.sent_emails:
            if email["id"] == email_id:
                email["read"] = True
                return {
                    "success": True,
                    "email": email
                }
        
        return {
            "success": False,
            "error": f"Email '{email_id}' not found"
        }
    
    def _list_emails(self, params: dict) -> dict:
        """列出邮件"""
        label = params.get("label")
        unread_only = params.get("unread_only", False)
        folder = params.get("folder", "inbox")
        
        emails = self.inbox if folder == "inbox" else self.sent_emails
        
        if label:
            emails = [e for e in emails if label in e.get("labels", [])]
        
        if unread_only:
            emails = [e for e in emails if not e.get("read", False)]
        
        # 按时间倒序
        emails.sort(key=lambda e: e["timestamp"], reverse=True)
        
        return {
            "success": True,
            "emails": emails,
            "count": len(emails)
        }
    
    def _search_emails(self, params: dict) -> dict:
        """搜索邮件"""
        query = params.get("query", "").lower()
        
        results = []
        for email in self.inbox + self.sent_emails:
            if (query in email["subject"].lower() or 
                query in email["body"].lower() or
                query in email.get("from", "").lower()):
                results.append(email)
        
        results.sort(key=lambda e: e["timestamp"], reverse=True)
        
        return {
            "success": True,
            "emails": results,
            "count": len(results),
            "query": query
        }
    
    def _mark_read(self, params: dict) -> dict:
        """标记已读"""
        email_id = params.get("email_id")
        
        for email in self.inbox + self.sent_emails:
            if email["id"] == email_id:
                email["read"] = True
                return {
                    "success": True,
                    "message": f"Email '{email_id}' marked as read"
                }
        
        return {
            "success": False,
            "error": f"Email '{email_id}' not found"
        }
    
    def _count_unread(self) -> dict:
        """统计未读邮件"""
        unread = [e for e in self.inbox if not e.get("read", False)]
        
        return {
            "success": True,
            "unread_count": len(unread),
            "total_inbox": len(self.inbox)
        }
    
    def get_capabilities(self) -> list:
        return ["email", "mail", "send", "receive", "邮件", "发送"]
