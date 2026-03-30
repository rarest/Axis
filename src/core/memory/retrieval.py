"""
检索质量评估 + Reranking 模块

功能：
1. 检索质量评估指标（Hit@K, MRR, NDCG, Recall@K）
2. BGE-m3 Quasi-Cross-Encoder Reranking
3. Ollama Reranker 支持（如果模型可用）
4. ChromaDB HNSW 参数优化

运行: python -m core.memory.retrieval
"""

import sys
import math
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from dotenv import load_dotenv
load_dotenv(override=True)


# ============================================================
# 检索质量评估
# ============================================================

@dataclass
class RetrievalMetrics:
    """检索质量指标"""
    hit_at_k: Dict[int, float] = field(default_factory=dict)  # {1: 0.8, 3: 0.9, ...}
    mrr: float = 0.0
    ndcg_at_k: Dict[int, float] = field(default_factory=dict)
    recall_at_k: Dict[int, float] = field(default_factory=dict)

    def summary(self) -> str:
        parts = []
        for k in sorted(self.hit_at_k.keys()):
            parts.append(f"Hit@{k}={self.hit_at_k[k]:.3f}")
        parts.append(f"MRR={self.mrr:.3f}")
        for k in sorted(self.ndcg_at_k.keys()):
            parts.append(f"NDCG@{k}={self.ndcg_at_k[k]:.3f}")
        return " | ".join(parts)


def evaluate_retrieval(
    results: List[List[str]],      # 每条查询的 Top-K 结果 ID 列表
    ground_truth: List[List[str]],   # 每条查询的正确答案 ID 列表
    k_values: List[int] = None
) -> RetrievalMetrics:
    """
    评估检索质量

    Args:
        results: 每条查询的检索结果 ID 列表（按相关性降序）
        ground_truth: 每条查询的正确答案 ID 列表
        k_values: 评估的 K 值列表，默认 [1, 3, 5, 10]

    Returns:
        RetrievalMetrics，包含 Hit@K, MRR, NDCG@K, Recall@K
    """
    if k_values is None:
        k_values = [1, 3, 5, 10]

    n_queries = len(results)
    if n_queries == 0:
        return RetrievalMetrics()

    metrics = RetrievalMetrics()

    # 初始化
    for k in k_values:
        metrics.hit_at_k[k] = 0.0
        metrics.ndcg_at_k[k] = 0.0
        metrics.recall_at_k[k] = 0.0

    for query_results, correct_ids in zip(results, ground_truth):
        correct_set = set(correct_ids)
        if not correct_set:
            continue

        for k in k_values:
            top_k = query_results[:k]
            top_k_set = set(top_k)

            # Hit@K
            if top_k_set & correct_set:
                metrics.hit_at_k[k] += 1

            # Recall@K
            recalled = len(top_k_set & correct_set)
            metrics.recall_at_k[k] += recalled / len(correct_set)

            # MRR
            for rank, rid in enumerate(top_k, 1):
                if rid in correct_set:
                    metrics.mrr += 1.0 / rank
                    break

            # NDCG@K
            dcg = 0.0
            for rank, rid in enumerate(top_k, 1):
                rel = 1.0 if rid in correct_set else 0.0
                dcg += rel / math.log2(rank + 1)

            idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(correct_set), k) + 1))
            metrics.ndcg_at_k[k] += dcg / max(idcg, 0.001)

    # 平均
    for k in k_values:
        metrics.hit_at_k[k] /= n_queries
        metrics.ndcg_at_k[k] /= n_queries
        metrics.recall_at_k[k] /= n_queries
    metrics.mrr /= n_queries

    return metrics


# ============================================================
# Reranker 接口
# ============================================================

