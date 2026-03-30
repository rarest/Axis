"""
Skills Package - Axis 技能包

自动发现并加载 skills/ 目录下的所有技能。

用法：
    from skills import load_all_skills
    from core.skill.skill_registry import SkillRegistry
    
    registry = SkillRegistry()
    load_all_skills(registry)  # 自动发现并注册所有 skill
"""

import os
import sys
import glob
import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.skill.skill_registry import SkillRegistry

# Skills 目录路径
SKILLS_DIR = os.path.dirname(os.path.abspath(__file__))


def get_skill_modules() -> list:
    """
    从 skills/ 目录动态发现所有 skill 模块。
    
    Returns:
        List of imported module objects
    """
    skills_dir = SKILLS_DIR
    modules = []
    
    # 确保 src.core.skill.skill_registry 先被加载（作为 canonical 模块）
    # 这可以防止 core.skill.skill_registry 和 src.core.skill.skill_registry
    # 被当作不同的模块
    try:
        import src.core.skill.skill_registry as canonical_module
        # 将 core.skill.skill_registry alias 到 canonical module
        if 'core.skill.skill_registry' not in sys.modules:
            sys.modules['core.skill.skill_registry'] = canonical_module
        elif sys.modules['core.skill.skill_registry'] is not canonical_module:
            sys.modules['core.skill.skill_registry'] = canonical_module
    except ImportError:
        pass  # 可能在某些环境下 src 不在 sys.path
    
    # 遍历 skills/ 目录下的所有 .py 文件
    for filepath in glob.glob(os.path.join(skills_dir, "*.py")):
        basename = os.path.basename(filepath)
        
        # 跳过 __init__.py 和 base.py
        if basename in ("__init__.py", "base.py"):
            continue
        
        # 从文件名构造模块名
        module_name = basename[:-3]  # 去掉 .py
        
        # 将父目录加入 sys.path（以便用 skills.xxx 方式导入）
        skills_pkg_dir = os.path.dirname(skills_dir)
        if skills_pkg_dir not in sys.path:
            sys.path.insert(0, skills_pkg_dir)
        
        # 导入模块
        try:
            full_name = f"skills.{module_name}"
            if full_name in sys.modules:
                mod = sys.modules[full_name]
            else:
                mod = importlib.import_module(full_name)
            modules.append(mod)
        except Exception as e:
            print(f"[Skills] Failed to import {module_name}: {e}")
    
    return modules


def load_all_skills(registry: "SkillRegistry") -> list:
    """
    自动发现并注册所有技能。
    
    每个 skill 模块必须提供 `register(registry)` 函数。
    
    Args:
        registry: SkillRegistry 实例
        
    Returns:
        注册成功的 skill 名称列表
    """
    registered = []
    
    for mod in get_skill_modules():
        try:
            # 每个 skill 模块必须有 register(registry) 函数
            if hasattr(mod, "register") and callable(mod.register):
                mod.register(registry)
                # 尝试获取 SKILL_NAME，否则用模块名
                skill_name = getattr(mod, "SKILL_NAME", mod.__name__.split(".")[-1])
                registered.append(skill_name)
                print(f"[Skills] Loaded: {skill_name}")
            else:
                mod_name = mod.__name__.split(".")[-1]
                print(f"[Skills] Skipped (no register function): {mod_name}")
        except Exception as e:
            skill_name = getattr(mod, "SKILL_NAME", mod.__name__.split(".")[-1])
            print(f"[Skills] Failed to load {skill_name}: {e}")
    
    return registered


# 快捷导入
from .base import BaseSkill, SkillDefinition

__all__ = [
    "BaseSkill",
    "SkillDefinition",
    "load_all_skills",
    "get_skill_modules",
]
