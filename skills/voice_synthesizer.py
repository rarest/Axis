"""
Voice Synthesizer Skill - 语音合成

Mock 实现（待接入真实 TTS API）。
"""

SKILL_NAME = "voice_synthesizer"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "要转换的文字"},
        "voice": {"type": "string", "default": "default"},
        "speed": {"type": "number", "default": 1.0}
    },
    "required": ["text"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "audio_url": {"type": "string"},
        "message": {"type": "string"}
    }
}


class VoiceSynthesizerSkill:
    """语音合成（Mock）"""
    
    name = SKILL_NAME
    description = "将文字转换为语音（Mock模式）"
    category = "multimodal"
    
    def execute(self, params: dict) -> dict:
        text = params.get("text", "")
        if not text:
            return {"success": False, "error": "text is required"}
        
        # Mock: 返回提示信息
        return {
            "success": True,
            "audio_url": "",
            "message": f"[Mock] Voice synthesis for: {text[:50]}...",
            "note": "Set MINIMAX_API_KEY with voice synthesis support to enable real TTS"
        }


def register(registry):
    """将 Voice Synthesizer Skill 注册到注册表"""
    from core.skill.skill_registry import Skill
    
    skill_instance = VoiceSynthesizerSkill()
    
    registry.register(Skill(
        name=SKILL_NAME,
        description=skill_instance.description,
        category=skill_instance.category,
        input_schema=INPUT_SCHEMA,
        output_schema=OUTPUT_SCHEMA,
        capabilities=["voice", "语音", "朗读", "文字转语音", "TTS"],
        handler=skill_instance.execute
    ))
