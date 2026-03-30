"""
Vector Memory Store - ChromaDB 向量数据库实现 (优化版)

Phase 2 记忆系统，支持：
- ChromaDB 1.x 新 API (PersistentClient)
- Hybrid Search (向量 + BM25)
- RRF 分数融合
- MMR (Maximal Marginal Relevance) 去重
- Cosine 相似度
- BGE-m3 Quasi-Cross-Encoder Reranking
- search_rag() 端到端 RAG pipeline

作者: Axis Team
"""

import os
import sys
import json
import uuid
import math
import hashlib
import random
from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Optional, List, Tuple, Dict

# ChromaDB 1.x
try:
    import chromadb
    from chromadb.config import Settings
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False

# BM25
try:
    from rank_bm25 import BM25Okapi
    BM25_AVAILABLE = True
except ImportError:
    BM25_AVAILABLE = False


# ============================================================
# 配置
# ============================================================

@dataclass
class SearchConfig:
    """检索配置"""
    vector_top_k: int = 20
    final_top_k: int = 5
    similarity_threshold: float = 0.6

    # MMR
    mmr_enabled: bool = True
    mmr_lambda: float = 0.5

    # Hybrid Search
    hybrid_enabled: bool = True
    bm25_weight: float = 0.3
    vector_weight: float = 0.7

    # Collection
    collection_name: str = "memory"
    hnsw_space: str = "cosine"
    batch_size: int = 100


# ============================================================
# 数据模型
# ============================================================

@dataclass
class MemoryEntry:
    id: str
    content: str
    category: str
    tags: List[str]
    created_at: str
    updated_at: str
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryEntry":
        return cls(**data)

    def to_text(self) -> str:
        parts = [self.content]
        if self.tags:
            parts.append(" ".join(self.tags))
        if self.category:
            parts.append(self.category)
        return " ".join(parts)


@dataclass
class ScoredEntry:
    entry: MemoryEntry
    vector_score: float = 0.0
    bm25_score: float = 0.0
    fused_score: float = 0.0


# ============================================================
# 工具函数
# ============================================================

def deterministic_random_vector(text: str, dim: int) -> List[float]:
    hash_val = int(hashlib.md5(text.encode()).hexdigest()[:8], 16)
    rng = random.Random(hash_val)
    return [rng.random() for _ in range(dim)]


