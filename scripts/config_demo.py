"""
Config Manager 使用示例

展示如何从 config.json 加载配置
"""

import sys
sys.path.insert(0, ".")

from src.core.config_manager import get_config, ConfigManager


def main():
    print("=" * 60)
    print("Axis Config Manager Demo")
    print("=" * 60)
    
    # 获取配置
    config = get_config("./config.json")
    
    # 显示所有配置
    print(config.format_all_config())
    
    print()
    
    # 获取当前模型
    model = config.get_current_model_info()
    if model:
        print(f"[Current Model]")
        print(f"  Name: {model.display_name}")
        print(f"  Provider: {model.provider}")
        print(f"  Max Tokens: {model.max_tokens:,}")
        print(f"  Vision: {'Yes' if model.supports_vision else 'No'}")
        print(f"  Cost: ${model.cost_per_1k_input:.4f}/1K in, ${model.cost_per_1k_output:.4f}/1K out")
        print(f"  Free: {'Yes' if model.free else 'No'}")
    
    print()
    
    # 获取当前搜索提供商
    search = config.get_current_search_provider()
    if search:
        print(f"[Current Search Provider]")
        print(f"  Name: {search.display_name}")
        print(f"  Rate Limit: {search.rate_limit}")
        print(f"  Supports News: {'Yes' if search.supports_news else 'No'}")
        print(f"  Supports Answers: {'Yes' if search.supports_answers else 'No'}")
    
    print()
    
    # 获取当前图片生成商
    image = config.get_current_image_provider()
    if image:
        print(f"[Current Image Provider]")
        print(f"  Name: {image.display_name}")
        print(f"  Model: {image.model}")
        print(f"  Default Size: {image.default_size}")
        print(f"  Available Sizes: {', '.join(image.supports_sizes)}")
    
    print()
    
    # 获取所有模型
    print("[All Available Models]")
    for m in config.get_all_models():
        marker = " ← CURRENT" if m.name == config.current_model else ""
        print(f"  {m.provider}: {m.display_name}{marker}")
    
    print()
    
    # 获取所有搜索提供商
    print("[All Search Providers]")
    for sp in config.get_all_search_providers():
        status = "🟢" if sp.enabled else "🔴"
        marker = " ← CURRENT" if search and sp.name == search.name else ""
        print(f"  {status} {sp.display_name}{marker}")
    
    print()
    print("=" * 60)
    print("配置完成！所有设置都存储在 ./config.json 中")
    print("=" * 60)


if __name__ == "__main__":
    main()
