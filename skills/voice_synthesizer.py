"""
Voice Synthesizer Skill - 语音合成

MiniMax T2A v2 API 真实实现。
支持 300+ 声音，覆盖中英文，支持语速/音调调节。
"""

import os
import sys
import json
import urllib.request
import urllib.error
import uuid
import base64
from typing import Optional

SKILL_NAME = "voice_synthesizer"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
try:
    from integrations.embedding_client import get_skills_adapter
    _adapter = get_skills_adapter()
except Exception:
    _adapter = None

# MiniMax T2A v2 API endpoint
MINIMAX_T2A_URL = "https://api.minimax.io/v1/t2a_v2"

# 可用模型
T2A_MODELS = {
    "speech-2.8-hd": "Speech 2.8 HD (最高音质)",
    "speech-2.6-hd": "Speech 2.6 HD (高清)",
    "speech-2.6-turbo": "Speech 2.6 Turbo (快速)",
    "speech-02-hd": "Speech 02 HD",
    "speech-02-turbo": "Speech 02 Turbo (快速)",
    "speech-01-hd": "Speech 01 HD (高品质)",
}

# 推荐声音（英文）
EN_VOICES = {
    "English_expressive_narrator": "Expressive Narrator",
    "English_radiant_girl": "Radiant Girl",
    "English_magnetic_voiced_man": "Magnetic-voiced Male",
    "English_compelling_lady1": "Compelling Lady",
    "English_Aussie_Bloke": "Aussie Bloke",
    "English_Upbeat_Woman": "Upbeat Woman",
    "English_Trustworth_Man": "Trustworthy Man",
    "English_CalmWoman": "Calm Woman",
    "English_PlayfulGirl": "Playful Girl",
    "English_ManWithDeepVoice": "Man With Deep Voice",
    "English_LovelyGirl": "Lovely Girl",
    "English_Wiselady": "Wise Lady",
}

# 推荐声音（中文）
ZH_VOICES = {
    "Chinese (Mandarin)_Reliable_Executive": "Reliable Executive",
    "Chinese (Mandarin)_News_Anchor": "News Anchor",
    "Chinese (Mandarin)_Mature_Woman": "Mature Woman",
    "Chinese (Mandarin)_Kind-hearted_Antie": "Kind-hearted Antie",
    "Chinese (Mandarin)_Humorous_Elder": "Humorous Elder",
    "Chinese (Mandarin)_Gentleman": "Gentleman",
    "Chinese (Mandarin)_Warm_Bestie": "Warm Bestie",
    "Chinese (Mandarin)_Sweet_Lady": "Sweet Lady",
    "Chinese (Mandarin)_Male_Announcer": "Male Announcer",
    "Chinese (Mandarin)_Female_Announcer": "Female Announcer",
}

# 默认声音
DEFAULT_VOICE = "English_expressive_narrator"
DEFAULT_MODEL = "speech-2.6-hd"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "要转换的文字"},
        "voice": {"type": "string", "description": "声音ID", "default": DEFAULT_VOICE},
        "model": {"type": "string", "description": "模型", "default": DEFAULT_MODEL},
        "speed": {"type": "number", "description": "语速 (0.5-2.0)", "default": 1.0},
        "pitch": {"type": "number", "description": "音调 (-10 to 10)", "default": 0},
        "vol": {"type": "number", "description": "音量 (0.5-2.0)", "default": 1.0},
        "language": {"type": "string", "description": "语言 (auto/en/zh)", "default": "auto"},
        "output_format": {"type": "string", "description": "输出格式 (mp3)", "default": "mp3"}
    },
    "required": ["text"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "audio_path": {"type": "string"},
        "audio_url": {"type": "string"},
        "model": {"type": "string"},
        "voice_id": {"type": "string"},
        "duration_seconds": {"type": "number"},
        "message": {"type": "string"}
    }
}


class VoiceSynthesizerSkill:
    """MiniMax T2A v2 语音合成"""

    name = SKILL_NAME
    description = "将文字转换为语音（MiniMax T2A v2）"
    category = "multimodal"

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        if _adapter:
            cfg = _adapter.get_image_generation_config()  # reuse image config (same API key)
            api_key = api_key or cfg.get("api_key")
        self.api_key = api_key or os.getenv("MINIMAX_API_KEY")
        self.base_url = base_url or MINIMAX_T2A_URL

    def execute(self, params: dict) -> dict:
        text = params.get("text", "")
        if not text:
            return {"success": False, "error": "text is required"}

        if not self.api_key:
            return {"success": False, "error": "MINIMAX_API_KEY not configured"}

        voice_id = params.get("voice", DEFAULT_VOICE)
        model = params.get("model", DEFAULT_MODEL)
        speed = float(params.get("speed", 1.0))
        pitch = float(params.get("pitch", 0))
        vol = float(params.get("vol", 1.0))
        language = params.get("language", "auto")
        output_format = params.get("output_format", "mp3")

        try:
            payload = {
                "model": model,
                "text": text,
                "stream": False,
                "language_boost": language,
                "output_format": output_format,
                "voice_setting": {
                    "voice_id": voice_id,
                    "speed": speed,
                    "pitch": pitch,
                    "vol": vol,
                },
                "audio_setting": {
                    "sample_rate": 32000,
                    "bitrate": 128000,
                    "format": output_format,
                    "channel": 1,
                },
            }

            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                self.base_url,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))

            base_resp = result.get("base_resp", {})
            if base_resp.get("status_code", 0) != 0:
                return {
                    "success": False,
                    "error": f"MiniMax API error: {base_resp.get('status_msg', 'unknown')}",
                }

            data_block = result.get("data", {})
            audio_hex = data_block.get("audio", "")
            extra_info = result.get("extra_info", {})
            audio_length = extra_info.get("audio_length", 0)

            if audio_hex:
                audio_bytes = bytes.fromhex(audio_hex)
                filename = f"voice_{uuid.uuid4().hex[:8]}.mp3"
                filepath = os.path.join(".", filename)
                with open(filepath, "wb") as f:
                    f.write(audio_bytes)
                return {
                    "success": True,
                    "audio_path": filepath,
                    "model": model,
                    "voice_id": voice_id,
                    "duration_seconds": audio_length / 1000.0 if audio_length else 0,
                    "text_length": len(text),
                    "message": f"Audio saved to {filepath} ({audio_length}ms)",
                }

            return {"success": False, "error": f"No audio in response: {result}"}

        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else str(e)
            return {"success": False, "error": f"HTTP {e.code}: {error_body}"}
        except Exception as e:
            return {"success": False, "error": str(e)}


def register(registry):
    """将 Voice Synthesizer Skill 注册到注册表"""
    from core.skill.skill_registry import Skill

    skill_instance = VoiceSynthesizerSkill()

    registry.register(
        Skill(
            name=SKILL_NAME,
            description=skill_instance.description,
            category=skill_instance.category,
            input_schema=INPUT_SCHEMA,
            output_schema=OUTPUT_SCHEMA,
            capabilities=[
                "voice",
                "语音",
                "朗读",
                "文字转语音",
                "TTS",
                "text_to_speech",
            ],
            handler=skill_instance.execute,
        )
    )
