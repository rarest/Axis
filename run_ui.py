"""
Axis UI + API 启动脚本

启动 Axis Web UI 和 FastAPI 后端。

使用:
    python run_ui.py
    然后打开 http://localhost:8000

依赖:
    pip install fastapi uvicorn pydantic
"""
import subprocess
import sys
import os
import webbrowser
import time
import threading

project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(project_root, "src"))


def start_server():
    """启动 FastAPI 服务器"""
    print("=" * 60)
    print("Axis AI Coding Agent - UI Server")
    print("=" * 60)
    print()
    print("  启动中...")
    print("  UI:      http://localhost:8000")
    print("  API:     http://localhost:8000/docs")
    print("  WebSocket: ws://localhost:8000/ws/chat")
    print()
    print("  按 Ctrl+C 停止服务")
    print("=" * 60)

    # 设置环境变量
    env = os.environ.copy()
    dotenv_path = os.path.join(project_root, ".env")
    if os.path.exists(dotenv_path):
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=dotenv_path, override=True)

    # 启动 uvicorn
    server_proc = subprocess.run([
        sys.executable, "-m", "uvicorn",
        "src.api.main:app",
        "--host", "0.0.0.0",
        "--port", "8000",
        "--log-level", "info",
    ], cwd=project_root, env=env)

    return server_proc


if __name__ == "__main__":
    # 自动打开浏览器
    def open_browser():
        time.sleep(1.5)
        webbrowser.open("http://localhost:8000")

    threading.Thread(target=open_browser, daemon=True).start()

    try:
        start_server()
    except KeyboardInterrupt:
        print("\n服务已停止")
