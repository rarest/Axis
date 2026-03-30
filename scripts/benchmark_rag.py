"""
RAG Benchmark 评估脚本

评估 Axis VectorMemory 的检索质量。

运行:
    python scripts/benchmark_rag.py
"""

import sys
import time
import json
from pathlib import Path
from dataclasses import dataclass, asdict

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from dotenv import load_dotenv
load_dotenv(dotenv_path=str(project_root / ".env"), override=True)


# ============================================================
# Benchmark 数据
# ============================================================

@dataclass
class BenchmarkQuery:
    """基准查询"""
    query: str
    expected_modules: list  # 期望返回的模块（文件路径关键词）
    description: str
    category: str = "code"


# Axis 项目代码相关的 benchmark queries
BENCHMARK_QUERIES = [
    # Intent Engine
    BenchmarkQuery(
        query="Intent Engine 如何解析用户意图",
        expected_modules=["intent_engine.py", "intent"],
        description="意图解析",
        category="code",
    ),
    BenchmarkQuery(
        query="Planner 任务规划流程",
        expected_modules=["task_planner.py", "planner"],
        description="任务规划",
        category="code",
    ),
    BenchmarkQuery(
        query="VectorMemory 混合检索如何实现",
        expected_modules=["vector_memory.py", "memory"],
        description="混合检索",
        category="code",
    ),
    BenchmarkQuery(
        query="SkillRegistry 如何注册 skill",
        expected_modules=["skill_registry.py", "skill"],
        description="Skill注册",
        category="code",
    ),
    BenchmarkQuery(
        query="飞书日历如何创建会议事件",
        expected_modules=["calendar_client.py", "feishu"],
        description="飞书日历",
        category="code",
    ),
    BenchmarkQuery(
        query="Embedding 模型有哪些",
        expected_modules=["embedding_client.py", "embedding"],
        description="Embedding配置",
        category="code",
    ),
    BenchmarkQuery(
        query="code_executor 执行代码流程",
        expected_modules=["code_executor_skill.py", "code_executor"],
        description="代码执行",
        category="code",
    ),
    BenchmarkQuery(
        query="Chromadb Hybrid Search RRF 融合",
        expected_modules=["vector_memory.py", "Hybrid", "RRF"],
        description="RRF融合",
        category="code",
    ),
    BenchmarkQuery(
        query="BGE-m3 Ollama 本地向量",
        expected_modules=["embedding_client.py", "bge-m3", "ollama"],
        description="Ollama BGE",
        category="code",
    ),
    BenchmarkQuery(
        query="MMR 最大边际相关性 去重",
        expected_modules=["vector_memory.py", "MMR"],
        description="MMR去重",
        category="code",
    ),
    # 通用知识
    BenchmarkQuery(
        query="Axis 项目架构设计",
        expected_modules=["memory", "planner", "skill"],
        description="项目架构",
        category="general",
    ),
    BenchmarkQuery(
        query="Phase 2 完成了哪些功能",
        expected_modules=["Phase-2", "calendar", "email", "embedding"],
        description="Phase2进度",
        category="general",
    ),
]


# ============================================================
# 评估函数
# ============================================================

