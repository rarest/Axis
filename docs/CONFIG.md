# Axis 配置指南

## 概述

Axis 使用统一的 `config.json` 配置文件管理所有设置，包括：
- 大模型配置 (LLM Providers)
- 搜索提供商配置 (Search Providers)
- 图片生成配置 (Image Generation)
- 技能配置 (Skills)

## 文件位置

```
E:\Axis\
├── config.json           # 主配置文件
└── data\
    └── models.json      # 模型运行时状态
```

## 配置结构

### 1. 大模型配置 (models)

```json
{
  "models": {
    "current": "MiniMax-M2.7",    // 当前使用的模型
    "providers": {
      "openai": {                   // OpenAI 提供商
        "enabled": true,
        "api_key_env": "OPENAI_API_KEY",  // 环境变量名
        "base_url": "https://api.openai.com/v1",
        "models": {
          "gpt-4o": {               // 具体模型
            "display_name": "GPT-4o",
            "max_tokens": 128000,
            "supports_vision": true,
            "supports_function_call": true,
            "cost_per_1k_input": 0.005,
            "cost_per_1k_output": 0.015
          }
        }
      },
      "minimax": { ... },
      "anthropic": { ... },
      "local": {                   // 本地模型 (Ollama)
        "enabled": true,
        "base_url": "http://localhost:11434/v1",
        "models": {
          "llama3.1": {
            "display_name": "Llama 3.1",
            "local_endpoint": "http://localhost:11434"
          }
        }
      }
    }
  }
}
```

### 2. 搜索配置 (search)

```json
{
  "search": {
    "current": "tavily",           // 当前搜索提供商
    "providers": {
      "tavily": {                   // Tavily (推荐)
        "enabled": true,
        "api_key_env": "TAVILY_API_KEY",
        "base_url": "https://api.tavily.com/search"
      },
      "exa": {                      // Exa (待启用)
        "enabled": false,
        "api_key_env": "EXA_API_KEY"
      },
      "ddgs": {                     // DuckDuckGo (免费)
        "enabled": false,
        "free": true
      }
    }
  }
}
```

### 3. 图片生成配置 (image_generation)

```json
{
  "image_generation": {
    "current": "minimax",
    "providers": {
      "minimax": {                  // MiniMax (当前使用)
        "enabled": true,
        "api_key_env": "MINIMAX_API_KEY",
        "base_url": "https://api.minimaxi.com/v1/image_generation",
        "model": "cybertron-lumina"
      },
      "openai": {                   // DALL-E (待启用)
        "enabled": false,
        "api_key_env": "OPENAI_API_KEY",
        "model": "dall-e-3"
      }
    }
  }
}
```

## 常用配置操作

### 切换大模型

编辑 `config.json`：
```json
{
  "models": {
    "current": "gpt-4o"    // 改为 gpt-4o, claude-3.5-sonnet 等
  }
}
```

### 启用本地模型 (Ollama)

1. 确保 Ollama 已运行：`ollama serve`
2. 下载模型：`ollama pull llama3.1`
3. 编辑 `config.json`：
```json
{
  "models": {
    "providers": {
      "local": {
        "enabled": true,
        "base_url": "http://localhost:11434/v1"
      }
    }
  }
}
```

### 切换搜索提供商

```json
{
  "search": {
    "current": "tavily"    // 改为 exa, ddgs, google 等
  }
}
```

### 启用付费搜索 (Exa)

```json
{
  "search": {
    "providers": {
      "exa": {
        "enabled": true
      }
    }
  }
}
```

## 环境变量

确保在 `.env` 文件中设置 API Keys：

```bash
# 大模型 API Keys
OPENAI_API_KEY=sk-your-openai-key
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key
MINIMAX_API_KEY=your-minimax-key

# 搜索 API Keys
TAVILY_API_KEY=tvly-your-tavily-key
EXA_API_KEY=your-exa-key
GOOGLE_API_KEY=your-google-key
```

## API Key 配置说明

配置中的 `api_key_env` 字段表示从哪个环境变量读取 API Key：

```json
"api_key_env": "TAVILY_API_KEY"
```

意味着从环境变量 `TAVILY_API_KEY` 读取。

如果留空 `"api_key_env": ""`，则表示不需要 API Key（如免费的 DuckDuckGo）。

## 运行时配置修改

也可以在程序运行时通过 ConfigManager 修改配置：

```python
from src.core.config_manager import get_config

config = get_config()

# 设置当前模型
config.set_current_model("gpt-4o")

# 设置当前搜索提供商
config.set_current_search_provider("exa")

# 保存到文件
config.save()
```

## 查看当前配置

运行配置演示脚本：

```bash
cd E:\Axis
python scripts/config_demo.py
```

输出示例：

```
==================================================
Axis Configuration (1.0.0)
==================================================

[Model] Current: MiniMax M2.7 (minimax)

[Models]

  ⚡ MINIMAX:
    - MiniMax M2.7 ←

  🤖 OPENAI:
    - GPT-4o
    - GPT-4 Turbo
    - GPT-3.5 Turbo

  🧠 ANTHROPIC:
    - Claude 3.5 Sonnet
    - Claude 3 Opus
    - Claude 3 Haiku

  💻 LOCAL:
    - Llama 3.1
    - Qwen 2.5
    - Code Llama

[Search Providers]
  - Tavily AI Search ←
  - Exa Search [DISABLED]
  - DuckDuckGo (Free) [DISABLED]

[Image Providers]
  - MiniMax Cybertron Lumina ←
  - DALL-E [DISABLED]
  - Stable Diffusion (Local) [DISABLED]

==================================================
```
