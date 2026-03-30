"""
Axis - 核心模块测试

运行:
    pytest tests/ -v
    pytest tests/test_intent_engine.py -v
"""

import sys
import os
from pathlib import Path

# 确保 src 在路径中
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))
sys.path.insert(0, str(project_root))

# 加载 .env
from dotenv import load_dotenv
load_dotenv(dotenv_path=str(project_root / ".env"), override=True)

import pytest
