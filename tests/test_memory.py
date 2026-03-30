"""
VectorMemory + ChromaDB 测试
"""

import pytest
from pathlib import Path
import tempfile
import shutil


class TestVectorMemory:
    """VectorMemory 单元测试"""

    @pytest.fixture
    def memory_store(self):
        """创建临时 VectorMemory"""
        from core.memory.vector_memory import VectorMemoryStore, SearchConfig
        from integrations.embedding_client import MockEmbeddingClient

        tmp_dir = tempfile.mkdtemp()
        store = VectorMemoryStore(
            storage_path=tmp_dir,
            collection_name="test_memory",
            embedding_client=MockEmbeddingClient(),
            config=SearchConfig(
                hybrid_enabled=True,
                mmr_enabled=False,
                vector_top_k=10,
                final_top_k=5,
                similarity_threshold=0.0,
            )
        )
        yield store
        # Cleanup
        shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_memory_store_init(self, memory_store):
        """初始化"""
        assert memory_store is not None
        assert memory_store._collection is not None

    def test_add_memory(self, memory_store):
        """添加记忆"""
        entry = memory_store.add(
            content="这是一个测试记忆",
            category="test",
            tags=["pytest"]
        )
        assert entry.id is not None
        assert entry.content == "这是一个测试记忆"
        assert entry.category == "test"

    def test_search_memory(self, memory_store):
        """搜索记忆"""
        # 添加多个记忆
        memory_store.add("苹果是一种水果", category="food", tags=["水果"])
        memory_store.add("Python 是编程语言", category="tech", tags=["编程"])
        memory_store.add("篮球是运动", category="sport", tags=["运动"])

        # 搜索水果
        results = memory_store.search("水果")
        assert len(results) > 0
        # 验证第一个结果包含相关内容
        content_found = any("苹果" in r.content or "水果" in r.content for r in results)
        assert content_found

    def test_get_recent(self, memory_store):
        """获取最近记忆"""
        memory_store.add("记忆1", category="test")
        memory_store.add("记忆2", category="test")
        results = memory_store.get_recent(limit=5)
        assert len(results) >= 2

    def test_stats(self, memory_store):
        """统计信息"""
        memory_store.add("统计测试", category="test")
        stats = memory_store.stats()
        assert "chromadb" in stats
        assert stats["chromadb"] is True


class TestCodeExecutor:
    """Code Executor 测试"""

    @pytest.fixture
    def executor(self):
        from core.skill.code_executor_skill import CodeExecutorSkill
        return CodeExecutorSkill()

    def test_executor_init(self, executor):
        """初始化"""
        assert executor.name == "code_executor"

    def test_python_execution(self, executor):
        """Python 代码执行"""
        result = executor.execute({
            "operation": "code",
            "language": "python",
            "code": "print('hello from python')"
        })
        assert result["success"] is True
        assert "hello from python" in result.get("output", "")

    def test_directory_analysis(self, executor):
        """目录分析"""
        result = executor.execute({
            "operation": "analyze_directory",
            "path": "E:/Axis/src",
            "max_depth": 1
        })
        assert result["success"] is True
        assert "tree" in result
        assert "stats" in result
        assert result["stats"]["total_files"] > 0

    def test_code_search(self, executor):
        """代码搜索"""
        result = executor.execute({
            "operation": "search_code",
            "pattern": "class IntentEngine",
            "search_path": "E:/Axis/src/core/intent",
            "file_pattern": "*.py"
        })
        assert result["success"] is True
        assert "matches_by_file" in result or "summary" in result

    def test_git_status(self, executor):
        """Git 状态（测试项目根目录）"""
        # Use project root as git repo (Axis 本身可能不是 git 仓库)
        git_path = str(Path(__file__).parent.parent)
        if not Path(git_path / ".git").exists():
            pytest.skip("Project root is not a git repository")
        result = executor.execute({
            "operation": "git",
            "git_command": "status",
            "path": git_path
        })
        assert result["success"] is True
        assert "branch" in result

    def test_unknown_operation(self, executor):
        """未知操作"""
        result = executor.execute({
            "operation": "nonexistent_operation"
        })
        assert result["success"] is False
        assert "error" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