def run_benchmark(
    memory_store,
    queries: list = None,
    use_reranker: bool = True,
    top_k: int = 10,
) -> dict:
    """
    运行 RAG Benchmark

    Args:
        memory_store: VectorMemoryStore 实例
        queries: 查询列表
        use_reranker: 是否使用 Reranking
        top_k: 评估时检索多少条

    Returns:
        评估结果字典
    """
    from core.memory.retrieval import (
        evaluate_retrieval,
        RetrievalMetrics,
    )

    if queries is None:
        queries = BENCHMARK_QUERIES

    # 对每个 query 执行检索，收集结果
    all_results = []   # 每条 query 的检索结果 IDs
    all_ground_truth = []  # 每条 query 的期望模块

    retrieval_times = []

    for bq in queries:
        t0 = time.time()

        # 检索
        results = memory_store.search_rag(
            query=bq.query,
            limit=top_k,
            use_reranker=use_reranker,
        )

        elapsed = time.time() - t0
        retrieval_times.append(elapsed)

        # 提取结果中的文件路径关键词
        result_ids = [r.id for r in results]
        all_results.append(result_ids)

        # ground truth：所有包含期望模块的 entry
        gt_ids = []
        if memory_store._collection:
            try:
                all_data = memory_store._collection.get(
                    include=["metadatas", "documents"]
                )
                for i, meta in enumerate(all_data["metadatas"]):
                    file_path = meta.get("file_path", "")
                    chunk_name = meta.get("chunk_name", "")
                    for expected in bq.expected_modules:
                        if expected.lower() in file_path.lower() or expected.lower() in chunk_name.lower():
                            gt_ids.append(all_data["ids"][i])
                            break
            except Exception:
                pass

        all_ground_truth.append(list(set(gt_ids)))

    # 评估
    metrics = evaluate_retrieval(all_results, all_ground_truth, k_values=[1, 3, 5, 10])

    # 计算 Recall（命中率）
    hit_rates = {}
    for k in [1, 3, 5, 10]:
        hits = sum(
            1 for result_ids, gt_ids in zip(all_results, all_ground_truth)
            if any(rid in gt_ids for rid in result_ids[:k])
        )
        hit_rates[f"HitRate@{k}"] = hits / len(all_results)

    # Top-K 精确率
    precisions = {}
    for k in [1, 3, 5, 10]:
        total_relevant = sum(
            len(set(result_ids[:k]) & set(gt_ids))
            for result_ids, gt_ids in zip(all_results, all_ground_truth)
        )
        total_retrieved = k * len(all_results)
        precisions[f"Precision@{k}"] = total_relevant / max(total_retrieved, 1)

    return {
        "n_queries": len(queries),
        "top_k": top_k,
        "use_reranker": use_reranker,
        "avg_retrieval_time_ms": sum(retrieval_times) / len(retrieval_times) * 1000,
        "total_retrieval_time_ms": sum(retrieval_times) * 1000,
        "metrics": {
            "HitRate@1": hit_rates.get("HitRate@1", 0),
            "HitRate@3": hit_rates.get("HitRate@3", 0),
            "HitRate@5": hit_rates.get("HitRate@5", 0),
            "HitRate@10": hit_rates.get("HitRate@10", 0),
            "Precision@1": precisions.get("Precision@1", 0),
            "Precision@3": precisions.get("Precision@3", 0),
            "Precision@5": precisions.get("Precision@5", 0),
            "Precision@10": precisions.get("Precision@10", 0),
            "MRR": metrics.mrr,
            "Recall@5": metrics.recall_at_k.get(5, 0),
            "Recall@10": metrics.recall_at_k.get(10, 0),
        },
        "per_query_results": [
            {
                "query": bq.query,
                "description": bq.description,
                "category": bq.category,
                "expected": bq.expected_modules,
                "hit_at_1": any(rid in all_ground_truth[i] for rid in all_results[i][:1])
                           if all_ground_truth[i] else False,
                "hit_at_3": any(rid in all_ground_truth[i] for rid in all_results[i][:3])
                           if all_ground_truth[i] else False,
                "top_results": [
                    {"id": rid, "meta": {"chunk_name": memory_store.get(rid).metadata.get("chunk_name") if memory_store.get(rid) else "?"}}
                    for rid in all_results[i][:5]
                ] if i < 5 else [],
            }
            for i, bq in enumerate(queries)
        ],
    }


def print_report(report: dict):
    """打印评估报告"""
    print()
    print("=" * 70)
    print("  Axis RAG Benchmark Report")
    print("=" * 70)
    print(f"  查询数量:     {report['n_queries']}")
    print(f"  Top-K:       {report['top_k']}")
    print(f"  Reranker:    {'BGE-m3 Quasi-Reranker' if report['use_reranker'] else 'No'}")
    print(f"  平均检索时间: {report['avg_retrieval_time_ms']:.1f} ms")
    print()

    m = report["metrics"]

    print("  " + "-" * 66)
    print(f"  {'Metric':<20} {'Value':>15}")
    print("  " + "-" * 66)
    print(f"  {'HitRate@1':<20} {m['HitRate@1']:>15.1%}")
    print(f"  {'HitRate@3':<20} {m['HitRate@3']:>15.1%}")
    print(f"  {'HitRate@5':<20} {m['HitRate@5']:>15.1%}")
    print(f"  {'HitRate@10':<20} {m['HitRate@10']:>15.1%}")
    print("  " + "-" * 66)
    print(f"  {'MRR':<20} {m['MRR']:>15.3f}")
    print("  " + "-" * 66)
    print(f"  {'Precision@1':<20} {m['Precision@1']:>15.1%}")
    print(f"  {'Precision@3':<20} {m['Precision@3']:>15.1%}")
    print(f"  {'Precision@5':<20} {m['Precision@5']:>15.1%}")
    print("  " + "-" * 66)
    print(f"  {'Recall@5':<20} {m['Recall@5']:>15.1%}")
    print(f"  {'Recall@10':<20} {m['Recall@10']:>15.1%}")
    print("=" * 70)

    # 显示失败查询
    failed = [qr for qr in report["per_query_results"] if not qr["hit_at_3"]]
    if failed:
        print(f"\n  未命中 (Hit@3) 的查询 ({len(failed)}/{report['n_queries']}):")
        for qr in failed[:5]:
            print(f"    - [{qr['category']}] {qr['query'][:50]}")
            print(f"      期望: {qr['expected']}")


