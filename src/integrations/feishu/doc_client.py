"""
Feishu Document Client - 飞书云文档 API 集成

支持：
- 读取云文档（Docs）元信息和内容
- 获取文档块结构
- 支持 docx 格式（新版文档）

花生API文档：
- 文档元信息: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/docx-v1/document/query
- 文档内容块: https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/docx-v1/document-block/list

使用方式:
    client = FeishuDocClient()
    doc = client.read_doc("BsxNbH3KhJeG9dl3VGdcOWnNhc")
    print(doc["text"])
"""

import os
import json
import urllib.request
import urllib.error
from dataclasses import dataclass
from typing import Optional, List, Dict, Any


# ============================================================
# 数据模型
# ============================================================

@dataclass
class FeishuBlock:
    """文档块"""
    block_id: str
    block_type: int
    content: str  # 提取的纯文本
    children: List[str] = None  # 子块 ID 列表

    def __post_init__(self):
        if self.children is None:
            self.children = []


@dataclass
class FeishuDoc:
    """飞书云文档"""
    document_id: str
    title: str
    text: str  # 纯文本内容
    blocks: List[FeishuBlock] = None
    word_count: int = 0
    raw_blocks: List[Dict] = None  # 原始块数据

    def __post_init__(self):
        if self.blocks is None:
            self.blocks = []
        if self.raw_blocks is None:
            self.raw_blocks = []


# ============================================================
# 客户端
# ============================================================

