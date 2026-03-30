"""
Skills Base - 技能基类定义

所有 Skill 必须继承 BaseSkill 并实现 register 类方法。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Any, Optional


@dataclass
class SkillDefinition:
    """技能定义元数据"""
    name: str                          # 唯一名称
    description: str                   # 简短描述
    category: str                       # 类别
    input_schema: dict                  # JSON Schema
    output_schema: dict                 # JSON Schema
    capabilities: list[str]             # 能力关键词（用于匹配）
    handler: Callable = field(default=None)  # 执行函数


class BaseSkill(ABC):
    """
    技能基类
    
    所有 Skill 必须：
    1. 继承 BaseSkill
    2. 实现 execute(self, params: dict) -> dict 方法
    3. 提供 register(cls, registry) 类方法，用于将技能注册到注册表
    """
    
    # 类属性（子类必须覆盖）
    name: str = ""
    description: str = ""
    category: str = ""
    capabilities: list[str] = []
    input_schema: dict = {}
    output_schema: dict = {}
    
    def execute(self, params: dict) -> dict:
        """
        执行技能
        
        Args:
            params: 技能输入参数（由 Intent Engine 解析后传入）
            
        Returns:
            dict: 技能执行结果
                - success: bool
                - output: Any（可选）
                - error: str（可选）
        """
        raise NotImplementedError
    
    @classmethod
    def get_definition(cls) -> SkillDefinition:
        """获取技能定义元数据"""
        return SkillDefinition(
            name=cls.name,
            description=cls.description,
            category=cls.category,
            input_schema=cls.input_schema,
            output_schema=cls.output_schema,
            capabilities=cls.capabilities,
        )
    
    @classmethod
    @abstractmethod
    def register(cls, registry):
        """
        将技能注册到 SkillRegistry
        
        Args:
            registry: SkillRegistry 实例
        """
        raise NotImplementedError
