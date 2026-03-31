"""
Vision Skill - 视觉分析

GPT-4o Vision API 真实实现。
支持图片分析、描述、物体检测、OCR。
"""

import os
import sys
import json
import base64
import urllib.request
import urllib.error
from typing import Optional

SKILL_NAME = "vision"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
try:
    from integrations.embedding_client import get_skills_adapter
    _adapter = get_skills_adapter()
except Exception:
    _adapter = None

# OpenAI Vision API
OPENAI_VISION_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_MODEL = "gpt-4o"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {
            "type": "string",
            "enum": ["analyze", "describe", "detect_objects", "ocr"],
            "description": "操作类型"
        },
        "image_url": {"type": "string", "description": "图片URL"},
        "image_path": {"type": "string", "description": "本地图片路径"},
        "prompt": {"type": "string", "description": "自定义分析提示"},
        "detail": {"type": "string", "description": "分析细节 (low/high)", "default": "high"}
    },
    "required": ["operation"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "description": {"type": "string"},
        "objects": {"type": "array"},
        "text": {"type": "string"},
        "message": {"type": "string"}
    }
}

# 操作对应的 system prompt
OPERATION_PROMPTS = {
    "analyze": "请详细分析这张图片的内容，包括场景、主体、颜色、氛围等。",
    "describe": "请用一段话描述这张图片的内容。",
    "detect_objects": "请识别图片中的所有物体，列出每个物体的名称和位置。",
    "ocr": "请提取图片中所有文字内容，逐行列出。",
}


class VisionSkill:
    """GPT-4o Vision 视觉分析"""

    name = SKILL_NAME
    description = "分析图片或视频内容（GPT-4o Vision）"
    category = "multimodal"

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model or DEFAULT_MODEL

        # 如果没配置 OpenAI key，尝试用 config adapter
        if not self.api_key and _adapter:
            try:
                cfg = _adapter.get_intent_engine_config()
                # OpenAI 配置在 intent engine 里
                self.api_key = cfg.get("api_key")
            except Exception:
                pass

    def execute(self, params: dict) -> dict:
        operation = params.get("operation", "analyze")
        image_url = params.get("image_url", "")
        image_path = params.get("image_path", "")
        custom_prompt = params.get("prompt", "")
        detail = params.get("detail", "high")

        if not image_url and not image_path:
            return {"success": False, "error": "image_url or image_path is required"}

        if not self.api_key:
            return {"success": False, "error": "OPENAI_API_KEY not configured"}

        # 构建图片内容
        image_content = None
        if image_path:
            image_content = self._load_local_image(image_path)
            if not image_content:
                return {"success": False, "error": f"Failed to load image: {image_path}"}
        elif image_url:
            image_content = {"type": "image_url", "image_url": {"url": image_url, "detail": detail}}

        if not image_content:
            return {"success": False, "error": "No image content available"}

        # 构建 prompt
        base_prompt = OPERATION_PROMPTS.get(operation, OPERATION_PROMPTS["analyze"])
        full_prompt = custom_prompt if custom_prompt else base_prompt

        try:
            messages = [
                {
                    "role": "user",
                    "content": [
                        image_content,
                        {"type": "text", "text": full_prompt},
                    ],
                }
            ]

            payload = {
                "model": self.model,
                "messages": messages,
                "max_tokens": 2048,
            }

            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                OPENAI_VISION_URL,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))

            if "error" in result:
                return {
                    "success": False,
                    "error": f"OpenAI API error: {result['error'].get('message', 'unknown')}",
                }

            choices = result.get("choices", [])
            if not choices:
                return {"success": False, "error": "No response from GPT-4o Vision"}

            content = choices[0].get("message", {}).get("content", "")

            # 根据操作类型格式化输出
            if operation == "detect_objects":
                return {
                    "success": True,
                    "description": content,
                    "message": "Object detection completed",
                }
            elif operation == "ocr":
                return {
                    "success": True,
                    "text": content,
                    "description": content,
                    "message": "OCR completed",
                }
            else:
                return {
                    "success": True,
                    "description": content,
                    "message": "Image analysis completed",
                }

        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else str(e)
            return {"success": False, "error": f"HTTP {e.code}: {error_body}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _load_local_image(self, image_path: str) -> Optional[dict]:
        """读取本地图片并转为 base64 URL"""
        if not os.path.exists(image_path):
            return None

        try:
            with open(image_path, "rb") as f:
                img_data = f.read()

            # 检测图片类型
            if image_path.lower().endswith(".png"):
                mime = "image/png"
            elif image_path.lower().endswith((".jpg", ".jpeg")):
                mime = "image/jpeg"
            elif image_path.lower().endswith(".gif"):
                mime = "image/gif"
            elif image_path.lower().endswith(".webp"):
                mime = "image/webp"
            else:
                mime = "image/jpeg"

            b64_data = base64.b64encode(img_data).decode("utf-8")
            data_url = f"data:{mime};base64,{b64_data}"

            return {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}}

        except Exception:
            return None


def register(registry):
    """将 Vision Skill 注册到注册表"""
    from core.skill.skill_registry import Skill

    skill_instance = VisionSkill()

    registry.register(
        Skill(
            name=SKILL_NAME,
            description=skill_instance.description,
            category=skill_instance.category,
            input_schema=INPUT_SCHEMA,
            output_schema=OUTPUT_SCHEMA,
            capabilities=["vision", "分析图片", "图像识别", "OCR", "目标检测", "看图"],
            handler=skill_instance.execute,
        )
    )
