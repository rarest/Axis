"""
Skills Config Adapter - 让现有 Skills 适配新的 ConfigManager

将 ConfigManager 的配置适配到各个 Skill
"""

from config_manager import ConfigManager, get_config
import os


class SkillsConfigAdapter:
    """技能配置适配器"""
    
    def __init__(self, config: ConfigManager = None):
        self.config = config or get_config()
    
    # ==================== Intent Engine 配置 ====================
    
    def get_intent_engine_config(self) -> dict:
        """获取 Intent Engine 配置"""
        model = self.config.get_current_model_info()
        if model:
            return {
                "model": model.name,
                "provider": model.provider,
                "api_key": self.config.get_api_key(model.api_key_env) if model.api_key_env else "",
                "base_url": model.base_url,
                "max_tokens": model.max_tokens
            }
        
        # 默认配置
        return {
            "model": "MiniMax-M2.7",
            "provider": "minimax",
            "api_key": self.config.get_api_key("MINIMAX_API_KEY"),
            "base_url": "https://api.minimaxi.com/anthropic/v1",
            "max_tokens": 8192
        }
    
    # ==================== Web Search 配置 ====================
    
    def get_web_search_config(self) -> dict:
        """获取 Web Search 配置"""
        provider = self.config.get_current_search_provider()
        if provider and provider.enabled:
            return {
                "provider": provider.name,
                "api_key": self.config.get_api_key(provider.api_key_env) if provider.api_key_env else "",
                "base_url": provider.base_url,
                "display_name": provider.display_name,
                "supports_news": provider.supports_news,
                "supports_answers": provider.supports_answers
            }
        
        # 默认配置
        return {
            "provider": "tavily",
            "api_key": self.config.get_api_key("TAVILY_API_KEY"),
            "base_url": "https://api.tavily.com/search",
            "display_name": "Tavily",
            "supports_news": True,
            "supports_answers": True
        }
    
    # ==================== Image Generation 配置 ====================
    
    def get_image_generation_config(self) -> dict:
        """获取图片生成配置"""
        provider = self.config.get_current_image_provider()
        if provider and provider.enabled:
            return {
                "provider": provider.name,
                "api_key": self.config.get_api_key(provider.api_key_env) if provider.api_key_env else "",
                "base_url": provider.base_url,
                "model": provider.model,
                "display_name": provider.display_name,
                "default_size": provider.default_size,
                "supports_sizes": provider.supports_sizes
            }
        
        # 默认配置
        return {
            "provider": "minimax",
            "api_key": self.config.get_api_key("MINIMAX_API_KEY"),
            "base_url": "https://api.minimaxi.com/v1/image_generation",
            "model": "cybertron-lumina",
            "display_name": "MiniMax",
            "default_size": "1024x1024",
            "supports_sizes": ["1024x1024", "512x512"]
        }
    
    # ==================== Skill 配置 ====================
    
    def get_skill_setting(self, skill_name: str, key: str, default: any = None) -> any:
        """获取指定 skill 的配置项"""
        return self.config.get_skill_config(skill_name).get(key, default)


# 全局适配器实例
_adapter: SkillsConfigAdapter = None

def get_skills_adapter() -> SkillsConfigAdapter:
    """获取全局适配器实例"""
    global _adapter
    if _adapter is None:
        _adapter = SkillsConfigAdapter()
    return _adapter
