@echo off
:: Axis AI Coding Agent - Windows 启动脚本
:: Usage: start.bat

echo ==================================
echo   Axis AI Coding Agent
echo ==================================
echo.

:: 检查 .env
if not exist .env (
    echo [Setup] Creating .env from .env.example...
    copy .env.example .env >nul
    echo [Setup] Please edit .env and add your API keys!
)

:: 检查依赖
pip show fastapi >nul 2>&1
if errorlevel 1 (
    echo [Error] Dependencies not installed. Run: pip install -r requirements.txt
    exit /b 1
)

:: 启动
echo [Start] Starting Axis API Server...
echo   UI:       http://localhost:8000
echo   API Docs: http://localhost:8000/docs
echo   WebSocket: ws://localhost:8000/ws/chat
echo.
echo Press Ctrl+C to stop
echo ==================================
echo.

python run_ui.py
