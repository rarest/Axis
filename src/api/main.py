"""
Axis FastAPI Server - AI Middleware API

提供 WebSocket 实时对话接口，支持流式状态更新。
"""

import asyncio
import json
import time
from typing import Optional, Dict, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
import os

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

# ============== 数据模型 ==============

class ChatMessage(BaseModel):
    """用户消息"""
    message: str
    user_id: Optional[str] = "default"


class TaskStatus(BaseModel):
    """任务状态"""
    task_id: str
    status: str  # pending, processing, completed, failed
    progress: float
    stage: str
    message: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# ============== FastAPI 应用 ==============

app = FastAPI(
    title="Axis AI Middleware API",
    description="AI-OS 的核心中间件 API，支持实时对话和技能执行",
    version="1.0.0"
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局组件（延迟初始化）
_components = None
_task_queue_running = False
_task_queue = None


def get_components():
    """获取或初始化组件"""
    global _components
    if _components is None:
        from src.core.intent.intent_engine import IntentEngine
        from src.core.memory import MemoryStore
        from src.core.skill import SkillRegistry
        from src.core.planner import TaskPlanner
        
        _components = {
            'intent_engine': IntentEngine(),
            'memory_store': MemoryStore(),
            'skill_registry': SkillRegistry(),
            'planner': TaskPlanner()
        }
        print("[API] Components initialized")
    return _components


@app.get("/")
async def root():
    """Web UI"""
    ui_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "ui", "index.html")
    if os.path.exists(ui_path):
        return FileResponse(ui_path)
    return {"status": "ok", "service": "Axis AI Middleware", "version": "1.0.0", "ui": "not found"}


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "healthy",
        "worker_running": _task_queue_running
    }


