#!/bin/bash
# Axis 启动脚本 (Linux/macOS)
# Usage: bash start.sh

set -e

echo "=================================="
echo "  Axis AI Coding Agent"
echo "=================================="
echo ""

# 检查 .env 文件
if [ ! -f .env ]; then
    echo "[Setup] .env not found, creating from .env.example..."
    cp .env.example .env
    echo "[Setup] Please edit .env and add your API keys!"
fi

# 检查依赖
echo "[Check] Verifying dependencies..."
pip show fastapi > /dev/null 2>&1 || {
    echo "[Error] Dependencies not installed. Run: pip install -r requirements.txt"
    exit 1
}

# 启动服务
echo "[Start] Starting Axis API Server..."
echo "  UI:       http://localhost:8000"
echo "  API Docs: http://localhost:8000/docs"
echo "  WebSocket: ws://localhost:8000/ws/chat"
echo ""
echo "Press Ctrl+C to stop"
echo "=================================="

python run_ui.py
