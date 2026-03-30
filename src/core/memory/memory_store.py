"""
Memory Store - 记忆系统

提供长期记忆的存取能力。
Phase 1 使用简单文件存储，后续迁移到 ChromaDB。
"""

import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, List


@dataclass
class MemoryEntry:
    """记忆条目"""
    id: str
    content: str
    category: str  # personal | project | knowledge | episodic
    tags: List[str]
    created_at: str
    updated_at: str
    metadata: dict
    
    def to_dict(self) -> dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: dict) -> "MemoryEntry":
        return cls(**data)


class MemoryStore:
    """
    记忆存储
    
    Phase 1: 使用本地 JSON 文件存储
    Phase 2: 迁移到 ChromaDB 向量数据库
    """
    
    def __init__(self, storage_path: str = "./data/memory"):
        self.storage_path = storage_path
        self._ensure_storage()
        
        # 缓存
        self._cache: dict[str, MemoryEntry] = {}
        self._load_cache()
    
    def _ensure_storage(self):
        """确保存储目录存在"""
        os.makedirs(self.storage_path, exist_ok=True)
    
    def _cache_path(self, category: str) -> str:
        return os.path.join(self.storage_path, f"{category}.json")
    
    def _load_cache(self):
        """加载所有类别的记忆到缓存"""
        for category in ["personal", "project", "knowledge", "episodic"]:
            path = self._cache_path(category)
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for entry_data in data:
                        entry = MemoryEntry.from_dict(entry_data)
                        self._cache[entry.id] = entry
    
    def _save_category(self, category: str):
        """保存某个类别的记忆到磁盘"""
        path = self._cache_path(category)
        entries = [e.to_dict() for e in self._cache.values() if e.category == category]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
    
    def add(self, content: str, category: str = "personal", 
            tags: Optional[List[str]] = None, 
            metadata: Optional[dict] = None) -> MemoryEntry:
        """
        添加记忆
        
        Args:
            content: 记忆内容
            category: 类别 (personal|project|knowledge|episodic)
            tags: 标签
            metadata: 元数据
            
        Returns:
            MemoryEntry: 创建的记忆条目
        """
        import uuid
        
        now = datetime.now().isoformat()
        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            content=content,
            category=category,
            tags=tags or [],
            created_at=now,
            updated_at=now,
            metadata=metadata or {}
        )
        
        self._cache[entry.id] = entry
        self._save_category(category)
        
        return entry
    
    def search(self, query: str, category: Optional[str] = None, 
               limit: int = 5) -> List[MemoryEntry]:
        """
        搜索记忆（Phase 1 使用简单关键词匹配）
        
        Args:
            query: 搜索词
            category: 限定类别
            limit: 返回数量
            
        Returns:
            List[MemoryEntry]: 匹配的记忆
        """
        results = []
        query_lower = query.lower()
        
        for entry in self._cache.values():
            if category and entry.category != category:
                continue
            
            # 简单匹配：查询词是否出现在内容或标签中
            if query_lower in entry.content.lower():
                results.append(entry)
            elif any(query_lower in tag.lower() for tag in entry.tags):
                results.append(entry)
        
        return results[:limit]
    
    def get(self, memory_id: str) -> Optional[MemoryEntry]:
        """根据 ID 获取记忆"""
        return self._cache.get(memory_id)
    
    def update(self, memory_id: str, content: str) -> Optional[MemoryEntry]:
        """更新记忆内容"""
        entry = self._cache.get(memory_id)
        if entry:
            entry.content = content
            entry.updated_at = datetime.now().isoformat()
            self._save_category(entry.category)
            return entry
        return None
    
    def delete(self, memory_id: str) -> bool:
        """删除记忆"""
        entry = self._cache.get(memory_id)
        if entry:
            category = entry.category
            del self._cache[memory_id]
            self._save_category(category)
            return True
        return False
    
    def get_recent(self, category: Optional[str] = None, limit: int = 10) -> List[MemoryEntry]:
        """获取最近的记忆"""
        entries = list(self._cache.values())
        if category:
            entries = [e for e in entries if e.category == category]
        
        # 按更新时间倒序
        entries.sort(key=lambda e: e.updated_at, reverse=True)
        return entries[:limit]
    
    def get_context(self, query: str, limit: int = 3) -> str:
        """
        获取与查询相关的记忆上下文
        用于注入到 LLM 的上下文中
        """
        results = self.search(query, limit=limit)
        if not results:
            return ""
        
        context_parts = ["相关记忆："]
        for i, entry in enumerate(results, 1):
            context_parts.append(f"{i}. [{entry.category}] {entry.content}")
        
        return "\n".join(context_parts)
