"""
Axis 代码库索引器 - BM25版（快速）

策略：不用 slow embedding，专注 BM25 代码检索。
BM25 对代码搜索效果很好（关键词匹配精准）。

运行: python scripts/index_codebase.py
"""

import sys
import ast
import time
import json
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from dotenv import load_dotenv
load_dotenv(dotenv_path=str(project_root / ".env"), override=True)


# ============================================================
# 数据结构
# ============================================================

@dataclass
class CodeChunk:
    name: str
    type_: str           # "class" | "method" | "function"
    file_path: str       # 相对路径
    line_start: int
    line_end: int
    code: str
    docstring: str
    class_name: str = ""

    def to_document(self) -> str:
        """存 ChromaDB document"""
        lines = [
            f"[{self.type_.upper()}] {self.full_name}",
            f"文件: {self.file_path}",
        ]
        if self.docstring:
            lines.append(f"说明: {self.docstring}")
        lines.append(f"代码:\n{self.code}")
        return "\n".join(lines)

    def search_text(self) -> str:
        """BM25 检索用的文本"""
        parts = [
            self.full_name,
            self.type_,
            Path(self.file_path).stem,
            Path(self.file_path).parent.name,
        ]
        if self.docstring:
            parts.append(self.docstring[:200])
        if self.code:
            parts.append(self.code[:300].replace("\n", " "))
        return " ".join(parts)

    @property
    def full_name(self) -> str:
        return f"{self.class_name}.{self.name}" if self.class_name else self.name


# ============================================================
# Python AST 解析
# ============================================================

class ParentNodeVisitor(ast.NodeVisitor):
    def visit(self, node):
        for child in ast.iter_child_nodes(node):
            child._parent_node = node
        self.generic_visit(node)


class PythonCodeIndexer:
    def __init__(self, root_path: str):
        self.root_path = Path(root_path)

    def extract_from_file(self, filepath: Path) -> List[CodeChunk]:
        chunks = []
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                source = f.read()
            tree = ast.parse(source, filename=str(filepath))
        except (SyntaxError, ImportError):
            return []

        ParentNodeVisitor().visit(tree)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                c = self._extract_class(node, source, filepath)
                if c:
                    chunks.append(c)
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if not item.name.startswith("__"):
                            mc = self._extract_method(item, source, filepath, node.name)
                            if mc:
                                chunks.append(mc)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    fc = self._extract_function(node, source, filepath)
                    if fc:
                        chunks.append(fc)
        return chunks

    def _node_end(self, node) -> int:
        return getattr(node, "end_lineno", None) or node.lineno

    def _extract_class(self, node, source, fp) -> Optional[CodeChunk]:
        le = self._node_end(node)
        doc = ast.get_docstring(node) or ""
        code = "\n".join(source.splitlines()[node.lineno - 1:le])
        return CodeChunk(
            name=node.name, type_="class",
            file_path=str(fp.relative_to(self.root_path)),
            line_start=node.lineno, line_end=le,
            code=code, docstring=doc, class_name="",
        )

    def _extract_method(self, node, source, fp, class_name) -> Optional[CodeChunk]:
        le = self._node_end(node)
        doc = ast.get_docstring(node) or ""
        code = "\n".join(source.splitlines()[node.lineno - 1:le])
        return CodeChunk(
            name=node.name, type_="method",
            file_path=str(fp.relative_to(self.root_path)),
            line_start=node.lineno, line_end=le,
            code=code, docstring=doc, class_name=class_name,
        )

    def _extract_function(self, node, source, fp) -> Optional[CodeChunk]:
        le = self._node_end(node)
        doc = ast.get_docstring(node) or ""
        code = "\n".join(source.splitlines()[node.lineno - 1:le])
        return CodeChunk(
            name=node.name, type_="function",
            file_path=str(fp.relative_to(self.root_path)),
            line_start=node.lineno, line_end=le,
            code=code, docstring=doc, class_name="",
        )

    def index_directory(self, subdir: str = "src") -> List[CodeChunk]:
        root = self.root_path / subdir
        all_chunks = []
        py_files = [f for f in root.rglob("*.py") if "__pycache__" not in str(f)]
        print(f"  Found {len(py_files)} Python files")
        for fp in sorted(py_files):
            cs = self.extract_from_file(fp)
            all_chunks.extend(cs)
            rel = fp.relative_to(self.root_path)
            print(f"    + {rel}: {len(cs)} chunks")
        return all_chunks


# ============================================================
# 索引
# ============================================================

