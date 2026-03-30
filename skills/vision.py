"""
Vision Skill - 视觉分析

Mock 实现（待接入真实视觉 API）。
"""

SKILL_NAME = "vision"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "enum": ["analyze", "describe", "detect_objects", "ocr"]},
        "image_url": {"type": "string"},
        "prompt": {"type": "string"}
    },
    "required": ["operation"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "description": {"type": "string"},
        "objects": {"type": "array"},
        "message": {"type": "string"}
    }
}


class VisionSkill:
    """视觉分析（Mock）"""
    
    name = SKILL_NAME
    description = "分析图片或视频内容（Mock模式）"
    category = "multimodal"
    
    def execute(self, params: dict) -> dict:
        operation = params.get("operation", "analyze")
        image_url = params.get("image_url", "")
        
        if not image_url:
            return {"success": False, "error": "image_url is required"}
        
        return {
            "success": True,
            "description": f"[Mock] Vision analysis: {operation} on {image_url}",
            "objects": [],
            "message": f"[Mock] Operation '{operation}' completed"
        }


def register(registry):
    """将 Vision Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    skill_instance = VisionSkill()
    
    registry.register(Skill(
        name=SKILL_NAME,
        description=skill_instance.description,
        category=skill_instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["vision", "分析图片", "图像识别", "OCR", "目标检测"],
        handler=skill_instance.execute
    ))
