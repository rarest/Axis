"""
Embedding Client - 文本向量化客户端

支持多种 Embedding 提供者：
- MiniMax Embedding API
- OpenAI text-embedding-3-small
- BGE (local, via Ollama)
- Mock (placeholder)

API 文档: https://platform.minimax.io/docs/api-reference/embedding
"""

import os
import json
import urllib.request
import urllib.error
from typing import List, Optional, Literal
from dataclasses import dataclass


# ============================================================
# 配置
# ============================================================

EmbeddingProvider = Literal["minimax", "openai", "local", "mock"]


@dataclass
class EmbeddingResult:
    """Embedding 结果"""
    embedding: List[float]
    model: str
    provider: str
    tokens_used: int = 0


# ============================================================
# Embedding 客户端基类
# ============================================================

class EmbeddingClient:
    """Embedding 客户端基类"""
    
    def __init__(self, model: str = "default"):
        self.model = model
    
    def embed(self, texts: List[str]) -> List[EmbeddingResult]:
        """
        将文本列表转为向量
        
        Args:
            texts: 文本列表（单条效率更高）
            
        Returns:
            List[EmbeddingResult]
        """
        raise NotImplementedError
    
    def embed_single(self, text: str) -> EmbeddingResult:
        """单条文本嵌入"""
        results = self.embed([text])
        return results[0]


class MiniMaxEmbeddingClient(EmbeddingClient):
    """
    MiniMax Embedding API 客户端
    
    API: https://api.minimax.io/v1/embeddings (OpenAI-compatible)
    模型: embo-01
    注意: 需要支持 embedding 的 API key（非纯文本模型的 key）
    """
    
    # 尝试多个可能的端点
    BASE_URLS = [
        "https://api.minimax.io/v1/embeddings",   # OpenAI-compatible
        "https://api.minimaxi.com/v1/embeddings",
    ]
    MODEL_NAME = "embo-01"
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "embo-01",
    ):
        super().__init__(model)
        self.api_key = api_key or os.getenv("MINIMAX_API_KEY")
        # 优先使用传入的 base_url，否则尝试 BASE_URLS
        self.base_url = base_url or os.getenv("MINIMAX_EMBEDDING_URL", "")
        self._available_url: Optional[str] = None
        
        if not self.api_key:
            raise ValueError("MINIMAX_API_KEY environment variable not set")
    
    def _find_available_url(self) -> Optional[str]:
        """找到可用的 API URL"""
        if self._available_url:
            return self._available_url
        
        if self.base_url:
            # 用户指定了 URL，直接测试
            try:
                test_payload = json.dumps({
                    "model": self.model,
                    "input": "test"
                }).encode("utf-8")
                req = urllib.request.Request(
                    self.base_url,
                    data=test_payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + self.api_key
                    },
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=10):
                    pass
                self._available_url = self.base_url
                return self.base_url
            except Exception:
                pass
        
        # 尝试多个端点
        for url in self.BASE_URLS:
            try:
                test_payload = json.dumps({
                    "model": self.model,
                    "input": "test"
                }).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=test_payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + self.api_key
                    },
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=10):
                    pass
                self._available_url = url
                return url
            except Exception:
                continue
        
        return None
    
    def embed(self, texts: List[str]) -> List[EmbeddingResult]:
        """调用 MiniMax Embedding API"""
        if not texts:
            return []
        
        url = self._find_available_url()
        if not url:
            raise EmbeddingError(
                "MiniMax embedding endpoint unavailable. "
                "Your API key may not support embeddings. "
                "Try setting OPENAI_API_KEY for OpenAI embeddings instead."
            )
        
        payload = {
            "model": self.model,
            "input": texts,
        }
        
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key
            },
            method="POST"
        )
        
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise EmbeddingError(
                "MiniMax API error: HTTP " + str(e.code) + ": " + error_body
            )
        
        # 解析响应（OpenAI-compatible 格式）
        data_block = result.get("data", [])
        if not data_block:
            raise EmbeddingError("Empty response from embedding API: " + str(result))
        
        embeddings = []
        
        for item in data_block:
            embedding = item.get("embedding", [])
            if not embedding:
                continue
            embeddings.append(EmbeddingResult(
                embedding=embedding,
                model=self.model,
                provider="minimax",
                tokens_used=result.get("usage", {}).get("total_tokens", 0)
            ))
        
        if not embeddings:
            raise EmbeddingError("No valid embeddings in response: " + str(result))
        
        return embeddings