def save_report(report: dict, path: str = None):
    """保存评估报告到 JSON"""
    if path is None:
        path = project_root / "data" / "rag_benchmark.json"
    else:
        path = Path(path)

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n  报告已保存: {path}")


# ============================================================
# 主函数
# ============================================================

def main():
    from core.memory.vector_memory import VectorMemoryStore, SearchConfig
    from integrations.embedding_client import create_embedding_client

    print("=" * 70)
    print("  Axis RAG Benchmark - ChromaDB + BGE-m3 + Reranking")
    print("=" * 70)

    # 初始化 VectorMemory
    print("\n[1/3] 初始化 VectorMemory...")
    embed_client = create_embedding_client("local", model="bge-m3:latest")
    memory = VectorMemoryStore(
        storage_path=str(project_root / "data" / "axis_memory"),
        collection_name="axis_codebase_bm25",
        embedding_client=None,  # deterministic fallback
        config=SearchConfig(
            hybrid_enabled=False,  # 纯 BM25
            mmr_enabled=False,
            vector_top_k=30,
            final_top_k=10,
            similarity_threshold=0.0,
        )
    )

    stats = memory.stats()
    print(f"  Collection: {stats['total_memories']} entries")
    print(f"  BM25: {stats['bm25']}")
    print(f"  ChromaDB: {stats['chromadb']}")

    # 加载 benchmark 用的 collection（带真实 embedding）
    print("\n[2/3] 加载 benchmark 专用 collection...")
    try:
        memory_real_emb = VectorMemoryStore(
            storage_path=str(project_root / "data" / "axis_memory"),
            collection_name="axis_codebase",
            embedding_client=embed_client,
            config=SearchConfig(
                hybrid_enabled=True,
                mmr_enabled=True,
                mmr_lambda=0.5,
                vector_top_k=30,
                final_top_k=10,
                similarity_threshold=0.25,
            )
        )
        real_stats = memory_real_emb.stats()
        print(f"  axis_codebase: {real_stats['total_memories']} entries (with real embeddings)")
        has_real = real_stats["total_memories"] > 0
    except Exception as e:
        print(f"  axis_codebase not available: {e}")
        has_real = False
        memory_real_emb = memory

    # 运行 benchmark
    print("\n[3/3] 运行 Benchmark...")
    print("\n  === WITHOUT Reranking ===")
    report_no_rerank = run_benchmark(
        memory if not has_real else memory_real_emb,
        queries=BENCHMARK_QUERIES,
        use_reranker=False,
        top_k=10,
    )
    print_report(report_no_rerank)

    print("\n  === WITH Reranking ===")
    report_with_rerank = run_benchmark(
        memory if not has_real else memory_real_emb,
        queries=BENCHMARK_QUERIES,
        use_reranker=True,
        top_k=10,
    )
    print_report(report_with_rerank)

    # 对比
    print("\n  === 对比：Reranking 提升 ===")
    m1 = report_no_rerank["metrics"]
    m2 = report_with_rerank["metrics"]

    for key in ["HitRate@1", "HitRate@3", "HitRate@5", "MRR", "Precision@3"]:
        v1 = m1.get(key, 0)
        v2 = m2.get(key, 0)
        delta = v2 - v1
        arrow = "↑" if delta > 0 else "↓" if delta < 0 else "="
        print(f"  {key:<15}: {v1:.1%} → {v2:.1%}  {arrow} {abs(delta):.1%}")

    # 保存报告
    save_report(report_with_rerank)

    print("\n  Benchmark 完成!")


if __name__ == "__main__":
    main()
