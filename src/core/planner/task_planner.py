"""
Task Planner - 任务规划器

将复杂意图拆解为可执行的多步骤计划。
使用 LLM 进行任务分解，支持多模态输入。
"""

import json
import os
import re
import urllib.request
from dataclasses import dataclass, field, asdict
from typing import Optional
from enum import Enum


class TaskStepStatus(Enum):
    """任务步骤状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class TaskStep:
    """任务步骤"""
    id: int                          # 步骤ID
    description: str                  # 步骤描述
    skill_name: str                  # 使用的技能
    input_params: dict               # 输入参数
    depends_on: list = field(default_factory=list)  # 依赖的前置步骤ID
    status: TaskStepStatus = TaskStepStatus.PENDING
    output: any = None               # 执行输出
    error: str = ""
    
    def can_run(self, completed_steps: set) -> bool:
        """检查是否可以执行（依赖都已完成）"""
        return all(dep_id in completed_steps for dep_id in self.depends_on)


@dataclass
class TaskPlan:
    """任务计划"""
    original_intent: str              # 原始用户意图
    steps: list[TaskStep]            # 步骤列表
    estimated_tokens: int = 0         # 预估Token消耗
    estimated_duration_ms: int = 0    # 预估执行时间
    parallel_groups: list = field(default_factory=list)  # 可并行的步骤分组
    
    def get_step(self, step_id: int) -> Optional[TaskStep]:
        """根据ID获取步骤"""
        for step in self.steps:
            if step.id == step_id:
                return step
        return None
    
    def get_ready_steps(self, completed: set) -> list:
        """获取所有可执行的步骤"""
        ready = []
        for step in self.steps:
            if step.status == TaskStepStatus.PENDING and step.can_run(completed):
                ready.append(step)
        return ready


# 意图类型到技能的映射（用于 fallback 和规则匹配）
INTENT_SKILL_MAPPING = {
    # 代码相关
    "code": "code_executor",
    "write_code": "code_executor",
    "编程": "code_executor",
    "写代码": "code_executor",
    
    # 搜索相关
    "search": "web_search",
    "搜索": "web_search",
    "查找": "web_search",
    
    # 文件相关
    "file": "file_ops",
    "save": "file_ops",
    "write_file": "file_ops",
    "创建文件": "file_ops",
    "保存到": "file_ops",
    
    # 记忆相关
    "memory": "memory",
    "remember": "memory",
    "记住": "memory",
    "记忆": "memory",
    
    # 日程相关
    "calendar": "calendar",
    "schedule": "calendar",
    "会议": "calendar",
    "日程": "calendar",
    
    # 邮件相关
    "email": "email",
    "邮件": "email",
    "发邮件": "email",
    
    # 视频相关
    "video": "video_generator",
    "视频": "video_generator",
    
    # 图片相关
    "image": "image_generator",
    "图片": "image_generator",
    "生成图片": "image_generator",
    
    # 语音相关
    "voice": "voice_synthesizer",
    "语音": "voice_synthesizer",
    "朗读": "voice_synthesizer",
    
    # 视觉相关
    "vision": "vision",
    "分析": "vision",
    "识别": "vision",
}


class TaskPlanner:
    """
    任务规划器
    
    使用 LLM 将复杂意图分解为多步骤计划。
    支持规则匹配作为 fallback 来处理边界情况。
    """
    
    PLANNER_PROMPT = """你是一个智能任务规划专家。用户会输入各种类型的请求（文字、代码、文件、多媒体等），你需要将其拆解为可执行的任务计划。

## 意图类型 → 技能映射

