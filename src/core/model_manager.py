"""
Model Manager - 大模型管理模块

支持多Provider：
- OpenAI (GPT-4o, GPT-4-turbo, etc.)
- Anthropic (Claude 3.5, Claude 3, etc.)
- MiniMax (MiniMax-M2.7, etc.)
- Local (Ollama, LM Studio, etc.)

用户可以：
- 切换不同模型
- 配置API Key和Endpoint
- 启用本地部署模型
- 查看模型状态和配额
"""

import os
import json
import urllib.request
from dataclasses import dataclass, field
from typing import Optional, Dict, List
from enum import Enum


class ModelProvider(Enum):
    """模型提供商"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    MINIMAX = "minimax"
    LOCAL = "local"  # Ollama, LM Studio, etc.


@dataclass
class ModelConfig:
    """模型配置"""
    name: str                          # 模型名称 (e.g., "gpt-4o")
    provider: ModelProvider           # 提供商
    api_key: str = ""                 # API Key
    base_url: str = ""                # API Endpoint (for custom部署)
    max_tokens: int = 4096           # 最大Token数
    supports_vision: bool = False     # 是否支持视觉
    supports_function_call: bool = False  # 是否支持函数调用
    cost_per_1k_input: float = 0.0  # 输入成本 ($/1K tokens)
    cost_per_1k_output: float = 0.0  # 输出成本 ($/1K tokens)
    is_local: bool = False            # 是否本地部署
    local_endpoint: str = ""          # 本地服务地址 (e.g., "http://localhost:11434")
    enabled: bool = True              # 是否启用
    metadata: Dict = field(default_factory=dict)  # 其他配置


class ModelManager:
    """
    大模型管理器
    
    功能：
    - 模型切换
    - API Key管理
    - 本地模型支持
    - Token计数和成本计算
    """
    
    # 默认支持的模型配置
    DEFAULT_MODELS: Dict[str, ModelConfig] = {
        # OpenAI
        "gpt-4o": ModelConfig(
            name="gpt-4o",
            provider=ModelProvider.OPENAI,
            api_key=os.getenv("OPENAI_API_KEY", ""),
            max_tokens=128000,
            supports_vision=True,
            supports_function_call=True,
            cost_per_1k_input=0.005,
            cost_per_1k_output=0.015
        ),
        "gpt-4-turbo": ModelConfig(
            name="gpt-4-turbo",
            provider=ModelProvider.OPENAI,
            api_key=os.getenv("OPENAI_API_KEY", ""),
            max_tokens=128000,
            supports_vision=True,
            supports_function_call=True,
            cost_per_1k_input=0.01,
            cost_per_1k_output=0.03
        ),
        "gpt-3.5-turbo": ModelConfig(
            name="gpt-3.5-turbo",
            provider=ModelProvider.OPENAI,
            api_key=os.getenv("OPENAI_API_KEY", ""),
            max_tokens=16385,
            supports_vision=False,
            supports_function_call=True,
            cost_per_1k_input=0.0005,
            cost_per_1k_output=0.0015
        ),
        
        # Anthropic
        "claude-3.5-sonnet": ModelConfig(
            name="claude-3.5-sonnet",
            provider=ModelProvider.ANTHROPIC,
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            max_tokens=200000,
            supports_vision=True,
            supports_function_call=False,  # Anthropic用tool use
            cost_per_1k_input=0.003,
            cost_per_1k_output=0.015
        ),
        "claude-3-opus": ModelConfig(
            name="claude-3-opus",
            provider=ModelProvider.ANTHROPIC,
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            max_tokens=200000,
            supports_vision=True,
            supports_function_call=False,
            cost_per_1k_input=0.015,
            cost_per_1k_output=0.075
        ),
        "claude-3-haiku": ModelConfig(
            name="claude-3-haiku",
            provider=ModelProvider.ANTHROPIC,
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            max_tokens=200000,
            supports_vision=True,
            supports_function_call=False,
            cost_per_1k_input=0.00025,
            cost_per_1k_output=0.00125
        ),
        
        # MiniMax
        "MiniMax-M2.7": ModelConfig(
            name="MiniMax-M2.7",
            provider=ModelProvider.MINIMAX,
            api_key=os.getenv("MINIMAX_API_KEY", ""),
            base_url="https://api.minimaxi.com/anthropic/v1",
            max_tokens=8192,
            supports_vision=False,
            supports_function_call=False,
            cost_per_1k_input=0.0,  # 免费或低价
            cost_per_1k_output=0.0
        ),
        
        # Local - Ollama (默认配置)
        "llama3.1": ModelConfig(
            name="llama3.1",
            provider=ModelProvider.LOCAL,
            api_key="",  # 本地不需要API Key
            base_url="http://localhost:11434/v1",
            max_tokens=8192,
            supports_vision=False,
            supports_function_call=True,
            is_local=True,
            local_endpoint="http://localhost:11434"
        ),
        "qwen2.5": ModelConfig(
            name="qwen2.5",
            provider=ModelProvider.LOCAL,
            api_key="",
            base_url="http://localhost:11434/v1",
            max_tokens=8192,
            supports_vision=False,
            supports_function_call=True,
            is_local=True,
            local_endpoint="http://localhost:11434"
        ),
        "codellama": ModelConfig(
            name="codellama",
            provider=ModelProvider.LOCAL,
            api_key="",
            base_url="http://localhost:11434/v1",
            max_tokens=8192,
            supports_vision=False,
            supports_function_call=True,
            is_local=True,
            local_endpoint="http://localhost:11434"
        ),
    }
    
    def __init__(self, config_path: str = "./data/models.json"):
        self.config_path = config_path
        self.models: Dict[str, ModelConfig] = self.DEFAULT_MODELS.copy()
        self.current_model: str = "MiniMax-M2.7"  # 默认
        self._load_config()
    
    def _load_config(self):
        """从文件加载配置"""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "current_model" in data:
                        self.current_model = data["current_model"]
                    if "models" in data:
                        for name, cfg in data["models"].items():
                            self.models[name] = ModelConfig(**cfg)
            except Exception as e:
                print(f"Failed to load model config: {e}")
    
    def _save_config(self):
        """保存配置到文件"""
        os.makedirs(os.path.dirname(self.config_path) or ".", exist_ok=True)
        data = {
            "current_model": self.current_model,
            "models": {
                name: {
                    **cfg.__dict__,
                    "provider": cfg.provider.value if isinstance(cfg.provider, ModelProvider) else cfg.provider
                }
                for name, cfg in self.models.items()
            }
        }
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def get_current_model(self) -> ModelConfig:
        """获取当前模型配置"""
        return self.models.get(self.current_model, self.models["MiniMax-M2.7"])
    
    def set_current_model(self, name: str) -> bool:
        """切换当前模型"""
        if name in self.models:
            self.current_model = name
            self._save_config()
            return True
        return False
    
    def add_model(self, config: ModelConfig) -> bool:
        """添加自定义模型"""
        try:
            self.models[config.name] = config
            self._save_config()
            return True
        except Exception:
            return False
    
    def remove_model(self, name: str) -> bool:
        """移除模型"""
        if name in self.models and name != "MiniMax-M2.7":
            del self.models[name]
            if self.current_model == name:
                self.current_model = "MiniMax-M2.7"
            self._save_config()
            return True
        return False
    
    def update_api_key(self, model_name: str, api_key: str) -> bool:
        """更新模型的API Key"""
        if model_name in self.models:
            self.models[model_name].api_key = api_key
            self._save_config()
            return True
        return False
    
    def update_local_endpoint(self, model_name: str, endpoint: str) -> bool:
        """更新本地模型的服务地址"""
        if model_name in self.models:
            self.models[model_name].local_endpoint = endpoint
            self.models[model_name].base_url = f"{endpoint.rstrip('/')}/v1"
            self._save_config()
            return True
        return False
    
    def list_models(self, provider: Optional[ModelProvider] = None, 
                   enabled_only: bool = True) -> List[ModelConfig]:
        """列出模型"""
        models = list(self.models.values())
        if provider:
            models = [m for m in models if m.provider == provider]
        if enabled_only:
            models = [m for m in models if m.enabled]
        return models
    
    def check_local_models(self) -> Dict[str, bool]:
        """检查本地模型服务是否可用"""
        status = {}
        local_models = [m for m in self.models.values() if m.is_local]
        
        for cfg in local_models:
            try:
                url = cfg.local_endpoint.rstrip("/") + "/api/tags"
                req = urllib.request.Request(url, method="GET")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode())
                        status[cfg.name] = {
                            "available": True,
                            "models": [m.get("name") for m in data.get("models", [])]
                        }
                    else:
                        status[cfg.name] = {"available": False}
            except Exception as e:
                status[cfg.name] = {"available": False, "error": str(e)}
        
        return status
    
    def test_model(self, model_name: Optional[str] = None) -> dict:
        """测试模型连接"""
        cfg = self.models.get(model_name or self.current_model)
        if not cfg:
            return {"success": False, "error": "Model not found"}
        
        try:
            if cfg.is_local:
                # 测试本地模型
                url = cfg.local_endpoint.rstrip("/") + "/v1/chat/completions"
                payload = {
                    "model": cfg.name,
                    "messages": [{"role": "user", "content": "Hi"}],
                    "max_tokens": 10
                }
            elif cfg.provider == ModelProvider.ANTHROPIC:
                # Anthropic API
                url = "https://api.anthropic.com/v1/messages"
                payload = {
                    "model": cfg.name,
                    "messages": [{"role": "user", "content": "Hi"}],
                    "max_tokens": 10
                }
            elif cfg.provider == ModelProvider.MINIMAX:
                # MiniMax API
                url = "https://api.minimaxi.com/anthropic/v1/messages"
                payload = {
                    "model": cfg.name,
                    "messages": [{"role": "user", "content": "Hi"}],
                    "max_tokens": 10
                }
            else:
                # OpenAI-compatible
                url = (cfg.base_url or "https://api.openai.com/v1") + "/chat/completions"
                payload = {
                    "model": cfg.name,
                    "messages": [{"role": "user", "content": "Hi"}],
                    "max_tokens": 10
                }
            
            headers = {"Content-Type": "application/json"}
            if cfg.api_key:
                headers["Authorization"] = f"Bearer {cfg.api_key}"
            if cfg.provider == ModelProvider.ANTHROPIC:
                headers["x-api-key"] = cfg.api_key
                headers["anthropic-version"] = "2023-06-01"
            
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode())
                return {
                    "success": True,
                    "model": cfg.name,
                    "response": str(result)[:200]
                }
                
        except Exception as e:
            return {
                "success": False,
                "model": cfg.name,
                "error": str(e)
            }
    
    def get_cost_estimate(self, input_tokens: int, output_tokens: int, 
                         model_name: Optional[str] = None) -> dict:
        """计算成本估算"""
        cfg = self.models.get(model_name or self.current_model)
        if not cfg:
            return {"error": "Model not found"}
        
        input_cost = (input_tokens / 1000) * cfg.cost_per_1k_input
        output_cost = (output_tokens / 1000) * cfg.cost_per_1k_output
        total = input_cost + output_cost
        
        return {
            "model": cfg.name,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "input_cost": f"${input_cost:.6f}",
            "output_cost": f"${output_cost:.6f}",
            "total_cost": f"${total:.6f}",
            "is_free": total == 0
        }
    
    def format_model_info(self, name: str) -> str:
        """格式化模型信息"""
        cfg = self.models.get(name)
        if not cfg:
            return "Model not found"
        
        provider_icon = {
            ModelProvider.OPENAI: "🤖",
            ModelProvider.ANTHROPIC: "🧠",
            ModelProvider.MINIMAX: "⚡",
            ModelProvider.LOCAL: "💻"
        }.get(cfg.provider, "📦")
        
        lines = [
            f"{provider_icon} {cfg.name}",
            f"   Provider: {cfg.provider.value}",
            f"   Max Tokens: {cfg.max_tokens:,}",
            f"   Features: ",
            f"     - Vision: {'✅' if cfg.supports_vision else '❌'}",
            f"     - Function Call: {'✅' if cfg.supports_function_call else '❌'}",
        ]
        
        if cfg.is_local:
            lines.append(f"   Local: ✅ ({cfg.local_endpoint})")
        else:
            lines.append(f"   Cost: ${cfg.cost_per_1k_input:.4f}/1K in, ${cfg.cost_per_1k_output:.4f}/1K out")
        
        lines.append(f"   Status: {'🟢 Enabled' if cfg.enabled else '🔴 Disabled'}")
        
        return "\n".join(lines)