class OpenAIEmbeddingClient(EmbeddingClient):
    """
    OpenAI Embedding API 客户端
    
    模型: text-embedding-3-small (1536维) 或 text-embedding-3-large (3072维)
    """
    
    BASE_URL = "https://api.openai.com/v1/embeddings"
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "text-embedding-3-small",
    ):
        super().__init__(model)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url or self.BASE_URL
        
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")
    
    def embed(self, texts: List[str]) -> List[EmbeddingResult]:
        """调用 OpenAI Embedding API"""
        if not texts:
            return []
        
        payload = {
            "model": self.model,
            "input": texts,
        }
        
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base_url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            },
            method="POST"
        )
        
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            raise EmbeddingError(f"OpenAI API error: HTTP {e.code}: {error_body}")
        
        data_block = result.get("data", [])
        embeddings = []
        
        for item in data_block:
            embedding = item.get("embedding", [])
            embeddings.append(EmbeddingResult(
                embedding=embedding,
                model=self.model,
                provider="openai",
                tokens_used=result.get("usage", {}).get("total_tokens", 0)
            ))
        
        return embeddings


class LocalEmbeddingClient(EmbeddingClient):
    """
    本地 Embedding 模型（通过 Ollama）
    
    支持 BGE, Nomic, 等模型
    """
    
    def __init__(
        self,
        model: str = "bge-m3:latest",
        base_url: str = "http://localhost:11434/api/embeddings",
    ):
        super().__init__(model)
        self.base_url = base_url
    
    def embed(self, texts: List[str]) -> List[EmbeddingResult]:
        """调用 Ollama Embedding API"""
        if not texts:
            return []
        
        embeddings = []
        
        for text in texts:
            payload = {
                "model": self.model,
                "prompt": text,
            }
            
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self.base_url,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    result = json.loads(response.read().decode("utf-8"))
                
                embedding = result.get("embedding", [])
                embeddings.append(EmbeddingResult(
                    embedding=embedding,
                    model=self.model,
                    provider="local",
                ))
            except urllib.error.HTTPError as e:
                raise EmbeddingError(f"Ollama API error: HTTP {e.code}")
            except Exception as e:
                raise EmbeddingError(f"Local embedding error: {e}")
        
        return embeddings


class MockEmbeddingClient(EmbeddingClient):
    """
    Mock Embedding 客户端 - 用于测试
    返回固定维度随机向量
    """
    
    DIMENSION = 128
    
    def __init__(self, dimension: int = 128):
        super().__init__("mock")
        self.dimension = dimension
    
    def embed(self, texts: List[str]) -> List[EmbeddingResult]:
        """生成假向量（基于文本哈希）"""
        import hashlib
        import random
        
        embeddings = []
        
        for text in texts:
            # 基于文本内容生成确定性随机向量
            hash_val = int(hashlib.md5(text.encode()).hexdigest()[:8], 16)
            random.seed(hash_val)
            embedding = [random.random() for _ in range(self.dimension)]
            
            embeddings.append(EmbeddingResult(
                embedding=embedding,
                model="mock",
                provider="mock",
            ))
        
        return embeddings


# ============================================================
# 工厂函数
# ============================================================

class EmbeddingError(Exception):
    """Embedding 错误"""
    pass


def create_embedding_client(
    provider: EmbeddingProvider = "minimax",
    model: Optional[str] = None,
) -> EmbeddingClient:
    """
    创建 Embedding 客户端
    
    Args:
        provider: 提供者 (minimax | openai | local | mock)
        model: 模型名称（可选）
    """
    if provider == "minimax":
        return MiniMaxEmbeddingClient(model=model or "embedding-01")
    elif provider == "openai":
        return OpenAIEmbeddingClient(model=model or "text-embedding-3-small")
    elif provider == "local":
        return LocalEmbeddingClient(model=model or "bge-m3:latest")
    elif provider == "mock":
        return MockEmbeddingClient()
    else:
        raise ValueError(f"Unknown provider: {provider}")


def auto_create_embedding_client() -> EmbeddingClient:
    """
    自动选择可用的 Embedding 客户端
    优先级: MiniMax > Ollama (本地) > OpenAI > Mock
    Ollama 优先于 OpenAI（免费、无额度限制）
    """
    # 优先 MiniMax（如果 key 支持 embedding）
    if os.getenv("MINIMAX_API_KEY"):
        try:
            client = MiniMaxEmbeddingClient()
            client.embed(["test"])
            return client
        except Exception as e:
            print(f"[Embedding] MiniMax failed: {e}")

    # 优先 Ollama 本地（免费、无额度限制）
    try:
        client = LocalEmbeddingClient()
        client.embed(["test"])
        print("[Embedding] Using Ollama (bge-m3)")
        return client
    except Exception as e:
        print(f"[Embedding] Ollama failed: {e}")

    # 其次 OpenAI
    if os.getenv("OPENAI_API_KEY"):
        try:
            return OpenAIEmbeddingClient()
        except Exception as e:
            print(f"[Embedding] OpenAI failed: {e}")

    # 最后用 Mock
    print("[Embedding] Using Mock fallback")
    return MockEmbeddingClient()