def index_axis_code():
    from core.memory.vector_memory import VectorMemoryStore, SearchConfig, MemoryEntry

    print("=" * 60)
    print("Axis 代码库索引 - 代码级上下文感知")
    print("=" * 60)

    # Step 1: 提取
    print("\n[Step 1] 提取代码块...")
    indexer = PythonCodeIndexer(str(project_root))
    chunks = indexer.index_directory("src")
    print(f"  Total: {len(chunks)} chunks")
    if not chunks:
        return
    by_type = {}
    for c in chunks:
        by_type[c.type_] = by_type.get(c.type_, 0) + 1
    print(f"  Breakdown: {by_type}")

    # Step 2: 创建 VectorMemory
    print("\n[Step 2] 创建 VectorMemory...")
    memory = VectorMemoryStore(
        storage_path=str(project_root / "data" / "axis_memory"),
        collection_name="axis_codebase_bm25",
        embedding_client=None,
        config=SearchConfig(
            hybrid_enabled=False,
            mmr_enabled=False,
            vector_top_k=30,
            final_top_k=5,
            similarity_threshold=0.0,
        )
    )

    try:
        memory._chroma_client.delete_collection("axis_codebase_bm25")
        memory._init_chromadb()
        print("  Old collection cleared.")
    except Exception as e:
        print(f"  Clear: {e}")

    # Step 3: 写入 ChromaDB（deterministic fallback embedding）
    print("\n[Step 3] 写入 ChromaDB...")
    t0 = time.time()
    chroma_col = memory._collection
    import datetime

    for i, chunk in enumerate(chunks):
        emb, dim = memory._generate_embedding(chunk.search_text())
        now = datetime.datetime.now().isoformat()
        meta = {
            "category": "code",
            "tags": json.dumps([chunk.type_, Path(chunk.file_path).stem]),
            "chunk_name": chunk.full_name,
            "chunk_type": chunk.type_,
            "file_path": chunk.file_path,
            "line_start": str(chunk.line_start),
            "line_end": str(chunk.line_end),
            "docstring": chunk.docstring[:300] if chunk.docstring else "",
            "created_at": now,
            "updated_at": now,
        }
        chroma_col.add(
            ids=[f"code_{i:04d}"],
            embeddings=[emb],
            documents=[chunk.to_document()],
            metadatas=[meta],
        )
        if (i + 1) % 50 == 0:
            print(f"    {i+1}/{len(chunks)}...")
    print(f"  Written {len(chunks)} entries in {time.time()-t0:.1f}s")

    # Step 4: 构建 BM25 索引
    print("\n[Step 4] 构建 BM25 索引...")
    t0 = time.time()
    entries = []
    for i, chunk in enumerate(chunks):
        now = datetime.datetime.now().isoformat()
        entries.append(MemoryEntry(
            id=f"code_{i:04d}",
            content=chunk.search_text(),  # BM25 用 search_text
            category="code",
            tags=[chunk.type_, Path(chunk.file_path).stem, Path(chunk.file_path).parent.name],
            created_at=now, updated_at=now,
            metadata={
                "chunk_name": chunk.full_name,
                "chunk_type": chunk.type_,
                "file_path": chunk.file_path,
            }
        ))

    memory._bm25.build(entries)
    print(f"  BM25 built in {time.time()-t0:.1f}s ({len(entries)} entries)")

    # Step 5: 检索验证
    print("\n" + "=" * 60)
    print("检索验证 - 代码级上下文感知")
    print("=" * 60)

    tests = [
        ("Intent Engine parse", "IntentEngine 意图解析 parse 流程"),
        ("Planner asyncio task planning", "TaskPlanner 规划 asyncio gather"),
        ("code_executor python subprocess", "Python 执行 subprocess 流程"),
        ("SkillRegistry register skill", "register 热加载机制"),
        ("VectorMemory Hybrid Search", "混合检索 BM25 MMR"),
        ("Feishu calendar event", "飞书日历 create_event 创建会议"),
    ]

    for q, _ in tests:
        results = memory.search_code(q, limit=3)
        print(f"\n  Q: {q}")
        if results:
            for r in results[:3]:
                m = r.metadata
                print(f"    [{m.get('chunk_type','?')}] {m.get('chunk_name','?')} ({m.get('file_path','?')})")
                # 显示 docstring
                doc_lines = r.content.splitlines()
                for line in doc_lines[:4]:
                    if "说明:" in line or "CLASS" in line or "FUNCTION" in line or "METHOD" in line:
                        print(f"      {line[:80]}")
        else:
            print("    (no results)")

    stats = memory.stats()
    print(f"\n{'='*60}")
    print(f"索引完成: {len(chunks)} 代码块")
    print(f"  ChromaDB: {stats['chromadb']} ({stats['total_memories']} entries)")
    print(f"  BM25: {stats['bm25']}")
    print("=" * 60)


if __name__ == "__main__":
    index_axis_code()
