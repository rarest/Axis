"""
Skill Registry - 技能注册与运行时

管理所有可用的 Skill（工具），支持注册、发现、调用。
"""

import json
import os
import sys
import asyncio
from dataclasses import dataclass, field, asdict
from typing import Optional, Callable, Any, Dict
from enum import Enum


class SkillStatus(Enum):
    """技能状态"""
    ACTIVE = "active"
    DISABLED = "disabled"
    ERROR = "error"


@dataclass
class Skill:
    """技能定义"""
    name: str                          # 技能名称
    description: str                    # 技能描述
    category: str                      # 类别：search, calendar, code, file, etc.
    input_schema: dict                 # 输入参数 JSON Schema
    output_schema: dict                # 输出结果 JSON Schema
    capabilities: list[str]             # 能力列表（用于匹配）
    handler: Callable = field(default=None)  # 处理函数
    status: SkillStatus = SkillStatus.ACTIVE
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        if self.handler and callable(self.handler):
            d["handler"] = f"<callable: {self.handler.__name__}>"
        return d


@dataclass
class SkillResult:
    """技能执行结果"""
    success: bool
    output: Any = None
    error: str = ""
    execution_time_ms: float = 0.0
    metadata: dict = field(default_factory=dict)


class SkillRegistry:
    """
    技能注册表
    
    管理所有注册的技能，提供查找和执行能力。
    支持通过 SkillsConfigAdapter 注入统一配置。
    """
    
    def __init__(self, config_adapter=None):
        """
        初始化技能注册表
        
        Args:
            config_adapter: SkillsConfigAdapter 实例，用于获取各技能的配置
                           如果为 None，则各技能使用自己默认的 env var 读取方式
        """
        self._skills: Dict[str, Skill] = {}
        self._capability_index: Dict[str, list[str]] = {}
        self._config_adapter = config_adapter
        
        # 自动加载 skills/ 目录下的所有技能
        self._load_skills_from_directory()
    
    def _load_skills_from_directory(self):
        """从 skills/ 目录自动加载所有技能"""
        try:
            # 尝试从 Axis 根目录加载
            axis_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
            skills_dir = os.path.join(axis_root, "skills")
            
            if not os.path.exists(skills_dir):
                # 回退：使用相对路径
                skills_dir = os.path.join(os.getcwd(), "skills")
            
            if os.path.exists(skills_dir):
                # 将 Axis 根目录加入 sys.path 以便导入 skills 模块
                if axis_root not in sys.path:
                    sys.path.insert(0, axis_root)
                
                from skills import load_all_skills
                loaded = load_all_skills(self)
                print(f"[SkillRegistry] Auto-loaded {len(loaded)} skills from {skills_dir}")
            else:
                # 目录不存在时，注册内置技能作为回退
                print(f"[SkillRegistry] Skills dir not found: {skills_dir}, using built-in skills")
                self._register_builtin_skills()
        except Exception as e:
            print(f"[SkillRegistry] Failed to auto-load skills: {e}, using built-in skills")
            self._register_builtin_skills()
    
    def _register_builtin_skills(self):
        """注册内置技能"""
        
        # 获取配置适配器（用于注入统一配置）
        adapter = self._config_adapter
        if adapter is None:
            # 延迟导入，避免循环依赖
            try:
                from .skills_config_adapter import get_skills_adapter
                adapter = get_skills_adapter()
            except Exception:
                adapter = None
        
        # Web Search Skill - 使用配置适配器
        from .web_search_skill import WebSearchSkill
        if adapter:
            web_cfg = adapter.get_web_search_config()
            web_search_instance = WebSearchSkill(
                api_key=web_cfg.get("api_key"),
                base_url=web_cfg.get("base_url")
            )
        else:
            web_search_instance = WebSearchSkill()
        
        self.register(Skill(
            name="web_search",
            description="搜索网络获取最新信息、新闻、研究成果等",
            category="search",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                    "max_results": {"type": "integer", "default": 5},
                    "search_depth": {"type": "string", "enum": ["basic", "advanced"]},
                    "include_answer": {"type": "boolean", "default": True}
                },
                "required": ["query"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "answer": {"type": "string"},
                    "results": {"type": "array"}
                }
            },
            capabilities=["search", "web_search", "news", "information", "research"],
            handler=web_search_instance.execute
        ))
        
        # Code Executor Skill - 真实实现
        from .code_executor_skill import CodeExecutorSkill
        code_executor_instance = CodeExecutorSkill()
        
        self.register(Skill(
            name="code_executor",
            description="执行 Python 或 JavaScript 代码",
            category="code",
            input_schema={
                "type": "object",
                "properties": {
                    "language": {"type": "string", "enum": ["python", "javascript"]},
                    "code": {"type": "string"},
                    "timeout": {"type": "integer", "default": 30}
                },
                "required": ["language", "code"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "output": {"type": "string"},
                    "error": {"type": "string"},
                    "execution_time_ms": {"type": "number"}
                }
            },
            capabilities=["code", "execute", "python", "javascript", "run"],
            handler=code_executor_instance.execute
        ))
        
        # Memory Skill - 由外部注入
        self.register(Skill(
            name="memory",
            description="存储和检索用户的重要记忆信息",
            category="memory",
            input_schema={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["add", "search", "get", "update", "delete"]},
                    "content": {"type": "string"},
                    "category": {"type": "string", "enum": ["personal", "project", "knowledge"]},
                    "query": {"type": "string"},
                    "id": {"type": "string"}
                },
                "required": ["operation"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "entries": {"type": "array"},
                    "entry": {"type": "object"}
                }
            },
            capabilities=["remember", "store", "recall", "memory", "记住", "记忆"],
            handler=None  # 由外部注入
        ))
        
        # File Operations Skill
        self.register(Skill(
            name="file_ops",
            description="读取、写入、搜索文件",
            category="file",
            input_schema={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["read", "write", "search", "list"]},
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "pattern": {"type": "string"}
                },
                "required": ["operation", "path"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "content": {"type": "string"},
                    "files": {"type": "array"}
                }
            },
            capabilities=["file", "read", "write", "search", "文件"],
            handler=self._handle_file_ops
        ))
        
        # Calendar Skill
        from .calendar_skill import CalendarSkill
        calendar_instance = CalendarSkill()
        
        self.register(Skill(
            name="calendar",
            description="管理日程安排、创建会议、设置提醒",
            category="productivity",
            input_schema={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["create", "list", "update", "delete", "search"]},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "start_time": {"type": "string"},
                    "end_time": {"type": "string"},
                    "attendees": {"type": "array"},
                    "event_id": {"type": "string"},
                    "date": {"type": "string"},
                    "query": {"type": "string"}
                },
                "required": ["operation"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "events": {"type": "array"},
                    "event": {"type": "object"},
                    "message": {"type": "string"}
                }
            },
            capabilities=["calendar", "schedule", "meeting", "event", "日程", "会议"],
            handler=calendar_instance.execute
        ))
        
        # Email Skill
        from .email_skill import EmailSkill
        email_instance = EmailSkill()
        
        self.register(Skill(
            name="email",
            description="发送、读取、搜索邮件",
            category="communication",
            input_schema={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["send", "read", "list", "search", "mark_read", "count_unread"]},
                    "to": {"type": "array"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                    "email_id": {"type": "string"},
                    "query": {"type": "string"},
                    "label": {"type": "string"},
                    "folder": {"type": "string"},
                    "unread_only": {"type": "boolean"}
                },
                "required": ["operation"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "emails": {"type": "array"},
                    "email": {"type": "object"},
                    "message": {"type": "string"}
                }
            },
            capabilities=["email", "mail", "send", "receive", "邮件", "发送"],
            handler=email_instance.execute
        ))
        
        # Video Generator Skill
        from .multimodal_skills import VideoGeneratorSkill
        video_instance = VideoGeneratorSkill()
        
        self.register(Skill(
            name="video_generator",
            description="根据描述生成视频",
            category="multimodal",
            input_schema={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "视频描述"},
                    "duration": {"type": "integer", "default": 5},
                    "fps": {"type": "integer", "default": 30}
                },
                "required": ["prompt"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "video_url": {"type": "string"},
                    "message": {"type": "string"}
                }
            },
            capabilities=["video", "视频", "生成视频", "制作视频"],
            handler=video_instance.execute
        ))
        
        # Image Generator Skill - 使用配置适配器
        from .multimodal_skills import ImageGeneratorSkill
        if adapter:
            img_cfg = adapter.get_image_generation_config()
            image_instance = ImageGeneratorSkill(
                api_key=img_cfg.get("api_key"),
                base_url=img_cfg.get("base_url"),
                model=img_cfg.get("model", "cybertron-lumina")
            )
        else:
            image_instance = ImageGeneratorSkill()
        
        self.register(Skill(
            name="image_generator",
            description="根据描述生成图片",
            category="multimodal",
            input_schema={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "图片描述"},
                    "size": {"type": "string", "default": "1024x1024"},
                    "style": {"type": "string", "default": "natural"}
                },
                "required": ["prompt"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "image_url": {"type": "string"},
                    "message": {"type": "string"}
                }
            },
            capabilities=["image", "图片", "生成图片", "画图"],
            handler=image_instance.execute
        ))
        
        # Voice Synthesizer Skill
        from .multimodal_skills import VoiceSynthesizerSkill
        voice_instance = VoiceSynthesizerSkill()
        
        self.register(Skill(
            name="voice_synthesizer",
            description="将文字转换为语音",
            category="multimodal",
            input_schema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "要转换的文字"},
                    "voice": {"type": "string", "default": "default"},
                    "speed": {"type": "number", "default": 1.0}
                },
                "required": ["text"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "audio_url": {"type": "string"},
                    "message": {"type": "string"}
                }
            },
            capabilities=["voice", "语音", "朗读", "文字转语音", "TTS"],
            handler=voice_instance.execute
        ))
        
        # Vision Skill
        from .multimodal_skills import VisionSkill
        vision_instance = VisionSkill()
        
        self.register(Skill(
            name="vision",
            description="分析图片或视频内容",
            category="multimodal",
            input_schema={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["analyze", "describe", "detect_objects", "ocr"]},
                    "image_url": {"type": "string"},
                    "prompt": {"type": "string"}
                },
                "required": ["operation"]
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "description": {"type": "string"},
                    "objects": {"type": "array"},
                    "message": {"type": "string"}
                }
            },
            capabilities=["vision", "分析图片", "图像识别", "OCR", "目标检测"],
            handler=vision_instance.execute
        ))
        
        # Model Manager Skill
        from .model_manager_skill import ModelManagerSkill
        model_manager_instance = ModelManagerSkill()
        
        self.register(Skill(
            name="model_manager",
            description="管理AI大模型：切换模型、配置API Key、测试连接",
            category="system",
            input_schema={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["list", "switch", "info", "test", "add", "remove", "update_key", "check_local", "cost"]},
                    "model_name": {"type": "string"},
                    "provider": {"type": "string"},
                    "api_key": {"type": "string"},
                    "base_url": {"type": "string"},
                    "is_local": {"type": "boolean"},
                    "local_endpoint": {"type": "string"},
                    "input_tokens": {"type": "integer"},
                    "output_tokens": {"type": "integer"}
                }
            },
            output_schema={
                "type": "object",
                "properties": {
                    "success": {"type": "boolean"},
                    "message": {"type": "string"},
                    "models": {"type": "array"}
                }
            },
            capabilities=["model_manager", "切换模型", "查看模型", "管理大模型", "模型配置"],
            handler=model_manager_instance.execute
        ))
    
    def register(self, skill: Skill):
        """注册技能"""
        self._skills[skill.name] = skill
        
        # 更新能力索引
        for cap in skill.capabilities:
            cap_lower = cap.lower()
            if cap_lower not in self._capability_index:
                self._capability_index[cap_lower] = []
            if skill.name not in self._capability_index[cap_lower]:
                self._capability_index[cap_lower].append(skill.name)
    
    def get(self, name: str) -> Optional[Skill]:
        """获取技能"""
        return self._skills.get(name)
    
    def find_by_capability(self, capability: str) -> list[Skill]:
        """根据能力查找技能"""
        cap_lower = capability.lower()
        skill_names = self._capability_index.get(cap_lower, [])
        return [self._skills[name] for name in skill_names if name in self._skills]
    
    def find_by_intent(self, intent_type: str, action: str) -> Optional[Skill]:
        """
        根据意图类型和动作查找合适的技能
        """
        # 意图类型到技能的映射（支持通配符*）
        intent_to_skill = {
            ("search", "*"): "web_search",
            ("code", "*"): "code_executor",
            ("file_op", "*"): "file_ops",
            ("schedule", "*"): "calendar",
            ("video", "*"): "video_generator",
            ("image", "*"): "image_generator",
            ("voice", "*"): "voice_synthesizer",
            ("vision", "*"): "vision",
            ("general", "*"): None
        }
        
        # 先精确匹配
        skill_name = intent_to_skill.get((intent_type, action))
        if skill_name:
            return self._skills.get(skill_name)
        
        # 再模糊匹配（action为*的情况）
        skill_name = intent_to_skill.get((intent_type, "*"))
        if skill_name:
            return self._skills.get(skill_name)
        
        # 最后尝试用intent_type本身作为skill_name
        return self._skills.get(intent_type)
    
    def list_all(self) -> list[Skill]:
        """列出所有技能"""
        return list(self._skills.values())
    
    def list_active(self) -> list[Skill]:
        """列出所有活跃技能"""
        return [s for s in self._skills.values() if s.status == SkillStatus.ACTIVE]
    
    async def execute(
        self, 
        name: str, 
        params: dict, 
        memory_store=None
    ) -> SkillResult:
        """
        执行技能
        
        Args:
            name: 技能名称
            params: 输入参数
            memory_store: 记忆存储引用（供 memory skill 使用）
            
        Returns:
            SkillResult: 执行结果
        """
        import time
        start = time.time()
        
        skill = self._skills.get(name)
        if not skill:
            return SkillResult(
                success=False,
                error=f"Skill '{name}' not found"
            )
        
        if skill.status != SkillStatus.ACTIVE:
            return SkillResult(
                success=False,
                error=f"Skill '{name}' is {skill.status.value}"
            )
        
        try:
            # 处理特殊 skill
            if name == "memory" and memory_store:
                result = await self._execute_memory_skill(params, memory_store)
            elif skill.handler:
                result = await self._execute_handler(skill, params)
            else:
                result = {"error": "No handler for this skill"}
                return SkillResult(
                    success=False,
                    output=result,
                    error="No handler"
                )
            
            return SkillResult(
                success=True,
                output=result,
                execution_time_ms=(time.time() - start) * 1000
            )
        except Exception as e:
            return SkillResult(
                success=False,
                error=str(e),
                execution_time_ms=(time.time() - start) * 1000
            )
    
    async def _execute_handler(self, skill: Skill, params: dict) -> Any:
        """执行技能处理函数"""
        handler = skill.handler
        if asyncio.iscoroutinefunction(handler):
            return await handler(params)
        else:
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, lambda: handler(params))
    
    async def _execute_memory_skill(self, params: dict, memory_store) -> Any:
        """执行记忆技能"""
        operation = params.get("operation")
        
        if operation == "add":
            entry = memory_store.add(
                content=params.get("content", ""),
                category=params.get("category", "personal"),
                tags=params.get("tags", [])
            )
            return {"success": True, "entry": entry.to_dict() if hasattr(entry, 'to_dict') else entry}
        
        elif operation == "search":
            results = memory_store.search(
                query=params.get("query", ""),
                category=params.get("category"),
                limit=params.get("limit", 5)
            )
            return {
                "success": True, 
                "entries": [e.to_dict() if hasattr(e, 'to_dict') else e for e in results]
            }
        
        elif operation == "get":
            entry = memory_store.get(params.get("id", ""))
            return {
                "success": True, 
                "entry": entry.to_dict() if (entry and hasattr(entry, 'to_dict')) else entry
            }
        
        elif operation == "update":
            entry = memory_store.update(params.get("id", ""), params.get("content", ""))
            return {
                "success": True, 
                "entry": entry.to_dict() if (entry and hasattr(entry, 'to_dict')) else entry
            }
        
        elif operation == "delete":
            success = memory_store.delete(params.get("id", ""))
            return {"success": success}
        
        return {"error": f"Unknown operation: {operation}"}
    
    def _handle_file_ops(self, params: dict) -> dict:
        """
        内置文件操作处理
        """
        import os
        
        operation = params.get("operation", "read")
        path = params.get("path", "")
        
        if operation == "read":
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        return {"success": True, "content": f.read()}
                except Exception as e:
                    return {"success": False, "error": str(e)}
            return {"success": False, "error": "File not found"}
        
        elif operation == "write":
            try:
                os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(params.get("content", ""))
                return {"success": True}
            except Exception as e:
                return {"success": False, "error": str(e)}
        
        elif operation == "list":
            if os.path.exists(path) and os.path.isdir(path):
                files = os.listdir(path)
                return {"success": True, "files": files}
            return {"success": False, "error": "Directory not found"}
        
        return {"success": False, "error": "Unknown operation"}