| 意图类型关键词 | 技能名称 | 使用场景 |
|-------------|---------|---------|
| 搜索、查找、论文、新闻 | web_search | 搜索网络信息 |
| 代码、编程、code、python、c++ | code_executor | 写代码、执行代码 |
| 保存、文件、创建文件、写入 | file_ops | 文件操作 |
| 记住、记忆、备忘 | memory | 记忆存储检索 |
| 会议、日程、安排 | calendar | 日程管理 |
| 邮件、发送邮件 | email | 邮件操作 |
| 视频、制作视频 | video_generator | 视频生成 |
| 图片、画图、生成图 | image_generator | 图片生成 |
| 语音、朗读、文字转语音 | voice_synthesizer | 语音合成 |
| 分析图片、识别、视觉 | vision | 图像视频分析 |

## 决策规则

**复合请求必须拆分成多个独立步骤！**

1. **代码相关**："写代码"、"code"、"python"、"c++"、"javascript"、"编程" → `code_executor`
2. **搜索相关**："搜索"、"查找"、"新闻"、"论文" → `web_search`
3. **记忆相关**："记住"、"记忆"、"备忘" → `memory`
4. **日程相关**："会议"、"日程"、"安排" → `calendar`
5. **邮件相关**："邮件"、"发送邮件" → `email`
6. **文件相关**："保存"、"创建文件"、"写入文件" → `file_ops`
7. **图片相关**："图片"、"画图" → `image_generator`
8. **视频相关**："视频"、"制作视频" → `video_generator`
9. **语音相关**："语音"、"朗读" → `voice_synthesizer`
10. **视觉相关**："分析图片"、"识别图像" → `vision`

## 复合请求拆分规则

**"搜索X并记住/保存"** → 拆成 2 步：
- 步骤0: `web_search` - 搜索X
- 步骤1: `memory` - 记住/保存搜索结果 → depends_on: [0]

**"搜索X并保存到文件"** → 拆成 2 步：
- 步骤0: `web_search` - 搜索X
- 步骤1: `file_ops` - 保存到文件 → depends_on: [0]

**"写代码并测试"** → 拆成 2 步：
- 步骤0: `code_executor` - 写代码
- 步骤1: `code_executor` - 测试代码 → depends_on: [0]

**"搜索+记忆"等复合操作** → 必须拆分，每个意图一个步骤！

## 并行执行规则

**可以并行的场景：**
- 多个独立的搜索请求（无依赖关系）
- 多个独立的代码执行
- 独立的记忆操作（无依赖关系）

**不可以并行的场景：**
- 步骤B需要步骤A的输出 → depends_on: [A]
- "搜索并保存"必须是串行

## 输出格式（严格JSON）

```json
{
  "steps": [
    {
      "description": "清晰的动作描述",
      "skill_name": "技能名（必须是上表的技能）",
      "input_params": {"参数名": "参数值"},
      "depends_on": []
    }
  ],
  "estimated_tokens": 500,
  "estimated_duration_ms": 5000
}
```

## 重要规则

- **skill_name 必须严格使用上表的技能名称**
- **代码请求绝对不能用 general**，必须用 `code_executor`
- **文件保存请求绝对不能用 general**，必须用 `file_ops`
- **复合请求必须拆分**，每个意图一个步骤
- depends_on 表示依赖关系：步骤B依赖步骤A的结果 → depends_on: [A]
- 每个步骤都必须指定 skill_name