@app.post("/chat")
async def chat(message: ChatMessage):
    """
    同步聊天接口
    简单场景下直接返回结果
    """
    components = get_components()
    intent_engine = components['intent_engine']
    memory_store = components['memory_store']
    skill_registry = components['skill_registry']
    planner = components['planner']
    
    user_input = message.message
    
    # 解析意图
    intent = intent_engine.parse(user_input)
    context = memory_store.get_context(user_input)
    
    # 规划
    matched_skills = planner._match_intent_keywords(user_input)
    is_simple = planner._is_simple_query(user_input) and len(matched_skills) == 1
    
    if is_simple and matched_skills:
        skill_name = matched_skills[0]
        params = planner._build_params_from_intent(user_input, skill_name)
        plan_steps = [type('obj', (object,), {
            'id': 0, 'skill_name': skill_name, 'input_params': params,
            'description': f"执行 {skill_name}", 'depends_on': []
        })()]
        plan = type('obj', (object,), {'steps': plan_steps, 'original_intent': user_input})()
    else:
        plan = planner.plan(user_input, context or "")
    
    # 执行
    exec_result = await planner.execute_plan(plan, skill_registry, memory_store)
    
    # 提取响应
    response_text = ""
    for step in exec_result.get("steps", []):
        if step.get("success") and step.get("output"):
            output = step["output"]
            if isinstance(output, dict):
                if output.get("response"):
                    response_text = output["response"]
                    break
                elif output.get("answer"):
                    response_text = output["answer"]
                    break
    
    # Fallback: 如果没有执行任何步骤且是 general 类型，直接调用 general_conversation
    if not response_text and intent.intent_type == "general" and len(plan.steps) == 0:
        gc_result = await skill_registry.execute(
            "general_conversation",
            {"message": user_input},
            memory_store
        )
        if gc_result.success and gc_result.output:
            response_text = gc_result.output.get("response", "")
    
    return {
        "response": response_text,
        "intent": {
            "type": intent.intent_type,
            "action": intent.action,
            "confidence": intent.confidence
        },
        "steps_count": len(plan.steps)
    }


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket 实时对话接口
    """
    await websocket.accept()
    print(f"[WebSocket] Client connected")
    
    components = get_components()
    intent_engine = components['intent_engine']
    memory_store = components['memory_store']
    skill_registry = components['skill_registry']
    planner = components['planner']
    
    try:
        while True:
            data = await websocket.receive_json()
            
            if data.get("type") == "chat":
                message_text = data.get("message", "")
                user_id = data.get("user_id", "default")
                
                if not message_text:
                    await websocket.send_json({
                        "status": "error",
                        "message": "消息不能为空"
                    })
                    continue
                
                task_id = f"{user_id}_{int(time.time() * 1000)}"
                
                # 发送初始状态
                await websocket.send_json({
                    "task_id": task_id,
                    "status": "processing",
                    "progress": 0.1,
                    "stage": "understanding",
                    "message": "分析意图中..."
                })
                
                try:
                    # 阶段1: 意图解析 + 记忆查询 (并行)
                    loop = asyncio.get_event_loop()
                    intent, context = await asyncio.gather(
                        loop.run_in_executor(None, intent_engine.parse, message_text),
                        loop.run_in_executor(None, memory_store.get_context, message_text)
                    )
                    
                    await websocket.send_json({
                        "task_id": task_id,
                        "status": "processing",
                        "progress": 0.2,
                        "stage": "planning",
                        "message": "规划任务中..."
                    })
                    
                    # 阶段2: 任务规划
                    matched_skills = planner._match_intent_keywords(message_text)
                    is_simple = planner._is_simple_query(message_text) and len(matched_skills) == 1
                    
                    if is_simple and matched_skills:
                        skill_name = matched_skills[0]
                        params = planner._build_params_from_intent(message_text, skill_name)
                        plan_steps = [type('obj', (object,), {
                            'id': 0, 'skill_name': skill_name, 'input_params': params,
                            'description': f"执行 {skill_name}", 'depends_on': []
                        })()]
                        plan = type('obj', (object,), {'steps': plan_steps, 'original_intent': message_text})()
                    else:
                        plan = await loop.run_in_executor(
                            None, planner.plan, message_text, context or ""
                        )
                    
                    await websocket.send_json({
                        "task_id": task_id,
                        "status": "processing",
                        "progress": 0.3,
                        "stage": "executing",
                        "message": "执行技能中..."
                    })
                    
                    # 阶段3: 技能执行
                    exec_result = await planner.execute_plan(plan, skill_registry, memory_store)
                    
                    await websocket.send_json({
                        "task_id": task_id,
                        "status": "processing",
                        "progress": 0.8,
                        "stage": "formatting",
                        "message": "整理结果中..."
                    })
                    
                    # 提取响应
                    response_text = ""
                    for step in exec_result.get("steps", []):
                        if step.get("success") and step.get("output"):
                            output = step["output"]
                            if isinstance(output, dict):
                                if output.get("response"):
                                    response_text = output["response"]
                                    break
                                elif output.get("answer"):
                                    response_text = output["answer"]
                                    break
                    
                    # Fallback: 如果没有执行任何步骤且是 general 类型，直接调用 general_conversation
                    if not response_text and intent.intent_type == "general" and len(plan.steps) == 0:
                        gc_result = await skill_registry.execute(
                            "general_conversation",
                            {"message": message_text},
                            memory_store
                        )
                        if gc_result.success and gc_result.output:
                            response_text = gc_result.output.get("response", "")
                    
                    # 发送最终结果
                    await websocket.send_json({
                        "task_id": task_id,
                        "status": "completed",
                        "progress": 1.0,
                        "stage": "done",
                        "message": "处理完成",
                        "result": {
                            "response": response_text,
                            "intent_type": intent.intent_type,
                            "action": intent.action,
                            "steps_count": len(plan.steps)
                        }
                    })
                    
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    await websocket.send_json({
                        "task_id": task_id,
                        "status": "failed",
                        "progress": 1.0,
                        "stage": "error",
                        "message": "处理失败",
                        "error": str(e)
                    })
                
    except WebSocketDisconnect:
        print(f"[WebSocket] Client disconnected")
    except Exception as e:
        print(f"[WebSocket] Error: {e}")


@app.get("/tasks/{task_id}")
async def get_task_status(task_id: str):
    """获取任务状态（预留接口）"""
    raise HTTPException(status_code=501, detail="Not implemented - use WebSocket for real-time updates")


# ============== 启动入口 ==============

if __name__ == "__main__":
    uvicorn.run(
        "src.api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )
