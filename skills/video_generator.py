"""
Video Generator Skill - 视频生成

Mock 实现（待接入真实视频生成 API）。
"""

SKILL_NAME = "video_generator"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string", "description": "视频描述"},
        "duration": {"type": "integer", "default": 5},
        "fps": {"type": "integer", "default": 30}
    },
    "required": ["prompt"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "video_url": {"type": "string"},
        "message": {"type": "string"}
    }
}


class VideoGeneratorSkill:
    """视频生成（Mock）"""
    
    name = SKILL_NAME
    description = "根据描述生成视频（Mock模式）"
    category = "multimodal"
    
    def execute(self, params: dict) -> dict:
        prompt = params.get("prompt", "")
        if not prompt:
            return {"success": False, "error": "prompt is required"}
        
        return {
            "success": True,
            "video_url": "",
            "message": f"[Mock] Video generation for: {prompt[:50]}...",
            "note": "Video generation requires API integration (e.g., MiniMax, Runway, Pika)"
        }


def register(registry):
    """将 Video Generator Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    skill_instance = VideoGeneratorSkill()
    
    registry.register(Skill(
        name=SKILL_NAME,
        description=skill_instance.description,
        category=skill_instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["video", "视频", "生成视频", "制作视频"],
        handler=skill_instance.execute
    ))
