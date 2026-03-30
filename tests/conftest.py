"""
Pytest 配置 - 确保 src 在 sys.path
"""

import sys
import os
from pathlib import Path

# 项目根目录
project_root = Path(__file__).parent.parent
src_path = str(project_root / "src")

if src_path not in sys.path:
    sys.path.insert(0, src_path)

# 加载 .env
from dotenv import load_dotenv
env_path = project_root / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=str(env_path), override=True)
