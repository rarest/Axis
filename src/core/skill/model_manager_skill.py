"""
Model Manager Skill - 大模型管理技能

用户可以通过自然语言管理大模型：
- 切换模型
- 查看模型列表
- 测试模型连接
- 添加本地模型
"""

import os
import json
from typing import Optional

# 假设 ModelManager 在上层目录
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from model_manager import ModelManager, ModelProvider, ModelConfig


class ModelManagerSkill:
    """大模型管理技能"""
    
    name = "model_manager"
    description = "管理AI大模型：切换、配置、测试"
    category = "system"
    
    def __init__(self, config_path: str = "./data/models.json"):
        self.manager = ModelManager(config_path)
    
    def execute(self, params: dict) -> dict:
        """
        执行模型管理操作
        
        Params:
            operation: str - 操作类型
                - list: 列出所有模型
                - switch: 切换模型
                - info: 查看模型信息
                - test: 测试模型连接
                - add: 添加自定义模型
                - remove: 移除模型
                - update_key: 更新API Key
                - check_local: 检查本地模型
                - cost: 估算成本
            
            其他参数根据操作不同而不同
        """
        operation = params.get("operation", "list")
        
        if operation == "list":
            return self._list_models(params)
        elif operation == "switch":
            return self._switch_model(params)
        elif operation == "info":
            return self._model_info(params)
        elif operation == "test":
            return self._test_model(params)
        elif operation == "add":
            return self._add_model(params)
        elif operation == "remove":
            return self._remove_model(params)
        elif operation == "update_key":
            return self._update_api_key(params)
        elif operation == "check_local":
            return self._check_local(params)
        elif operation == "cost":
            return self._estimate_cost(params)
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}
    
    def _list_models(self, params: dict) -> dict:
        """列出所有模型"""
        provider_str = params.get("provider")
        provider = None
        if provider_str:
            try:
                provider = ModelProvider(provider_str)
            except ValueError:
                pass
        
        models = self.manager.list_models(provider=provider)
        
        current = self.manager.current_model
        lines = []
        for cfg in models:
            marker = " ← 当前" if cfg.name == current else ""
            provider_icon = {
                ModelProvider.OPENAI: "🤖",
                ModelProvider.ANTHROPIC: "🧠",
                ModelProvider.MINIMAX: "⚡",
                ModelProvider.LOCAL: "💻"
            }.get(cfg.provider, "📦")
            
            lines.append(f"{provider_icon} {cfg.name}{marker}")
        
        return {
            "success": True,
            "current_model": current,
            "models": [cfg.name for cfg in models],
            "count": len(models),
            "formatted": "\n".join(lines) if lines else "No models found"
        }
    
    def _switch_model(self, params: dict) -> dict:
        """切换模型"""
        model_name = params.get("model_name") or params.get("model")
        
        if not model_name:
            return {"success": False, "error": "model_name is required"}
        
        if self.manager.set_current_model(model_name):
            cfg = self.manager.get_current_model()
            return {
                "success": True,
                "message": f"Switched to {model_name}",
                "model": model_name,
                "provider": cfg.provider.value
            }
        else:
            return {"success": False, "error": f"Model '{model_name}' not found"}
    
    def _model_info(self, params: dict) -> dict:
        """查看模型详细信息"""
        model_name = params.get("model_name") or self.manager.current_model
        
        info = self.manager.format_model_info(model_name)
        cfg = self.manager.models.get(model_name)
        
        return {
            "success": True,
            "model": model_name,
            "formatted": info,
            "config": {
                "name": cfg.name,
                "provider": cfg.provider.value,
                "max_tokens": cfg.max_tokens,
                "supports_vision": cfg.supports_vision,
                "supports_function_call": cfg.supports_function_call,
                "is_local": cfg.is_local,
                "enabled": cfg.enabled
            } if cfg else None
        }
    
    def _test_model(self, params: dict) -> dict:
        """测试模型连接"""
        model_name = params.get("model_name")
        result = self.manager.test_model(model_name)
        
        if result["success"]:
            return {
                "success": True,
                "model": result["model"],
                "message": f"✅ {model_name} 连接成功！",
                "response": result.get("response", "")[:200]
            }
        else:
            return {
                "success": False,
                "model": result.get("model", model_name),
                "message": f"❌ {model_name} 连接失败",
                "error": result.get("error", "Unknown error")
            }
    
    def _add_model(self, params: dict) -> dict:
        """添加自定义模型"""
        name = params.get("name")
        provider = params.get("provider")
        api_key = params.get("api_key", "")
        base_url = params.get("base_url", "")
        is_local = params.get("is_local", False)
        local_endpoint = params.get("local_endpoint", "http://localhost:11434")
        
        if not name:
            return {"success": False, "error": "name is required"}
        
        try:
            provider_enum = ModelProvider(provider) if provider else ModelProvider.LOCAL
        except ValueError:
            return {"success": False, "error": f"Invalid provider: {provider}"}
        
        config = ModelConfig(
            name=name,
            provider=provider_enum,
            api_key=api_key,
            base_url=base_url or (f"{local_endpoint}/v1" if is_local else ""),
            is_local=is_local,
            local_endpoint=local_endpoint if is_local else ""
        )
        
        if self.manager.add_model(config):
            return {
                "success": True,
                "message": f"Added model: {name}",
                "model": name
            }
        else:
            return {"success": False, "error": "Failed to add model"}
    
    def _remove_model(self, params: dict) -> dict:
        """移除模型"""
        name = params.get("model_name") or params.get("name")
        
        if not name:
            return {"success": False, "error": "model_name is required"}
        
        if name == "MiniMax-M2.7":
            return {"success": False, "error": "Cannot remove default model MiniMax-M2.7"}
        
        if self.manager.remove_model(name):
            return {
                "success": True,
                "message": f"Removed model: {name}"
            }
        else:
            return {"success": False, "error": f"Failed to remove {name}"}
    
    def _update_api_key(self, params: dict) -> dict:
        """更新API Key"""
        model_name = params.get("model_name") or params.get("model")
        api_key = params.get("api_key")
        
        if not model_name or not api_key:
            return {"success": False, "error": "model_name and api_key are required"}
        
        if self.manager.update_api_key(model_name, api_key):
            return {
                "success": True,
                "message": f"Updated API key for {model_name}"
            }
        else:
            return {"success": False, "error": f"Failed to update API key for {model_name}"}
    
    def _check_local(self, params: dict) -> dict:
        """检查本地模型服务状态"""
        status = self.manager.check_local_models()
        
        lines = []
        for name, info in status.items():
            if info.get("available"):
                models = info.get("models", [])
                lines.append(f"✅ {name}: Available ({len(models)} models)")
                for m in models[:5]:
                    lines.append(f"   - {m}")
            else:
                error = info.get("error", "Connection failed")
                lines.append(f"❌ {name}: {error}")
        
        return {
            "success": True,
            "status": status,
            "formatted": "\n".join(lines)
        }
    
    def _estimate_cost(self, params: dict) -> dict:
        """估算成本"""
        input_tokens = params.get("input_tokens", 1000)
        output_tokens = params.get("output_tokens", 500)
        model_name = params.get("model_name")
        
        result = self.manager.get_cost_estimate(input_tokens, output_tokens, model_name)
        
        if "error" in result:
            return {"success": False, "error": result["error"]}
        
        if result.get("is_free"):
            cost_str = f"✅ {result['model']} 是免费模型！"
        else:
            cost_str = f"💰 {result['input_cost']} (in) + {result['output_cost']} (out) = {result['total_cost']}"
        
        return {
            "success": True,
            "message": cost_str,
            **result
        }
    
    def get_capabilities(self) -> list:
        return [
            "model_manager",
            "切换模型",
            "查看模型",
            "管理大模型",
            "模型配置"
        ]