只输出JSON，不要有其他任何文字。"""
    
    def __init__(self, model: str = "MiniMax-M2.7", provider: str = "minimax"):
        self.model = model
        self.provider = provider
        self.api_key = os.getenv(f"{provider.upper()}_API_KEY")
        
        if not self.api_key:
            raise ValueError(f"{provider.upper()}_API_KEY not set")
    
    def _match_intent_keywords(self, text: str) -> list:
        """
        根据关键词匹配所有意图类型
        返回所有匹配的技能名称列表
        """
        text_lower = text.lower()
        
        patterns = [
            # 代码相关
            (r'\b(code|编程|写代码|c\+\+|python|javascript|java|coding)\b', "code_executor"),
            # 文件相关
            (r'\b(保存|创建文件|写入文件|新建文件|文件)\b', "file_ops"),
            # 搜索相关
            (r'\b(搜索|查找|论文|新闻|search|google)\b', "web_search"),
            # 记忆相关
            (r'\b(记住|记忆|备忘|remember|recall)\b', "memory"),
            # 日程相关
            (r'\b(会议|日程|calendar|schedule|安排)\b', "calendar"),
            # 邮件相关
            (r'\b(邮件|email|发邮件|send.*mail)\b', "email"),
            # 视频相关
            (r'\b(视频|video|制作视频)\b', "video_generator"),
            # 图片相关
            (r'\b(图片|image|画图|生成图)\b', "image_generator"),
            # 语音相关
            (r'\b(语音|voice|朗读|text.*speech)\b', "voice_synthesizer"),
            # 视觉相关
            (r'\b(分析图片|识别|视觉|vision|image.*analysis)\b', "vision"),
        ]
        
        matched = []
        for pattern, skill in patterns:
            if re.search(pattern, text_lower):
                matched.append(skill)
        
        return matched
    
    def _is_simple_query(self, text: str) -> bool:
        """判断是否为简单单意图查询"""
        # 简单模式：只有一个技能且没有复合连接词
        matched = self._match_intent_keywords(text)
        if len(matched) != 1:
            return False
        
        # 有复合连接词的是复杂查询
        compound_keywords = ["和", "and", "然后", "and then", "再", "之后", "save", "remember", "记住", "保存", "并"]
        for kw in compound_keywords:
            if kw.lower() in text.lower():
                return False
        
        # 纯搜索查询是简单的
        if matched[0] == "web_search":
            return True
        
        return True
    
    def plan(self, user_intent: str, context: str = "") -> TaskPlan:
        """
        规划任务
        
        Args:
            user_intent: 用户的原始意图
            context: 相关的记忆上下文
            
        Returns:
            TaskPlan: 任务计划
        """
        # 检查是否为简单查询
        matched_skills = self._match_intent_keywords(user_intent)
        is_simple = self._is_simple_query(user_intent)
        
        # 简单查询且只有一个技能：直接用规则构建单步计划
        if is_simple and len(matched_skills) == 1:
            matched_skill = matched_skills[0]
            params = self._build_params_from_intent(user_intent, matched_skill)
            return TaskPlan(
                original_intent=user_intent,
                steps=[
                    TaskStep(
                        id=0,
                        description=f"处理请求: {user_intent}",
                        skill_name=matched_skill,
                        input_params=params
                    )
                ]
            )
        
        # 复杂查询（多技能或复合意图）：使用 LLM 规划
        prompt = f"{self.PLANNER_PROMPT}\n\n用户意图：{user_intent}"
        if context:
            prompt += f"\n\n相关上下文：\n{context}"
        
        try:
            response_text = self._call_llm(prompt)
            data = json.loads(response_text)
            
            steps = []
            for i, step_data in enumerate(data.get("steps", [])):
                skill_name = step_data.get("skill_name", "general")
                
                # 如果 LLM 返回 general 但我们能匹配到关键词，用匹配结果
                if skill_name == "general" and i == 0 and matched_skills:
                    skill_name = matched_skills[0]
                
                step = TaskStep(
                    id=i,
                    description=step_data.get("description", ""),
                    skill_name=skill_name,
                    input_params=step_data.get("input_params", {}),
                    depends_on=step_data.get("depends_on", [])
                )
                steps.append(step)
            
            return TaskPlan(
                original_intent=user_intent,
                steps=steps,
                estimated_tokens=data.get("estimated_tokens", 0),
                estimated_duration_ms=data.get("estimated_duration_ms", 0),
                parallel_groups=data.get("parallel_groups", [])
            )
            
        except Exception as e:
            # 如果规划失败，尝试最后的规则匹配
            if matched_skills:
                matched = matched_skills[0]
                params = self._build_params_from_intent(user_intent, matched)
                return TaskPlan(
                    original_intent=user_intent,
                    steps=[
                        TaskStep(
                            id=0,
                            description=f"处理请求: {user_intent}",
                            skill_name=matched,
                            input_params=params
                        )
                    ]
                )
            
            # 完全无法规划，返回失败
            return TaskPlan(
                original_intent=user_intent,
                steps=[
                    TaskStep(
                        id=0,
                        description=f"无法处理的请求: {user_intent}",
                        skill_name="general",
                        input_params={"intent": user_intent, "error": str(e)}
                    )
                ]
            )
    
    def _build_params_from_intent(self, intent: str, skill_name: str) -> dict:
        """根据意图和技能类型构建参数"""
        params = {}
        intent_lower = intent.lower()
        
        if skill_name == "code_executor":
            # 尝试提取编程语言
            if "c++" in intent_lower:
                params["language"] = "cpp"
            elif "python" in intent_lower:
                params["language"] = "python"
            elif "javascript" in intent_lower or "js" in intent_lower:
                params["language"] = "javascript"
            else:
                params["language"] = "python"  # 默认
            params["code"] = ""  # 需要LLM生成
        
        elif skill_name == "web_search":
            # 提取搜索词
            for kw in ["搜索", "查找", "关于"]:
                if kw in intent:
                    idx = intent.index(kw)
                    query = intent[idx + len(kw):].strip()
                    query = query.replace("关于", "").replace("搜索", "").replace("查找", "").strip()
                    if query:
                        params["query"] = query
                        break
            if "query" not in params:
                params["query"] = intent
        
        elif skill_name == "file_ops":
            # 尝试提取文件路径
            for kw in ["保存到", "保存为", "创建文件"]:
                if kw in intent:
                    idx = intent.index(kw)
                    path = intent[idx + len(kw):].strip()
                    if path:
                        params["path"] = path
                        params["operation"] = "write"
                        break
            if "path" not in params:
                params["operation"] = "write"
        
        elif skill_name == "memory":
            params["operation"] = "add"
            params["content"] = intent
        
        elif skill_name in ("general", "general_conversation"):
            # General conversation - pass the original message
            params["message"] = intent
        
        return params
    
    def _call_llm(self, prompt: str) -> str:
        """调用 LLM"""
        if self.provider == "minimax":
            return self._call_minimax(prompt)
        elif self.provider == "openai":
            return self._call_openai(prompt)
        else:
            raise NotImplementedError(f"Provider {self.provider} not supported")
    
    def _call_minimax(self, prompt: str) -> str:
        """调用 MiniMax API"""
        url = "https://api.minimaxi.com/anthropic/v1/messages"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "max_tokens": 1000
        }
        
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "anthropic-version": "2023-06-01"
            },
            method="POST"
        )
        
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
        
        # 提取文本内容
        for item in result.get("content", []):
            if item.get("type") == "text":
                text = item.get("text", "").strip()
                # 去除代码块
                if text.startswith("```"):
                    lines = text.split("\n")
                    text = "\n".join(lines[1:-1]).strip()
                return text
        
        raise ValueError("No text in MiniMax response")
    
    def _call_openai(self, prompt: str) -> str:
        """调用 OpenAI API"""
        from openai import OpenAI
        
        client = OpenAI(api_key=self.api_key)
        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=1000
        )
        
        return response.choices[0].message.content
    
    async def execute_plan(
        self, 
        plan: TaskPlan, 
        skill_registry,
        memory_store
    ) -> dict:
        """
        执行计划（支持并行执行）
        
        策略：
        1. 按依赖关系分层
        2. 每层内可并行的步骤同时执行
        3. 层间按依赖顺序执行
        
        Args:
            plan: 任务计划
            skill_registry: 技能注册表
            memory_store: 记忆存储
            
        Returns:
            dict: 执行结果
        """
        import asyncio
        
        completed = set()
        results = []
        step_outputs: dict = {}  # step_id -> output，供后续步骤使用
        
        # 如果只有一个通用步骤，将其映射到 general_conversation
        if len(plan.steps) == 1 and plan.steps[0].skill_name == "general":
            plan.steps[0].skill_name = "general_conversation"
            # 确保有 message 参数（general conversation skill 需要）
            if "message" not in plan.steps[0].input_params:
                plan.steps[0].input_params["message"] = plan.original_intent
            # Fall through to execute it with general_conversation skill
        
        async def execute_single_step(step: TaskStep) -> dict:
            """执行单个步骤"""
            try:
                skill = skill_registry.get(step.skill_name)
                if not skill:
                    return {
                        "id": step.id,
                        "description": step.description,
                        "skill": step.skill_name,
                        "success": False,
                        "error": f"Skill '{step.skill_name}' not found"
                    }
                
                # 注入前置步骤的输出（如果 input_params 中有引用）
                params = self._inject_step_outputs(step.input_params, step_outputs)
                
                result = await skill_registry.execute(
                    step.skill_name,
                    params,
                    memory_store
                )
                
                return {
                    "id": step.id,
                    "description": step.description,
                    "skill": step.skill_name,
                    "success": result.success,
                    "output": result.output if result.success else None,
                    "error": result.error if not result.success else "",
                    "execution_time_ms": result.execution_time_ms
                }
            except Exception as e:
                return {
                    "id": step.id,
                    "description": step.description,
                    "skill": step.skill_name,
                    "success": False,
                    "error": str(e)
                }
        
        # 按层执行：每层代表一组没有依赖关系（或依赖都已满足）的步骤
        remaining = set(range(len(plan.steps)))
        layer_results = []  # 按执行顺序记录所有步骤结果
        
        while remaining:
            # 找出所有依赖都已完成的步骤（当前层）
            current_layer = []
            for step_id in remaining:
                step = plan.steps[step_id]
                if all(dep in completed for dep in step.depends_on):
                    current_layer.append(step)
            
            if not current_layer:
                # 有循环依赖或步骤卡住
                break
            
            # 这一层的所有步骤并行执行
            tasks = [execute_single_step(step) for step in current_layer]
            layer_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 处理结果
            for i, result in enumerate(layer_results):
                step = current_layer[i]
                
                if isinstance(result, Exception):
                    result = {
                        "id": step.id,
                        "description": step.description,
                        "skill": step.skill_name,
                        "success": False,
                        "error": str(result)
                    }
                
                # 更新步骤状态
                if result.get("success"):
                    step.status = TaskStepStatus.COMPLETED
                    step.output = result.get("output")
                    completed.add(step.id)
                    step_outputs[step.id] = result.get("output")
                else:
                    step.status = TaskStepStatus.FAILED
                    step.error = result.get("error", "Unknown error")
                    completed.add(step.id)  # 也标记为完成（但失败）
                    step_outputs[step.id] = None
                
                results.append(result)
            
            # 从 remaining 中移除已处理的
            remaining -= set(step.id for step in current_layer)
        
        return {
            "success": all(r.get("success", False) for r in results),
            "completed": sum(1 for r in results if r.get("success")),
            "failed": sum(1 for r in results if not r.get("success")),
            "total": len(plan.steps),
            "steps": results
        }
    
    def _inject_step_outputs(self, input_params: dict, step_outputs: dict) -> dict:
        """
        将前置步骤的输出注入到当前步骤的参数中
        
        支持用 $step_0.output 引用前置步骤的输出
        """
        import json
        
        params = {}
        for key, value in input_params.items():
            if isinstance(value, str) and value.startswith("$step_") and ".output" in value:
                # 引用了前置步骤的输出
                try:
                    step_ref = value.split(".output")[0]  # e.g. "$step_0"
                    step_id = int(step_ref.replace("$step_", ""))
                    params[key] = step_outputs.get(step_id)
                except (ValueError, IndexError):
                    params[key] = value
            else:
                params[key] = value
        
        return params
