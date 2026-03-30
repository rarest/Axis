"""
Image Generator Skill - 图片生成

MiniMax Image-01 API。
"""

import os
import sys
import json
import urllib.request
import urllib.error
import uuid
from typing import Optional

SKILL_NAME = "image_generator"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
try:
    from integrations.embedding_client import get_skills_adapter
    _adapter = get_skills_adapter()
except Exception:
    _adapter = None

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string", "description": "图片描述"},
        "size": {"type": "string", "default": "1024x1024"},
        "style": {"type": "string", "default": "natural"}
    },
    "required": ["prompt"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "image_path": {"type": "string"},
        "image_url": {"type": "string"},
        "message": {"type": "string"}
    }
}

# MiniMax Image-01 API
MINIMAX_IMAGE_URL = "https://api.minimax.io/v1/image_generation"

# 尺寸映射
SIZE_TO_ASPECT = {
    "1024x1024": "1:1",
    "512x512": "1:1",
    "1024x768": "4:3",
    "768x1024": "3:4",
    "1024x576": "16:9",
    "576x1024": "9:16",
}


class ImageGeneratorSkill:
    """MiniMax Image-01 图片生成"""
    
    name = SKILL_NAME
    description = "根据描述生成图片（MiniMax Image-01）"
    category = "multimodal"
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, model: str = "image-01"):
        if _adapter:
            cfg = _adapter.get_image_generation_config()
            api_key = api_key or cfg.get("api_key")
            base_url = base_url or cfg.get("base_url")
            model = model or cfg.get("model", "image-01")
        
        self.api_key = api_key or os.getenv("MINIMAX_API_KEY")
        self.base_url = base_url or MINIMAX_IMAGE_URL
        self.model = model or "image-01"
    
    def execute(self, params: dict) -> dict:
        import base64
        
        prompt = params.get("prompt", "")
        size = params.get("size", "1024x1024")
        
        if not prompt:
            return {"success": False, "error": "prompt is required"}
        
        if not self.api_key:
            return {"success": False, "error": "MINIMAX_API_KEY not configured"}
        
        aspect_ratio = SIZE_TO_ASPECT.get(size, "1:1")
        
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "response_format": "base64",
            }
            
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self.base_url,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"
                },
                method="POST"
            )
            
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))
            
            base_resp = result.get("base_resp", {})
            if base_resp.get("status_code") != 0:
                return {
                    "success": False,
                    "error": f"MiniMax API error: {base_resp.get('status_msg', 'unknown')}"
                }
            
            data_block = result.get("data", {})
            image_base64 = data_block.get("image_base64", "")
            image_url = data_block.get("image_url", "")
            
            if image_base64:
                filename = f"generated_{uuid.uuid4().hex[:8]}.png"
                filepath = os.path.join(".", filename)
                with open(filepath, "wb") as f:
                    f.write(base64.b64decode(image_base64))
                return {
                    "success": True,
                    "image_path": filepath,
                    "prompt": prompt,
                    "aspect_ratio": aspect_ratio,
                    "message": f"Image saved to {filepath}"
                }
            elif image_url:
                filename = f"generated_{uuid.uuid4().hex[:8]}.png"
                filepath = os.path.join(".", filename)
                img_req = urllib.request.Request(
                    image_url,
                    headers={"User-Agent": "Mozilla/5.0"},
                    method="GET"
                )
                with urllib.request.urlopen(img_req, timeout=60) as img_resp:
                    img_data = img_resp.read()
                with open(filepath, "wb") as f:
                    f.write(img_data)
                return {
                    "success": True,
                    "image_path": filepath,
                    "image_url": image_url,
                    "prompt": prompt,
                    "aspect_ratio": aspect_ratio,
                    "message": f"Image saved to {filepath}"
                }
            
            return {"success": False, "error": "No image in response"}
            
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            return {"success": False, "error": f"HTTP {e.code}: {error_body}"}
        except Exception as e:
            return {"success": False, "error": str(e)}


def register(registry):
    """将 Image Generator Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    skill_instance = ImageGeneratorSkill()
    
    registry.register(Skill(
        name=SKILL_NAME,
        description=skill_instance.description,
        category=skill_instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["image", "图片", "生成图片", "画图"],
        handler=skill_instance.execute
    ))
