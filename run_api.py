"""
Axis API Server 启动脚本

使用方法:
    python run_api.py
    
或者:
    python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000
"""

import sys
import os

# 确保项目根目录在 Python 路径中
project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 加载 .env 文件
from dotenv import load_dotenv
load_dotenv()

# 启动服务器
if __name__ == "__main__":
    import uvicorn
    from src.api.main import app
    
    print("="*60)
    print("Axis AI Middleware API Server")
    print("="*60)
    print("\n启动服务...")
    print("  HTTP API:  http://localhost:8000")
    print("  WebSocket: ws://localhost:8000/ws/chat")
    print("  API Docs:  http://localhost:8000/docs")
    print("\n按 Ctrl+C 停止服务")
    print("="*60 + "\n")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=False,  # Windows 下建议关闭 reload
        log_level="info"
    )
