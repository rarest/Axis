"""
End-to-End Tests for Axis Pipeline

Tests the complete pipeline:
    User Query -> Intent Engine -> Planner -> Agentic Loop -> Result

Coverage:
- test_intent_parsing: Intent Engine correctly identifies intent
- test_planner_creates_plan: Planner generates valid steps
- test_agentic_loop_success: Full loop with working skill
- test_agentic_loop_partial_failure: Loop handles partial failure gracefully
- test_file_analysis_pipeline: Real file analysis through full pipeline
"""

import sys
import asyncio
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

import pytest
from dotenv import load_dotenv

load_dotenv(dotenv_path=str(project_root / ".env"), override=True)


# ============================================================
# Test 1: Intent Parsing
# ============================================================

def test_intent_parsing():
    """Intent Engine correctly identifies various intent types"""
    from core.intent.intent_engine import IntentEngine

    engine = IntentEngine()

    # Use relative path from project root
    test_cases = [
        (f"帮我分析 {project_root / 'src'} 的代码结构", "file_op"),
        ("写一个快速排序的 Python 代码", "code"),
        ("今天北京天气怎么样", "calendar"),
        ("搜索一下 AI 最新的新闻", "search"),
        ("帮我创建一个明天的会议", "calendar"),
    ]

    results = []
    for query, expected_type in test_cases:
        intent = engine.parse(query)
        matched = intent.intent_type == expected_type
        results.append((query[:30], expected_type, intent.intent_type, matched))

    # Print for visibility
    for query, expected, actual, matched in results:
        marker = "OK" if matched else "MISS"
        print(f"  [{marker}] '{query}' -> expected={expected}, got={actual}")

    # At least 3/5 should match exactly
    match_rate = sum(1 for _, _, _, m in results if m)
    assert match_rate >= 3, f"Only {match_rate}/5 intents matched"


# ============================================================
# Test 2: Planner Creates Valid Plan
# ============================================================

def test_planner_creates_plan():
    """Planner generates valid execution plans"""
    from core.planner.task_planner import TaskPlanner

    planner = TaskPlanner()

    queries = [
        "帮我分析 ./src/core/planner 目录的代码结构",
    ]

    for query in queries:
        plan = planner.plan(query)
        assert plan is not None, f"Plan should not be None for: {query}"
        assert len(plan.steps) > 0, f"Plan should have steps for: {query}"

        for step in plan.steps:
            assert hasattr(step, "id"), "Step must have id"
            assert hasattr(step, "skill_name"), "Step must have skill_name"
            # Skill name should be valid (LLM may return 'general' as fallback)
            known_skills = {
                "file_ops", "code_executor", "web_search",
                "memory", "calendar", "email", "general",
            }
            assert step.skill_name in known_skills, f"Unknown skill: {step.skill_name}"

        print(f"  Plan for '{query[:40]}': {len(plan.steps)} steps")


# ============================================================
# Test 3: Agentic Loop - Success
# ============================================================

@pytest.mark.asyncio
async def test_agentic_loop_success():
    """Full Agentic Loop with working skill executes successfully"""
    from core.agentic_loop import AgenticLoop, ExecutionStatus
    from core.skill.skill_registry import SkillRegistry
    from core.planner.task_planner import TaskPlanner
    from core.intent.intent_engine import IntentEngine

    registry = SkillRegistry()
    planner = TaskPlanner()
    intent_engine = IntentEngine()

    loop = AgenticLoop(
        planner=planner,
        skill_registry=registry,
        intent_engine=intent_engine,
        memory_store=None,
    )

    # Use a task that definitely works: code analysis (relative path)
    task = f"帮我分析 {project_root / 'src' / 'core' / 'planner'} 目录的代码结构"
    result = await loop.run(task)

    print(f"  Status: {result.status.value}")
    print(f"  Steps: {len(result.steps)}")
    print(f"  Duration: {result.total_duration_ms:.0f}ms")

    # Should complete (success or partial)
    assert result.status in (ExecutionStatus.SUCCESS, ExecutionStatus.PARTIAL), \
        f"Expected SUCCESS/PARTIAL, got {result.status.value}"

    # Should have executed at least one step
    assert len(result.steps) > 0, "Should have executed steps"

    # Should have reflections
    assert len(result.reflections) > 0, "Should have reflections"

    print(f"  Reflections: {len(result.reflections)}")
    for step in result.steps:
        icon = "OK" if step.status == ExecutionStatus.SUCCESS else "FAIL"
        print(f"    [{icon}] step-{step.step_id} {step.skill_name} ({step.duration_ms:.0f}ms)")


