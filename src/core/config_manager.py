"""
Config Manager - 统一配置管理

从 config.json 加载所有配置，提供统一的配置访问接口。
支持热更新配置（重新加载）。
"""

import os
import json
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any
from pathlib import Path


@dataclass
class ModelInfo:
    """模型信息"""
    name: str
    display_name: str
    provider: str
    max_tokens: int
    supports_vision: bool
    supports_function_call: bool
    cost_per_1k_input: float
    cost_per_1k_output: float
    free: bool = False
    api_key_env: str = ""
    base_url: str = ""
    local_endpoint: str = ""
    enabled: bool = True
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass  
class SearchProviderInfo:
    """搜索提供商信息"""
    name: str
    enabled: bool
    api_key_env: str
    base_url: str
    display_name: str
    supports_news: bool
    supports_images: bool
    supports_answers: bool
    rate_limit: str
    free: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ImageProviderInfo:
    """图片生成提供商信息"""
    name: str
    enabled: bool
    api_key_env: str
    base_url: str
    display_name: str
    model: str
    default_size: str
    supports_sizes: List[str]
    free: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)


class ConfigManager:
    """
    统一配置管理器
    
    从 config.json 加载所有配置
    提供类型安全的配置访问
    """
    
    _instance: Optional["ConfigManager"] = None
    
    def __init__(self, config_path: str = "./config.json"):
        self.config_path = config_path
        self._config: Dict[str, Any] = {}
        self._loaded = False
        
        # Singleton
        ConfigManager._instance = self
        
        self.load()
    
    @classmethod
    def get_instance(cls) -> "ConfigManager":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def load(self, config_path: Optional[str] = None) -> bool:
        """加载配置文件"""
        path = config_path or self.config_path
        
        # 支持相对路径
        if not os.path.isabs(path):
            # 相对于项目根目录
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            path = os.path.join(project_root, path)
        
        if not os.path.exists(path):
            print(f"[ConfigManager] Config file not found: {path}")
            return False
        
        try:
            with open(path, "r", encoding="utf-8") as f:
                self._config = json.load(f)
            self._loaded = True
            print(f"[ConfigManager] Config loaded from: {path}")
            return True
        except Exception as e:
            print(f"[ConfigManager] Failed to load config: {e}")
            return False
    
    def reload(self) -> bool:
        """重新加载配置"""
        return self.load()
    
    @property
    def app(self) -> Dict[str, Any]:
        """获取应用配置"""
        return self._config.get("app", {})
    
    @property
    def current_model(self) -> str:
        """获取当前模型名称"""
        return self._config.get("models", {}).get("current", "MiniMax-M2.7")
    
    def get_api_key(self, env_name: str) -> str:
        """从环境变量获取 API Key"""
        return os.getenv(env_name, "")
    
    # ==================== 模型管理 ====================
    
    def get_all_models(self) -> List[ModelInfo]:
        """获取所有已配置的模型"""
        models = []
        providers = self._config.get("models", {}).get("providers", {})
        
        for provider_name, provider_config in providers.items():
            if not provider_config.get("enabled", False):
                continue
            
            api_key_env = provider_config.get("api_key_env", "")
            base_url = provider_config.get("base_url", "")
            
            for model_name, model_config in provider_config.get("models", {}).items():
                if not model_config.get("enabled", True):
                    continue
                
                models.append(ModelInfo(
                    name=model_name,
                    display_name=model_config.get("display_name", model_name),
                    provider=provider_name,
                    max_tokens=model_config.get("max_tokens", 4096),
                    supports_vision=model_config.get("supports_vision", False),
                    supports_function_call=model_config.get("supports_function_call", False),
                    cost_per_1k_input=model_config.get("cost_per_1k_input", 0),
                    cost_per_1k_output=model_config.get("cost_per_1k_output", 0),
                    free=model_config.get("free", False),
                    api_key_env=api_key_env,
                    base_url=base_url,
                    local_endpoint=model_config.get("local_endpoint", ""),
                    enabled=model_config.get("enabled", True),
                    extra=model_config
                ))
        
        return models
    
    def get_model(self, name: str) -> Optional[ModelInfo]:
        """获取指定模型信息"""
        providers = self._config.get("models", {}).get("providers", {})
        
        for provider_name, provider_config in providers.items():
            if not provider_config.get("enabled", False):
                continue
            
            api_key_env = provider_config.get("api_key_env", "")
            base_url = provider_config.get("base_url", "")
            
            if model_name in provider_config.get("models", {}):
                model_config = provider_config["models"][model_name]
                return ModelInfo(
                    name=model_name,
                    display_name=model_config.get("display_name", model_name),
                    provider=provider_name,
                    max_tokens=model_config.get("max_tokens", 4096),
                    supports_vision=model_config.get("supports_vision", False),
                    supports_function_call=model_config.get("supports_function_call", False),
                    cost_per_1k_input=model_config.get("cost_per_1k_input", 0),
                    cost_per_1k_output=model_config.get("cost_per_1k_output", 0),
                    free=model_config.get("free", False),
                    api_key_env=api_key_env,
                    base_url=base_url,
                    local_endpoint=model_config.get("local_endpoint", ""),
                    extra=model_config
                )
        
        return None
    
    def get_current_model_info(self) -> Optional[ModelInfo]:
        """获取当前模型信息"""
        return self.get_model(self.current_model)
    
    def set_current_model(self, name: str) -> bool:
        """设置当前模型"""
        model = self.get_model(name)
        if model:
            self._config.setdefault("models", {})["current"] = name
            self.save()
            return True
        return False
    
    def get_models_by_provider(self, provider: str) -> List[ModelInfo]:
        """获取指定 provider 的所有模型"""
        return [m for m in self.get_all_models() if m.provider == provider]
    
    # ==================== 搜索管理 ====================
    
    def get_all_search_providers(self) -> List[SearchProviderInfo]:
        """获取所有搜索提供商"""
        providers = []
        search_config = self._config.get("search", {}).get("providers", {})
        
        for name, config in search_config.items():
            providers.append(SearchProviderInfo(
                name=name,
                enabled=config.get("enabled", False),
                api_key_env=config.get("api_key_env", ""),
                base_url=config.get("base_url", ""),
                display_name=config.get("display_name", name),
                supports_news=config.get("supports_news", True),
                supports_images=config.get("supports_images", False),
                supports_answers=config.get("supports_answers", False),
                rate_limit=config.get("rate_limit", "Unknown"),
                free=config.get("free", False),
                extra=config
            ))
        
        return providers
    
    def get_current_search_provider(self) -> Optional[SearchProviderInfo]:
        """获取当前搜索提供商"""
        current = self._config.get("search", {}).get("current", "tavily")
        for sp in self.get_all_search_providers():
            if sp.name == current:
                return sp
        return None
    
    def set_current_search_provider(self, name: str) -> bool:
        """设置当前搜索提供商"""
        for sp in self.get_all_search_providers():
            if sp.name == name:
                self._config.setdefault("search", {})["current"] = name
                self.save()
                return True
        return False
    
    def get_search_provider(self, name: str) -> Optional[SearchProviderInfo]:
        """获取指定搜索提供商"""
        for sp in self.get_all_search_providers():
            if sp.name == name:
                return sp
        return None
    
    # ==================== 图片生成管理 ====================
    
    def get_all_image_providers(self) -> List[ImageProviderInfo]:
        """获取所有图片生成提供商"""
        providers = []
        img_config = self._config.get("image_generation", {}).get("providers", {})
        
        for name, config in img_config.items():
            providers.append(ImageProviderInfo(
                name=name,
                enabled=config.get("enabled", False),
                api_key_env=config.get("api_key_env", ""),
                base_url=config.get("base_url", ""),
                display_name=config.get("display_name", name),
                model=config.get("model", ""),
                default_size=config.get("default_size", "1024x1024"),
                supports_sizes=config.get("supports_sizes", ["1024x1024"]),
                free=config.get("free", False),
                extra=config
            ))
        
        return providers
    
    def get_current_image_provider(self) -> Optional[ImageProviderInfo]:
        """获取当前图片生成提供商"""
        current = self._config.get("image_generation", {}).get("current", "minimax")
        for ip in self.get_all_image_providers():
            if ip.name == current:
                return ip
        return None
    
    def get_image_provider(self, name: str) -> Optional[ImageProviderInfo]:
        """获取指定图片生成提供商"""
        for ip in self.get_all_image_providers():
            if ip.name == name:
                return ip
        return None
    
    # ==================== 工具配置 ====================
    
    def get_skill_config(self, skill_name: str) -> Dict[str, Any]:
        """获取指定 skill 的配置"""
        return self._config.get("skills", {}).get(skill_name, {})
    
    def get_runtime_config(self) -> Dict[str, Any]:
        """获取运行时配置"""
        return self._config.get("runtime", {})
    
    # ==================== 配置保存 ====================
    
    def save(self, path: Optional[str] = None) -> bool:
        """保存配置到文件"""
        save_path = path or self.config_path
        
        if not os.path.isabs(save_path):
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            save_path = os.path.join(project_root, save_path)
        
        try:
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(self._config, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"[ConfigManager] Failed to save config: {e}")
            return False
    
    def update(self, key_path: str, value: Any) -> bool:
        """
        更新配置
        key_path 格式: "models.current" 或 "search.providers.tavily.enabled"
        """
        keys = key_path.split(".")
        
        current = self._config
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        
        current[keys[-1]] = value
        return self.save()
    
    # ==================== 格式化输出 ====================
    
    def format_all_config(self) -> str:
        """格式化所有配置（用于显示）"""
        lines = []
        
        # App info
        lines.append("=" * 50)
        lines.append(f"Axis Configuration ({self.app.get('version', '1.0.0')})")
        lines.append("=" * 50)
        
        # Current model
        current_model = self.get_current_model_info()
        if current_model:
            lines.append(f"\n[Model] Current: {current_model.display_name} ({current_model.provider})")
        
        # Available models
        lines.append("\n[Models]")
        for provider in ["openai", "anthropic", "minimax", "local"]:
            models = self.get_models_by_provider(provider)
            if models:
                provider_icon = {"openai": "🤖", "anthropic": "🧠", "minimax": "⚡", "local": "💻"}.get(provider, "📦")
                lines.append(f"\n  {provider_icon} {provider.upper()}:")
                for m in models:
                    marker = " ←" if m.name == self.current_model else ""
                    free_tag = " (FREE)" if m.free else f" (${m.cost_per_1k_input:.4f}/1K)"
                    lines.append(f"    - {m.display_name}{marker}{free_tag}")
        
        # Search providers
        lines.append("\n[Search Providers]")
        current_sp = self.get_current_search_provider()
        for sp in self.get_all_search_providers():
            marker = " ←" if current_sp and sp.name == current_sp.name else ""
            free_tag = " (FREE)" if sp.free else ""
            enabled_tag = "" if sp.enabled else " [DISABLED]"
            lines.append(f"  - {sp.display_name}{marker}{free_tag}{enabled_tag}")
        
        # Image providers
        lines.append("\n[Image Providers]")
        for ip in self.get_all_image_providers():
            free_tag = " (FREE)" if ip.free else ""
            enabled_tag = "" if ip.enabled else " [DISABLED]"
            lines.append(f"  - {ip.display_name}{free_tag}{enabled_tag}")
        
        lines.append("\n" + "=" * 50)
        lines.append("Config file: ./config.json")
        lines.append("=" * 50)
        
        return "\n".join(lines)


# 全局配置实例
_config: Optional[ConfigManager] = None

def get_config(config_path: str = "./config.json") -> ConfigManager:
    """获取全局配置实例"""
    global _config
    if _config is None:
        _config = ConfigManager(config_path)
    return _config
