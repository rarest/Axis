"""
LangChain LCEL 学习 - Axis 组件集成

LCEL (LangChain Expression Language) 核心概念:
1. 一切都是 Runnable（可串联）
2. |  operator = pipe/chain（管道）
3. .invoke() = 同步执行，.ainvoke() = 异步执行
4. LCEL 提供内置的 retry / parallel / fallback / cache

本文目标：
- 用 Axis IntentEngine + Planner + SkillRegistry 构建 LCEL Chain
- 演示 LCEL 的 Runnable 协议
- 展示如何用 LCEL 组合 Axis 组件

依赖：
    pip install langchain langchain-core
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env", override=True)


# ============================================================
# LCEL 基础：Runnable 协议
# ============================================================
# 所有 LCEL 对象都实现 Runnable 协议：
#   .invoke(input) -> output
#   .batch(inputs) -> outputs
#   .stream(input) -> generator
# ============================================================

from langchain_core.runnables import (
    Runnable, RunnableLambda, RunnableParallel,
    RunnableSequence, RunnableConfig
)
from langchain_core.output_parsers import StrOutputParser, JsonOutputParser
from langchain_core.prompts import PromptTemplate


# ============================================================
# Axis LCEL 组件封装
# ============================================================

class IntentParsingChain(Runnable):
    """
    Axis Intent 解析 - 封装为 LCEL Runnable

    输入: 用户查询 (str)
    输出: Intent 对象 (dict)
    """

    def __init__(self):
        from core.intent.intent_engine import IntentEngine
        self.engine = IntentEngine()

    def invoke(self, input: str, config: RunnableConfig = None) -> dict:
        intent = self.engine.parse(input)
        return {
            "query": input,
            "intent_type": intent.intent_type,
            "action": intent.action,
            "confidence": intent.confidence,
            "reasoning": intent.reasoning,
        }

    async def ainvoke(self, input: str, config: RunnableConfig = None) -> dict:
        return self.invoke(input, config)


class SkillExecutionChain(Runnable):
    """
    Axis Skill 执行 - 封装为 LCEL Runnable

    输入: Intent dict
    输出: 执行结果 dict
    """

    def __init__(self, skill_registry):
        self.registry = skill_registry

    def invoke(self, input: dict, config: RunnableConfig = None) -> dict:
        intent_type = input.get("intent_type", "general")
        skill_name = self._intent_to_skill(intent_type)

        skill = self.registry.get(skill_name)
        if not skill:
            return {"success": False, "error": f"Skill not found: {skill_name}"}

        try:
            result = skill.handler({"query": input.get("query", "")})
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def ainvoke(self, input: dict, config: RunnableConfig = None) -> dict:
        return self.invoke(input, config)

    def _intent_to_skill(self, intent_type: str) -> str:
        mapping = {
            "file_op": "file_ops",
            "code": "code_executor",
            "search": "web_search",
            "calendar": "calendar",
            "email": "email",
            "general": "general_conversation",
            "image_gen": "image_generator",
        }
        return mapping.get(intent_type, "general_conversation")


class ResponseFormatterChain(Runnable):
    """
    响应格式化 - LCEL Runnable
    """

    def invoke(self, input: dict, config: RunnableConfig = None) -> str:
        # 简单格式化
        skill_result = input.get("skill_result", {})
        if isinstance(skill_result, dict):
            if skill_result.get("success"):
                output = skill_result.get("output", skill_result.get("content", ""))
                return f"执行成功：\n{output}"
            else:
                return f"执行失败：{skill_result.get('error', 'unknown')}"
        return str(skill_result)


# ============================================================
# LCEL Chain 构建
# ============================================================

def build_axis_lcel_chain(skill_registry):
    """
    构建 Axis LCEL Chain

    流程:
        Query -> Intent Parse -> Skill Select -> Skill Execute -> Format Response
    """

    # Step 1: Intent parsing
    intent_chain = IntentParsingChain()

    # Step 2: Skill execution (使用 Intent 结果选择 skill)
    skill_chain = SkillExecutionChain(skill_registry)

    # Step 3: Response formatter
    formatter = ResponseFormatterChain()

    # LCEL 管道：| 表示串联
    chain = intent_chain | skill_chain | formatter

    return chain


# ============================================================
# LCEL 高级特性演示
# ============================================================

def demo_lcel_features():
    """演示 LCEL 高级特性"""
    from langchain_core.runnables import (
        RunnableLambda, RunnableParallel, RunnablePassthrough
    )

    print("=" * 60)
    print("LCEL 高级特性")
    print("=" * 60)

    # ============================================================
    # 1. RunnableParallel - 并行执行
    # ============================================================
    print("\n[1] RunnableParallel - 并行执行")

    parallel = RunnableParallel({
        "weather": RunnableLambda(lambda x: {"city": x["city"], "temp": 22}),
        "news": RunnableLambda(lambda x: {"topic": x["topic"], "headlines": ["AI突破", "芯片大涨"]}),
        "time": RunnableLambda(lambda x: {"timestamp": "2026-03-30 14:00"}),
    })

    result = parallel.invoke({"city": "北京", "topic": "科技"})
    print(f"  输入: {{city: 北京, topic: 科技}}")
    print(f"  输出: {result}")

    # Axis 场景：并行执行多个不相关的 skill
    print("\n  Axis 场景：并行查询日历 + 邮件 + 天气")
    parallel_axis = RunnableParallel({
        "calendar": RunnableLambda(lambda x: {"events": ["会议 15:00", "review 16:00"]}),
        "email": RunnableLambda(lambda x: {"unread": 3, "from": ["Alice", "Bob"]}),
        "memory": RunnableLambda(lambda x: {"recent": ["Axis 项目讨论", "架构评审"]}),
    })
    r = parallel_axis.invoke({})
    print(f"  结果: {r}")

    # ============================================================
    # 2. Fallback - 失败时降级
    # ============================================================
    print("\n[2] Fallback - 失败时降级")

    def unreliable_step(x):
        if "fail" in x.lower():
            raise ValueError("Simulated failure")
        return f"Success: {x}"

    chain_with_fallback = (
        RunnableLambda(unreliable_step)
        | RunnableLambda(lambda x: {"output": x})
    )

    # 添加 fallback（在 LCEL 中可以用 .with_fallbacks）
    fallback_chain = RunnableLambda(unreliable_step).with_fallbacks(
        [RunnableLambda(lambda x: {"output": f"Fallback response for: {x}", "from_fallback": True})]
    )

    print(f"  正常调用: {fallback_chain.invoke('hello')}")
    print(f"  失败降级: {fallback_chain.invoke('fail')}")

    # ============================================================
    # 3. Branch - 条件分支
    # ============================================================
    print("\n[3] Conditional Branch")

    from langchain_core.runnables import RunnableBranch

    branch = RunnableBranch(
        (lambda x: "code" in x.lower(),
         RunnableLambda(lambda x: {"skill": "code_executor", "reason": "contains 'code'"})),
        (lambda x: "search" in x.lower(),
         RunnableLambda(lambda x: {"skill": "web_search", "reason": "contains 'search'"})),
        RunnableLambda(lambda x: {"skill": "general_conversation", "reason": "default"}),
    )

    test_cases = ["帮我写代码", "搜索新闻", "今天天气"]
    for tc in test_cases:
        print(f"  '{tc}' -> {branch.invoke(tc)}")

    # ============================================================
    # 4. Retry - 自动重试
    # ============================================================
    print("\n[4] Retry - 自动重试")

    attempt_counter = {"n": 0}

    def sometimes_fails(x):
        attempt_counter["n"] += 1
        if attempt_counter["n"] < 2:
            raise ConnectionError(f"Attempt {attempt_counter['n']} failed")
        return f"Succeeded on attempt {attempt_counter['n']}"

    retry_chain = RunnableLambda(sometimes_fails).with_retry(
        stop_after_attempt=3,
        wait_exponential_jitter=True,
    )

    attempt_counter["n"] = 0
    result = retry_chain.invoke("test")
    print(f"  重试后成功: {result}")

    # ============================================================
    # 5. Passthrough - 透传上下文
    # ============================================================
    print("\n[5] RunnablePassthrough - 上下文透传")

    chain_with_ctx = (
        RunnableLambda(lambda x: {"query": x, "intent": "file_op"})
        | RunnablePassthrough.assign(result=lambda x: f"processed: {x['query']}")
    )

    result = chain_with_ctx.invoke("分析目录结构")
    print(f"  输入: '分析目录结构'")
    print(f"  输出: {result}")


# ============================================================
# 主函数
# ============================================================

def main():
    print("=" * 60)
    print("Axis + LangChain LCEL Demo")
    print("=" * 60)

    # 演示 LCEL 高级特性
    demo_lcel_features()

    # 构建并运行 Axis LCEL Chain
    print("\n" + "=" * 60)
    print("Axis LCEL Chain - 完整执行")
    print("=" * 60)

    from core.skill.skill_registry import SkillRegistry

    registry = SkillRegistry()

    # 构建 chain
    chain = build_axis_lcel_chain(registry)

    # 测试查询
    test_queries = [
        "帮我分析 ./src 的代码结构",
        "搜索一下 AI 最新的新闻",
        "今天有什么会议吗",
    ]

    for query in test_queries:
        print(f"\n--- Query: {query} ---")
        try:
            result = chain.invoke(query, timeout=30)
            print(f"Result: {result[:200] if len(str(result)) > 200 else result}")
        except Exception as e:
            print(f"Error: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