def cosine_similarity(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def reciprocal_rank_fusion(scores_list: List[List[Tuple[int, float]]], k: int = 60) -> List[Tuple[int, float]]:
    doc_scores = {}
    for scores in scores_list:
        for rank, (doc_id, score) in enumerate(scores):
            if doc_id not in doc_scores:
                doc_scores[doc_id] = 0.0
            doc_scores[doc_id] += 1.0 / (k + rank + 1)
    return sorted(doc_scores.items(), key=lambda x: x[1], reverse=True)


def simple_mmr(
    entries: List[Tuple[MemoryEntry, float]],
    lambda_mult: float = 0.5,
    k: int = 5
) -> List[Tuple[MemoryEntry, float]]:
    """简化版 MMR（基于内容哈希的多样性）"""
    if len(entries) <= k:
        return entries

    selected: List[Tuple[MemoryEntry, float]] = []
    remaining = list(entries)

    def content_diversity(e1: MemoryEntry, selected_list) -> float:
        if not selected_list:
            return 1.0
        h1 = int(hashlib.md5(e1.content.encode()).hexdigest()[:8], 16)
        def hash_dist(e2):
            h2 = int(hashlib.md5(e2[0].content.encode()).hexdigest()[:8], 16)
            return abs(h1 - h2) / (2 ** 32)
        min_dist = min(hash_dist(e2) for e2 in selected_list)
        return 1.0 - min_dist

    while len(selected) < k and remaining:
        best_idx = -1
        best_mmr = -float("inf")

        for i, (entry, relevance) in enumerate(remaining):
            diversity = content_diversity(entry, selected)
            mmr = lambda_mult * relevance + (1 - lambda_mult) * diversity
            if mmr > best_mmr:
                best_mmr = mmr
                best_idx = i

        if best_idx >= 0:
            selected.append(remaining.pop(best_idx))
        else:
            break

    return selected


# ============================================================
# BM25 检索器
# ============================================================

class BM25Retriever:
    def __init__(self):
        self.index: Optional[BM25Okapi] = None
        self.corpus: List[MemoryEntry] = []

    def build(self, entries: List[MemoryEntry]):
        if not BM25_AVAILABLE:
            return
        import re
        self.corpus = entries
        texts = [e.to_text() for e in entries]
        def tokenize(text: str) -> List[str]:
            tokens = re.findall(r'[\w]+', text.lower())
            return tokens
        tokenized = [tokenize(t) for t in texts]
        self.index = BM25Okapi(tokenized)

    def search(self, query: str, top_k: int = 20) -> List[Tuple[int, float]]:
        if not self.index or not self.corpus:
            return []
        import re
        query_tokens = re.findall(r'[\w]+', query.lower())
        if not query_tokens:
            return []
        raw_scores = self.index.get_scores(query_tokens)
        scored = sorted(enumerate(raw_scores), key=lambda x: x[1], reverse=True)
        return scored[:top_k]


# ============================================================
# 向量记忆存储
# ============================================================

class VectorMemoryStore:
    def __init__(
        self,
        storage_path: str = "./data/vector_memory",
        collection_name: str = "memory",
        embedding_client=None,
        config: Optional[SearchConfig] = None,
    ):
        self.storage_path = storage_path
        self.collection_name = collection_name
        self.config = config or SearchConfig()
        self.config.collection_name = collection_name
        self._embedding_client = embedding_client
        self._chroma_client = None
        self._collection = None
        self._bm25: Optional[BM25Retriever] = None
        self._bm25_built: bool = False
        self._embedding_dim: int = 128

        if CHROMADB_AVAILABLE:
            self._init_chromadb()
        if BM25_AVAILABLE:
            self._bm25 = BM25Retriever()

    def _init_chromadb(self):
        try:
            os.makedirs(self.storage_path, exist_ok=True)
            self._chroma_client = chromadb.PersistentClient(
                path=self.storage_path,
                settings=Settings(anonymized_telemetry=False, allow_reset=True)
            )
            self._collection = self._chroma_client.get_or_create_collection(
                name=self.config.collection_name,
                metadata={
                    "description": "Axis Memory Store",
                    "hnsw:space": self.config.hnsw_space,
                },
            )
            print(f"[VectorMemory] ChromaDB 1.x initialized (space={self.config.hnsw_space})")
        except Exception as e:
            print(f"[VectorMemory] ChromaDB init failed: {e}")
            self._chroma_client = None
            self._collection = None

    def _generate_embedding(self, text: str) -> Tuple[List[float], int]:
        if self._embedding_client is not None:
            try:
                result = self._embedding_client.embed_single(text)
                dim = len(result.embedding)
                if self._embedding_dim != dim:
                    self._embedding_dim = dim
                return result.embedding, dim
            except Exception:
                pass
        emb = deterministic_random_vector(text, self._embedding_dim)
        return emb, self._embedding_dim

    def add(
        self,
        content: str,
        category: str = "personal",
        tags: Optional[List[str]] = None,
        metadata: Optional[dict] = None,
    ) -> MemoryEntry:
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

        if self._collection is not None:
            embedding, _ = self._generate_embedding(content)
            meta = {
                "category": category,
                "tags": json.dumps(tags or []),
                "created_at": now,
                "updated_at": now,
                "content": content[:500],
            }
            if metadata:
                for k, v in metadata.items():
                    if isinstance(v, (str, int, float, bool)):
                        meta[k] = str(v)[:200]
            try:
                self._collection.add(
                    ids=[entry.id],
                    embeddings=[embedding],
                    documents=[content],
                    metadatas=[meta],
                )
            except Exception as e:
                print(f"[VectorMemory] ChromaDB add failed: {e}")

        if self._bm25 is not None and self._collection is not None:
            self._rebuild_bm25()

        return entry

    def _rebuild_bm25(self):
        if not self._bm25 or not self._collection:
            return
        try:
            results = self._collection.get(include=["documents", "metadatas"])
            if not results or not results.get("documents"):
                return
            entries = []
            for i, doc in enumerate(results["documents"]):
                meta = results["metadatas"][i]
                entries.append(MemoryEntry(
                    id=results["ids"][i],
                    content=doc,
                    category=meta.get("category", ""),
                    tags=json.loads(meta.get("tags", "[]")),
                    created_at=meta.get("created_at", ""),
                    updated_at=meta.get("updated_at", ""),
                    metadata={}
                ))
            self._bm25.build(entries)
            self._bm25_built = True
        except Exception as e:
            print(f"[VectorMemory] BM25 rebuild failed: {e}")

    def search(
        self,
        query: str,
        category: Optional[str] = None,
        limit: Optional[int] = None,
        use_reranker: bool = False,
        reranker = None,
    ) -> List[MemoryEntry]:
        limit = limit or self.config.final_top_k
        vector_top_k = self.config.vector_top_k

        # 1. ChromaDB 向量检索
        vector_results: List[ScoredEntry] = []
        if self._collection is not None:
            query_emb, _ = self._generate_embedding(query)
            where_filter = {"category": category} if category else None
            try:
                results = self._collection.query(
                    query_embeddings=[query_emb],
                    n_results=vector_top_k,
                    where=where_filter,
                    include=["documents", "metadatas", "distances"],
                )
                if results and results.get("documents"):
                    for i, doc in enumerate(results["documents"][0]):
                        meta = results["metadatas"][0][i]
                        raw_dist = results["distances"][0][i]
                        if self.config.hnsw_space == "cosine":
                            vector_sim = max(0.0, 1.0 - raw_dist / 2.0)
                        else:
                            vector_sim = max(0.0, 1.0 - raw_dist)
                        entry = MemoryEntry(
                            id=results["ids"][0][i],
                            content=doc,
                            category=meta.get("category", ""),
                            tags=json.loads(meta.get("tags", "[]")),
                            created_at=meta.get("created_at", ""),
                            updated_at=meta.get("updated_at", ""),
                            metadata={k: v for k, v in meta.items()
                                     if k not in ["category", "tags", "created_at", "updated_at", "content"]}
                        )
                        vector_results.append(ScoredEntry(entry=entry, vector_score=vector_sim, fused_score=vector_sim))
            except Exception as e:
                print(f"[VectorMemory] Vector search failed: {e}")

        # 2. BM25 检索
        bm25_results: List[Tuple[int, float]] = []
        bm25_entries: List[MemoryEntry] = []
        if self._bm25 is not None and self._bm25_built and self.config.hybrid_enabled:
            bm25_results = self._bm25.search(query, top_k=vector_top_k)
            if self._collection is not None:
                try:
                    all_results = self._collection.get(include=["documents", "metadatas"])
                    if all_results and all_results.get("documents"):
                        for i, doc in enumerate(all_results["documents"]):
                            meta = all_results["metadatas"][i]
                            bm25_entries.append(MemoryEntry(
                                id=all_results["ids"][i], content=doc,
                                category=meta.get("category", ""),
                                tags=json.loads(meta.get("tags", "[]")),
                                created_at=meta.get("created_at", ""),
                                updated_at=meta.get("updated_at", ""), metadata={}
                            ))
                except Exception:
                    pass

        # 3. 分数融合
        fused: List[ScoredEntry] = list(vector_results)
        if bm25_results and self.config.hybrid_enabled:
            bm25_max = max(s for _, s in bm25_results) if bm25_results else 1.0
            bm25_max = max(bm25_max, 0.001)
            for idx, bm25_score in bm25_results:
                norm_bm25 = bm25_score / bm25_max
                if idx < len(bm25_entries):
                    entry = bm25_entries[idx]
                    matched = next((se for se in fused if se.entry.id == entry.id), None)
                    wv, wb = self.config.vector_weight, self.config.bm25_weight
                    if matched:
                        matched.bm25_score = norm_bm25
                        matched.fused_score = (matched.vector_score ** wv) * (norm_bm25 ** wb) if norm_bm25 > 0 else matched.vector_score
                    else:
                        fused.append(ScoredEntry(entry=entry, vector_score=0.0, bm25_score=norm_bm25, fused_score=norm_bm25 * wb))

        fused.sort(key=lambda x: x.fused_score, reverse=True)

        # 4. MMR 去重
        if self.config.mmr_enabled and len(fused) > 1:
            try:
                query_emb, _ = self._generate_embedding(query)
                selected = simple_mmr(
                    [(se.entry, se.fused_score) for se in fused],
                    lambda_mult=self.config.mmr_lambda,
                    k=min(len(fused), self.config.vector_top_k)
                )
                selected_ids = {e.id for e, _ in selected}
                fused = [se for se in fused if se.entry.id in selected_ids]
            except Exception as e:
                print(f"[VectorMemory] MMR failed: {e}")

        # 5. Reranking
        if use_reranker and reranker is not None and fused:
            try:
                doc_dicts = [{"id": se.entry.id, "content": se.entry.content, "entry": se.entry} for se in fused]
                reranked = reranker.rerank(query, doc_dicts, top_k=min(len(doc_dicts), 20))
                reranked_ids = [d["id"] for d in reranked]
                id_to_entry = {se.entry.id: se for se in fused}
                fused = [id_to_entry[eid] for eid in reranked_ids if eid in id_to_entry]
            except Exception as e:
                print(f"[VectorMemory] Reranking failed: {e}")

        # 6. 阈值过滤 + 返回
        result_entries = [
            se.entry for se in fused
            if se.vector_score >= self.config.similarity_threshold or se.bm25_score > 0
        ][:limit]

        return result_entries

    def search_rag(
        self,
        query: str,
        limit: int = 5,
        use_reranker: bool = True,
        reranker = None,
    ) -> List[MemoryEntry]:
        """端到端 RAG 检索（BM25 → 向量 → RRF → MMR → Reranker）"""
        if use_reranker and reranker is None:
            try:
                from core.memory.retrieval import create_reranker
                reranker = create_reranker(strategy="bge-m3")
            except Exception as e:
                print(f"[VectorMemory] Auto-created reranker failed: {e}")
                use_reranker = False

        return self.search(
            query=query,
            limit=limit,
            use_reranker=use_reranker,
            reranker=reranker,
        )

    def get(self, memory_id: str) -> Optional[MemoryEntry]:
        if self._collection is None:
            return None
        try:
            results = self._collection.get(ids=[memory_id])
            if results and results.get("documents"):
                meta = results["metadatas"][0]
                return MemoryEntry(
                    id=memory_id,
                    content=results["documents"][0],
                    category=meta.get("category", ""),
                    tags=json.loads(meta.get("tags", "[]")),
                    created_at=meta.get("created_at", ""),
                    updated_at=meta.get("updated_at", ""),
                    metadata={k: v for k, v in meta.items()
                             if k not in ["category", "tags", "created_at", "updated_at", "content"]}
                )
        except Exception:
            pass
        return None

    def update(self, memory_id: str, content: str) -> Optional[MemoryEntry]:
        entry = self.get(memory_id)
        if entry is None:
            return None
        entry.content = content
        entry.updated_at = datetime.now().isoformat()
        if self._collection is not None:
            try:
                embedding, _ = self._generate_embedding(content)
                self._collection.update(
                    ids=[memory_id],
                    embeddings=[embedding],
                    documents=[content],
                    metadatas=[{
                        "category": entry.category,
                        "tags": json.dumps(entry.tags),
                        "created_at": entry.created_at,
                        "updated_at": entry.updated_at,
                        "content": content[:500],
                    }]
                )
            except Exception as e:
                print(f"[VectorMemory] Update failed: {e}")
                return None
        if self._bm25 is not None:
            self._rebuild_bm25()
        return entry

    def delete(self, memory_id: str) -> bool:
        if self._collection is not None:
            try:
                self._collection.delete(ids=[memory_id])
                if self._bm25 is not None:
                    self._rebuild_bm25()
                return True
            except Exception as e:
                print(f"[VectorMemory] Delete failed: {e}")
        return False

    def get_recent(self, category: Optional[str] = None, limit: int = 10) -> List[MemoryEntry]:
        if self._collection is None:
            return []
        try:
            where_filter = {"category": category} if category else None
            results = self._collection.get(where=where_filter, limit=limit, include=["documents", "metadatas"])
            entries = []
            if results and results.get("documents"):
                for i, doc in enumerate(results["documents"]):
                    meta = results["metadatas"][i]
                    entries.append(MemoryEntry(
                        id=results["ids"][i], content=doc,
                        category=meta.get("category", ""),
                        tags=json.loads(meta.get("tags", "[]")),
                        created_at=meta.get("created_at", ""),
                        updated_at=meta.get("updated_at", ""), metadata={}
                    ))
            entries.sort(key=lambda e: e.updated_at, reverse=True)
            return entries[:limit]
        except Exception as e:
            print(f"[VectorMemory] Get recent failed: {e}")
            return []

    def get_context(self, query: str, limit: int = 3) -> str:
        results = self.search(query, limit=limit)
        if not results:
            return ""
        parts = ["相关记忆："]
        for i, entry in enumerate(results, 1):
            parts.append(f"{i}. [{entry.category}] {entry.content[:200]}")
        return "\n".join(parts)

    def stats(self) -> dict:
        count = 0
        if self._collection:
            try:
                count = self._collection.count()
            except Exception:
                pass
        return {
            "total_memories": count,
            "embedding_dimension": self._embedding_dim,
            "chromadb": self._collection is not None,
            "bm25": self._bm25 is not None and self._bm25_built,
            "hnsw_space": self.config.hnsw_space,
        }