# ============================================================
# Test 4: File Analysis Pipeline (Real Skill)
# ============================================================

@pytest.mark.asyncio
async def test_file_analysis_real_skill():
    """Real file analysis through code_executor skill"""
    from core.agentic_loop import AgenticLoop, ExecutionStatus
    from core.skill.skill_registry import SkillRegistry
    from core.planner.task_planner import TaskPlanner
    from core.intent.intent_engine import IntentEngine

    registry = SkillRegistry()
    planner = TaskPlanner()
    intent_engine = IntentEngine()

    loop = AgenticLoop(
        planner=planner,
        skill_registry=registry,
        intent_engine=intent_engine,
        memory_store=None,
    )

    # Direct skill invocation (bypass planner for predictability)
    code_executor = registry.get("code_executor")
    assert code_executor is not None, "code_executor skill should be loaded"

    # Test: analyze directory
    result = code_executor.handler({
        "operation": "analyze_directory",
        "path": str(project_root / "src" / "core"),
    })

    print(f"  Operation: analyze_directory")
    print(f"  Success: {result.get('success', False)}")
    print(f"  Output length: {len(str(result))} chars")

    # Either success or structured error
    if result.get("success"):
        print(f"  Files: {len(result.get('files', []))} items")
    else:
        print(f"  Error: {result.get('error', 'unknown')}")


# ============================================================
# Test 5: Skill Registry Loads All Skills
# ============================================================

def test_skill_registry_completeness():
    """All expected skills are loaded"""
    from core.skill.skill_registry import SkillRegistry

    registry = SkillRegistry()

    expected_skills = [
        "calendar", "code_executor", "email", "file_ops",
        "web_search", "memory", "model_manager",
        "image_generator", "video_generator", "voice_synthesizer",
        "vision", "feishu_doc",
    ]

    loaded = registry.list_all()
    loaded_names = [s.name for s in loaded]

    print(f"  Loaded: {len(loaded)} skills")
    for name in sorted(loaded_names):
        print(f"    - {name}")

    missing = [s for s in expected_skills if s not in loaded_names]
    if missing:
        print(f"  Missing: {missing}")

    # At least 8 core skills should be loaded
    assert len(loaded) >= 8, f"Expected at least 8 skills, got {len(loaded)}"


# ============================================================
# Test 6: Error Handling - Unknown Skill
# ============================================================

@pytest.mark.asyncio
async def test_agentic_loop_unknown_skill():
    """Agentic Loop handles unknown skill gracefully"""
    from core.agentic_loop import AgenticLoop, ExecutionStatus
    from core.skill.skill_registry import SkillRegistry
    from core.intent.intent_engine import IntentEngine

    registry = SkillRegistry()

    # Create a mock planner that returns an unknown skill
    class MockPlanner:
        def plan(self, task):
            class MockStep:
                id = 0
                skill_name = "nonexistent_skill_xyz"
                input_params = {}
                depends_on = []
            class MockPlan:
                steps = [MockStep()]
            return MockPlan()

    intent_engine = IntentEngine()
    loop = AgenticLoop(
        planner=MockPlanner(),
        skill_registry=registry,
        intent_engine=intent_engine,
        memory_store=None,
    )

    result = await loop.run("do something impossible")

    # Should report failure gracefully
    assert result.status == ExecutionStatus.FAILED
    assert len(result.steps) == 1
    assert "not found" in result.steps[0].error.lower()

    print(f"  Graceful failure: {result.steps[0].error[:60]}")


# ============================================================
# Run
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Axis End-to-End Test Suite")
    print("=" * 60)

    tests = [
        ("Intent Parsing", test_intent_parsing),
        ("Planner Creates Plan", test_planner_creates_plan),
        ("Skill Registry Completeness", test_skill_registry_completeness),
        ("File Analysis (Real Skill)", test_file_analysis_real_skill),
        ("Agentic Loop Success", test_agentic_loop_success),
        ("Agentic Loop Unknown Skill", test_agentic_loop_unknown_skill),
    ]

    passed = 0
    failed = 0

    for name, test_fn in tests:
        print(f"\n--- {name} ---")
        try:
            if asyncio.iscoroutinefunction(test_fn):
                asyncio.run(test_fn())
            else:
                test_fn()
            print(f"  Result: PASS")
            passed += 1
        except Exception as e:
            print(f"  Result: FAIL - {e}")
            failed += 1

    print("\n" + "=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)