class FeishuDocClient:
    """
    飞书云文档 API 客户端

    使用同一个 AppID/Secret（与 CalendarClient 相同）
    """

    def __init__(
        self,
        app_id: str = None,
        app_secret: str = None,
        use_openclaw_config: bool = True
    ):
        """
        初始化飞书文档客户端

        Args:
            app_id: 飞书应用 AppID（默认从环境变量或 openclaw.json 读取）
            app_secret: 飞书应用 AppSecret
            use_openclaw_config: 是否从 openclaw.json 读取配置
        """
        self.base_url = "https://open.feishu.cn/open-apis"

        if use_openclaw_config:
            self._load_openclaw_config()
        else:
            self.app_id = app_id or os.getenv("FEISHU_APP_ID")
            self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET")

        self._token = None
        self._token_expires_at = 0.0

    def _load_openclaw_config(self):
        """从 openclaw.json 读取飞书配置"""
        import json as _json
        from pathlib import Path

        # 尝试多个路径
        possible_paths = [
            Path.home() / ".openclaw" / "openclaw.json",
            Path(os.getenv("APPDATA", "")) / "openclaw" / "openclaw.json",
        ]

        config = None
        for path in possible_paths:
            if path.exists():
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        raw = f.read()
                        # 尝试找到 feishu 配置
                        data = _json.loads(raw)
                        if "channels" in data:
                            config = data["channels"].get("feishu", {})
                        elif "feishu" in data:
                            config = data["feishu"]
                    break
                except Exception:
                    pass

        if config:
            self.app_id = config.get("appId") or os.getenv("FEISHU_APP_ID")
            self.app_secret = config.get("appSecret") or os.getenv("FEISHU_APP_SECRET")
        else:
            self.app_id = os.getenv("FEISHU_APP_ID")
            self.app_secret = os.getenv("FEISHU_APP_SECRET")

    def _get_token(self) -> str:
        """获取 tenant_access_token（带缓存）"""
        import time

        if self._token and time.time() < self._token_expires_at - 60:
            return self._token

        url = f"{self.base_url}/auth/v3/tenant_access_token/internal"

        payload = json.dumps({
            "app_id": self.app_id,
            "app_secret": self.app_secret
        }).encode("utf-8")

        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise ValueError(f"Token request failed ({e.code}): {error_body}")
        except Exception as e:
            raise ValueError(f"Token request failed: {e}")

        if result.get("code") != 0:
            raise ValueError(f"Token error: {result.get('msg', result)}")

        self._token = result["tenant_access_token"]
        # token 有效期 2 小时
        import time
        self._token_expires_at = time.time() + 7200

        return self._token

    def _request(
        self,
        method: str,
        path: str,
        params: Dict = None,
        data: Dict = None,
        offset: int = 0,
        page_size: int = 500
    ) -> Dict:
        """发送 API 请求"""
        import time

        url = f"{self.base_url}{path}"

        # 添加分页参数
        if offset or page_size:
            separator = "&" if "?" in path else "?"
            url = f"{url}{separator}page_size={page_size}"
            if offset:
                url = f"{url}&page_token={offset}"

        payload = json.dumps(data).encode("utf-8") if data else None

        headers = {
            "Authorization": f"Bearer {self._get_token()}",
            "Content-Type": "application/json",
        }

        req = urllib.request.Request(
            url, data=payload,
            headers=headers,
            method=method
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise ValueError(f"API request failed ({e.code}): {error_body}")
        except Exception as e:
            raise ValueError(f"API request failed: {e}")

        if result.get("code") != 0:
            raise ValueError(f"API error: {result.get('msg', result)}")

        return result.get("data", {})

    # ============================================================
    # 文档读取
    # ============================================================

    def get_document_info(self, document_id: str) -> Dict:
        """
        获取文档元信息

        Args:
            document_id: 文档 ID（从 URL 中提取）

        Returns:
            {"title": "...", "revision_id": "...", ...}
        """
        return self._request(
            "GET",
            f"/docx/v1/documents/{document_id}"
        )

    def get_document_blocks(
        self,
        document_id: str,
        page_size: int = 500
    ) -> List[Dict]:
        """
        获取文档所有块

        Args:
            document_id: 文档 ID
            page_size: 每页大小（最大 500）

        Returns:
            块列表
        """
        all_blocks = []
        page_token = None

        while True:
            params = {"page_size": min(page_size, 500)}
            if page_token:
                params["page_token"] = page_token

            data = self._request(
                "GET",
                f"/docx/v1/documents/{document_id}/blocks",
                params=params
            )

            items = data.get("items", [])
            all_blocks.extend(items)

            # 检查是否还有下一页
            if data.get("has_more", False):
                page_token = data.get("page_token")
            else:
                break

        return all_blocks

    def read_doc(self, document_id: str) -> FeishuDoc:
        """
        读取飞书云文档（完整流程）

        Args:
            document_id: 文档 ID（从 URL 中提取，格式如 BsxNbH3KhJeG9dl3VGdcOWnNhc）

        Returns:
            FeishuDoc 对象

        Raises:
            ValueError: API 调用失败时

        Example:
            client = FeishuDocClient()
            doc = client.read_doc("BsxNbH3KhJeG9dl3VGdcOWnNhc")
            print(f"Title: {doc.title}")
            print(f"Content: {doc.text}")
        """
        # 获取元信息
        info_data = self.get_document_info(document_id)
        title = info_data.get("document", {}).get("title", "")

        # 获取所有块
        blocks = self.get_document_blocks(document_id)

        # 解析块内容
        feishu_blocks = []
        text_parts = []

        BLOCK_TYPE_MAP = {
            2: "text",
            3: "heading1",
            4: "heading2",
            5: "heading3",
            6: "code",
            7: "ordered_list",
            8: "bullet",
            9: "quote",
            10: "todo",
            11: "divider",
            12: "image",
            13: "table",
            14: "table_row",
            15: "callout",
            16: "chat_card",
            17: "file",
            18: "doc_link",
            19: "td_doc",
            20: "unsupported",
        }

        def extract_text_from_elements(elements: List[Dict]) -> str:
            """从元素列表提取文本"""
            parts = []
            for elem in elements:
                if "text_run" in elem:
                    text = elem["text_run"].get("content", "")
                    if text:
                        parts.append(text)
                elif "mention_user" in elem:
                    parts.append(f"@{elem['mention_user'].get('name', 'user')}")
                elif "mention_doc" in elem:
                    parts.append(f"[[{elem['mention_doc'].get('title', 'doc')}]]")
            return "".join(parts)

        for block in blocks:
            block_id = block.get("block_id", "")
            block_type = block.get("block_type", 0)
            block_type_name = BLOCK_TYPE_MAP.get(block_type, "unknown")

            # 提取文本内容
            content = ""
            if block_type == 2:  # text
                content = extract_text_from_elements(
                    block.get("text", {}).get("elements", [])
                )
            elif block_type in (3, 4, 5):  # heading
                content = extract_text_from_elements(
                    block.get("heading1", {}).get("elements", []) or
                    block.get("heading2", {}).get("elements", []) or
                    block.get("heading3", {}).get("elements", [])
                )
            elif block_type == 6:  # code
                content = block.get("code", {}).get("content", "")
            elif block_type == 7:  # ordered_list
                content = extract_text_from_elements(
                    block.get("ordered_list", {}).get("elements", [])
                )
            elif block_type == 8:  # bullet
                content = extract_text_from_elements(
                    block.get("bullet", {}).get("elements", [])
                )
            elif block_type == 9:  # quote
                content = extract_text_from_elements(
                    block.get("quote", {}).get("elements", [])
                )
            elif block_type == 10:  # todo
                done = block.get("todo", {}).get("done", False)
                content = extract_text_from_elements(
                    block.get("todo", {}).get("elements", [])
                )
                content = f"[{'x' if done else ' '}] {content}"
            elif block_type == 11:  # divider
                content = "---"
            elif block_type == 12:  # image
                content = "[图片]"
            elif block_type == 13:  # table
                content = "[表格]"
            elif block_type == 14:  # table_row
                # 表格行在 table 内处理，这里跳过
                content = ""
            elif block_type == 15:  # callout
                emoji_id = block.get("callout", {}).get("emoji_id", "")
                content = extract_text_from_elements(
                    block.get("callout", {}).get("elements", [])
                )
                content = f"[{emoji_id}] {content}"

            feishu_blocks.append(FeishuBlock(
                block_id=block_id,
                block_type=block_type,
                content=content,
                children=block.get("children", []),
            ))

            if content:
                text_parts.append(content)

        full_text = "\n".join(text_parts)

        return FeishuDoc(
            document_id=document_id,
            title=title,
            text=full_text,
            blocks=feishu_blocks,
            word_count=len(full_text),
            raw_blocks=blocks,
        )

    def search_docs(
        self,
        query: str,
        count: int = 10
    ) -> List[Dict]:
        """
        搜索云文档

        Args:
            query: 搜索关键词
            count: 返回数量

        Returns:
            文档列表 [{"document_id": "...", "title": "..."}]
        """
        data = self._request(
            "POST",
            "/search/v1/documents",
            data={
                "search_key": query,
                "count": count,
                "docs_search_type": 1,
            }
        )
        return data.get("documents", [])


# ============================================================
# Skill 封装
# ============================================================

def create_feishu_doc_skill():
    """创建飞书文档 Skill（供 SkillRegistry 使用）"""
    from core.skill.skill_registry import Skill, SkillResult

    client = FeishuDocClient()

    def handler(params: dict) -> SkillResult:
        """
        读取飞书云文档

        Params:
            document_id: 文档 ID（从 URL 中提取）
            operation: "read" | "info" | "search"
            query: 搜索关键词（search 时使用）
        """
        operation = params.get("operation", "read")
        document_id = params.get("document_id")

        try:
            if operation == "read":
                if not document_id:
                    return SkillResult(success=False, error="document_id is required for read operation")
                doc = client.read_doc(document_id)
                return SkillResult(
                    success=True,
                    data={
                        "document_id": doc.document_id,
                        "title": doc.title,
                        "word_count": doc.word_count,
                        "text": doc.text[:3000],  # 限制长度
                        "preview": doc.text[:500],
                    }
                )
            elif operation == "info":
                if not document_id:
                    return SkillResult(success=False, error="document_id is required")
                info = client.get_document_info(document_id)
                return SkillResult(success=True, data=info)
            elif operation == "search":
                query = params.get("query", "")
                results = client.search_docs(query)
                return SkillResult(
                    success=True,
                    data={"results": results, "count": len(results)}
                )
            else:
                return SkillResult(success=False, error=f"Unknown operation: {operation}")
        except Exception as e:
            return SkillResult(success=False, error=str(e))

    return Skill(
        name="feishu_doc",
        description="读取飞书云文档内容、获取文档信息、搜索云文档",
        category="knowledge",
        handler=handler,
        capabilities=["read_doc", "get_info", "search_docs", "docx"],
    )


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("FeishuDocClient loaded. Testing requires a real document_id.")
    client = FeishuDocClient()
    print(f"App ID configured: {bool(client.app_id)}")
    print(f"Base URL: {client.base_url}")