class BaseReranker:
    """Reranker 基类"""

    def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        重排文档

        Args:
            query: 查询文本
            documents: 文档列表，每个包含至少 'id' 和 'content' 字段
            top_k: 返回数量

        Returns:
            重排后的文档列表（按相关性降序），包含 'id', 'content', 'rerank_score'
        """
        raise NotImplementedError


class BGEM3QuasiReranker(BaseReranker):
    """
    BGE-m3 Quasi-Cross-Encoder Reranker

    原理：用 BGE-m3 分别编码 query 和 document，
    计算余弦相似度作为 relevance score。

    比真正的 Cross-Encoder（query+doc 拼接后一起编码）精度略低，
    但速度快，无需额外模型。

    适合场景：候选集 20-50 个文档的重排。
    """

    def __init__(
        self,
        embedding_client = None,
        model_name: str = "bge-m3:latest",
        ollama_url: str = "http://localhost:11434"
    ):
        self.model_name = model_name
        self.ollama_url = ollama_url

        if embedding_client is not None:
            self._client = embedding_client
        else:
            from integrations.embedding_client import create_embedding_client
            self._client = create_embedding_client("local", model=model_name)

    def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """使用 BGE-m3 相似度重排"""
        import requests

        if not documents:
            return []

        # 批量获取 document embeddings
        doc_texts = [doc.get("content", "") for doc in documents]
        doc_embeddings_results = self._client.embed(doc_texts)
        doc_embeddings = [r.embedding for r in doc_embeddings_results]

        # 获取 query embedding
        query_emb_result = self._client.embed_single(query)
        query_emb = query_emb_result.embedding

        # 计算余弦相似度
        scores = []
        for i, doc_emb in enumerate(doc_embeddings):
            score = self._cosine_sim(query_emb, doc_emb)
            doc = dict(documents[i])
            doc["rerank_score"] = score
            scores.append((score, doc))

        # 按分数降序
        scores.sort(key=lambda x: x[0], reverse=True)

        return [doc for _, doc in scores[:top_k]]

    def _cosine_sim(self, a: List[float], b: List[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)


class OllamaReranker(BaseReranker):
    """
    Ollama 原生 Reranker

    支持 Ollama 内置的 rerank 模型（如有）。
    目前 Ollama Library 中可用：
    - nomic-ai/nomic-reranker:latest
    - BAAI/bge-reranker:latest

    如果模型未安装，返回错误。
    """

    def __init__(
        self,
        model_name: str = "nomic-ai/nomic-reranker:latest",
        ollama_url: str = "http://localhost:11434"
    ):
        self.model_name = model_name
        self.ollama_url = ollama_url

        # 检查模型是否可用
        import requests
        try:
            r = requests.post(
                f"{ollama_url}/api/show",
                json={"name": model_name},
                timeout=5
            )
            self.available = r.ok
        except Exception:
            self.available = False

    def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """使用 Ollama rerank API"""
        import requests

        if not self.available:
            raise RuntimeError(
                f"Reranker model '{self.model_name}' not installed. "
                f"Install with: ollama pull {self.model_name}"
            )

        if not documents:
            return []

        doc_texts = [doc.get("content", "")[:512] for doc in documents]

        # Ollama rerank API
        resp = requests.post(
            f"{self.ollama_url}/api/rerank",
            json={
                "model": self.model_name,
                "query": query,
                "documents": doc_texts,
                "top_k": top_k,
            },
            timeout=60
        )

        if not resp.ok:
            raise RuntimeError(f"Rerank failed: {resp.text}")

        data = resp.json()
        results = data.get("results", [])

        reranked = []
        for item in results:
            idx = item.get("index", 0)
            score = item.get("relevance_score", 0.0)
            doc = dict(documents[idx])
            doc["rerank_score"] = score
            reranked.append(doc)

        return reranked


# ============================================================
# 自动选择 Reranker
# ============================================================

def create_reranker(
    strategy: str = "auto",
    embedding_client = None,
) -> BaseReranker:
    """
    创建 Reranker

    Args:
        strategy: "auto" | "bge-m3" | "ollama" | "none"
        embedding_client: 已有 embedding 客户端

    Returns:
        Reranker 实例
    """
    if strategy == "none":
        return None

    if strategy == "ollama":
        try:
            return OllamaReranker()
        except Exception as e:
            print(f"[Reranker] Ollama reranker not available: {e}")
            print("[Reranker] Falling back to BGE-m3 quasi-reranker")
            return BGEM3QuasiReranker(embedding_client=embedding_client)

    if strategy in ("auto", "bge-m3"):
        return BGEM3QuasiReranker(embedding_client=embedding_client)

    raise ValueError(f"Unknown reranker strategy: {strategy}")


# ============================================================
# ChromaDB HNSW 参数优化
# ============================================================

def get_chroma_hnsw_config(
    quality_priority: bool = True,
    speed_priority: bool = False,
) -> Dict[str, Any]:
    """
    获取 ChromaDB HNSW 参数配置

    Args:
        quality_priority: 质量优先（更大搜索范围）
        speed_priority: 速度优先（减少搜索范围）

    Returns:
        ChromaDB collection metadata dict
    """
    if quality_priority:
        return {
            "hnsw:space": "cosine",
            "hnsw:construction_ef": 200,  # 默认 100，提升到 200
            "hnsw:search_ef": 200,       # 查询时搜索范围
            "hnsw:M": 32,               # 连接数，默认 16
        }
    elif speed_priority:
        return {
            "hnsw:space": "cosine",
            "hnsw:construction_ef": 64,
            "hnsw:search_ef": 64,
            "hnsw:M": 8,
        }
    else:  # balanced
        return {
            "hnsw:space": "cosine",
            "hnsw:construction_ef": 100,
            "hnsw:search_ef": 100,
            "hnsw:M": 16,
        }


# ============================================================
# Demo
# ============================================================

def demo():
    """演示检索质量评估"""
    print("=" * 60)
    print("检索质量评估 Demo")
    print("=" * 60)

    # 模拟数据
    results = [
        ["doc_a", "doc_b", "doc_c", "doc_d"],
        ["doc_x", "doc_y", "doc_z"],
        ["doc_1", "doc_2", "doc_3", "doc_4", "doc_5"],
    ]

    ground_truth = [
        ["doc_b", "doc_c"],  # doc_b 第2，doc_c 第3
        ["doc_z"],            # doc_z 第1
        ["doc_1", "doc_3"],   # doc_1 第1，doc_3 第3
    ]

    metrics = evaluate_retrieval(results, ground_truth)

    print(f"\n评估结果 ({len(results)} 条查询):")
    print(f"  {metrics.summary()}")

    # 详细指标
    print(f"\n详细指标:")
    print(f"  Hit@1:  {metrics.hit_at_k[1]:.3f}  (查询1中只有1条正确在Top1)")
    print(f"  Hit@3:  {metrics.hit_at_k[3]:.3f}")
    print(f"  MRR:    {metrics.mrr:.3f}  (平均倒数排名)")
    print(f"  NDCG@5: {metrics.ndcg_at_k[5]:.3f}")
    print(f"  Recall@5: {metrics.recall_at_k[5]:.3f}")

    print("\n" + "=" * 60)
    print("BGE-m3 Quasi-Reranker Demo")
    print("=" * 60)

    reranker = BGEM3QuasiReranker()

    docs = [
        {"id": "d1", "content": "Python is a programming language great for AI and data science"},
        {"id": "d2", "content": "The weather today is sunny with clear skies"},
        {"id": "d3", "content": "Deep learning uses neural networks to learn representations"},
        {"id": "d4", "content": "Basketball is a popular sport played worldwide"},
        {"id": "d5", "content": "Machine learning is a subset of artificial intelligence"},
    ]

    query = "What is machine learning and deep learning?"
    reranked = reranker.rerank(query, docs, top_k=3)

    print(f"\nQuery: {query}")
    print(f"\nReranked results (top 3):")
    for i, doc in enumerate(reranked, 1):
        print(f"  {i}. [{doc['id']}] score={doc['rerank_score']:.4f}")
        print(f"      {doc['content'][:60]}...")

    print("\n" + "=" * 60)
    print("HNSW Config Examples")
    print("=" * 60)

    for mode in ["quality", "balanced", "speed"]:
        cfg = get_chroma_hnsw_config(
            quality_priority=(mode == "quality"),
            speed_priority=(mode == "speed"),
        )
        print(f"\n  {mode.capitalize()}:")
        for k, v in cfg.items():
            print(f"    {k}: {v}")


if __name__ == "__main__":
    demo()
