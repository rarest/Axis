"""
Multimodal Skills - 多模态技能集合

包含：
- video_generator: 视频生成
- image_generator: 图片生成
- voice_synthesizer: 语音合成
- vision: 图像/视频分析
"""

import os
import urllib.request
import json
from typing import Optional


class VideoGeneratorSkill:
    """视频生成技能"""
    
    name = "video_generator"
    description = "根据描述生成视频"
    category = "multimodal"
    
    def execute(self, params: dict) -> dict:
        """
        生成视频
        
        Params:
            prompt: str - 视频描述
            duration: int - 时长（秒）
            fps: int - 帧率
        """
        prompt = params.get("prompt", "")
        duration = params.get("duration", 5)
        fps = params.get("fps", 30)
        
        if not prompt:
            return {"success": False, "error": "prompt is required"}
        
        # Phase 1: 返回模拟结果
        # Phase 2: 接入真实视频生成API（如 Runway, Pika, Sora）
        return {
            "success": True,
            "video_url": f"https://video.example.com/generate?prompt={urllib.parse.quote(prompt)}",
            "prompt": prompt,
            "duration": duration,
            "fps": fps,
            "message": "Video generation is simulated in Phase 1. Connect to Runway/Pika/Sora API for real generation.",
            "estimated_time": duration * 2  # 生成预估时间
        }
    
    def get_capabilities(self) -> list:
        return ["video", "生成视频", "制作视频"]


class ImageGeneratorSkill:
    """图片生成技能 - MiniMax Image-01 API"""
    
    name = "image_generator"
    description = "根据描述生成图片（MiniMax Image-01）"
    category = "multimodal"
    
    # MiniMax Image-01 API endpoint
    DEFAULT_BASE_URL = "https://api.minimax.io/v1/image_generation"
    DEFAULT_MODEL = "image-01"
    
    # 支持的宽高比
    ASPECT_RATIOS = {
        "1:1": "1:1",
        "16:9": "16:9",
        "9:16": "9:16",
        "4:3": "4:3",
        "3:4": "3:4",
    }
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key or os.getenv("MINIMAX_API_KEY")
        self.base_url = base_url or self.DEFAULT_BASE_URL
        self.model = model or self.DEFAULT_MODEL
    
    def execute(self, params: dict) -> dict:
        """
        生成图片 (MiniMax Image-01 API)
        
        Params:
            prompt: str - 图片描述
            size: str - 宽高比 (如 "1024x1024" -> "1:1", "1024x768" -> "4:3")
            style: str - 风格 (保留参数，实际由 prompt 控制)
        """
        import base64
        import uuid
        
        prompt = params.get("prompt", "")
        size = params.get("size", "1024x1024")
        
        if not prompt:
            return {"success": False, "error": "prompt is required"}
        
        if not self.api_key:
            return {"success": False, "error": "MINIMAX_API_KEY not configured"}
        
        # 将 size 转换为 aspect_ratio
        # 1024x1024 -> 1:1, 1024x768 -> 4:3, 768x1024 -> 3:4, 1024x576 -> 16:9
        aspect_ratio = self._size_to_aspect_ratio(size)
        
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
            
            # 检查业务错误
            base_resp = result.get("base_resp", {})
            if base_resp.get("status_code") != 0:
                return {
                    "success": False,
                    "error": f"MiniMax API error: {base_resp.get('status_msg', 'unknown')}"
                }
            
            # MiniMax Image-01 返回 data.image_base64 或 data.image_url
            data_block = result.get("data", {})
            image_base64 = data_block.get("image_base64", "")
            image_url = data_block.get("image_url", "")
            
            if image_base64:
                # base64 格式 - 保存为文件
                filename = f"generated_{uuid.uuid4().hex[:8]}.png"
                filepath = os.path.join(".", filename)
                
                with open(filepath, "wb") as f:
                    f.write(base64.b64decode(image_base64))
                
                return {
                    "success": True,
                    "image_path": filepath,
                    "image_base64_prefix": f"data:image/png;base64,{image_base64[:50]}...",
                    "prompt": prompt,
                    "aspect_ratio": aspect_ratio,
                    "message": f"Image saved to {filepath}"
                }
            elif image_url:
                # URL 格式 - 下载并保存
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
            
            return {
                "success": False,
                "error": f"No image in response: {result}"
            }
                
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else str(e)
            return {
                "success": False,
                "error": f"HTTP {e.code}: {error_body}"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def _size_to_aspect_ratio(self, size: str) -> str:
        """将 size 字符串转换为 aspect_ratio"""
        size_map = {
            "1024x1024": "1:1",
            "512x512": "1:1",
            "1024x768": "4:3",
            "768x1024": "3:4",
            "1024x576": "16:9",
            "576x1024": "9:16",
            "1280x720": "16:9",
            "720x1280": "9:16",
        }
        return size_map.get(size, "1:1")
    
    def get_capabilities(self) -> list:
        return ["image", "图片", "生成图片", "画图"]


class VoiceSynthesizerSkill:
    """语音合成技能"""
    
    name = "voice_synthesizer"
    description = "将文字转换为语音"
    category = "multimodal"
    
    def execute(self, params: dict) -> dict:
        """
        文字转语音
        
        Params:
            text: str - 要转换的文字
            voice: str - 语音类型 (default, warm, energetic)
            speed: float - 语速 (0.5 - 2.0)
        """
        text = params.get("text", "")
        voice = params.get("voice", "default")
        speed = params.get("speed", 1.0)
        
        if not text:
            return {"success": False, "error": "text is required"}
        
        # Phase 1: 返回模拟结果
        # Phase 2: 接入 ElevenLabs, Azure TTS, Google TTS
        return {
            "success": True,
            "audio_url": f"https://audio.example.com/tts?text={urllib.parse.quote(text)}",
            "text": text,
            "voice": voice,
            "speed": speed,
            "message": "Voice synthesis is simulated in Phase 1. Connect to ElevenLabs API for real generation."
        }
    
    def get_capabilities(self) -> list:
        return ["voice", "语音", "朗读", "文字转语音", "TTS"]


class VisionSkill:
    """视觉分析技能"""
    
    name = "vision"
    description = "分析图片或视频内容"
    category = "multimodal"
    
    def __init__(self):
        self.api_key = os.getenv("MINIMAX_API_KEY")
    
    def execute(self, params: dict) -> dict:
        """
        分析视觉内容
        
        Params:
            operation: str - operation type (analyze, describe, detect_objects, ocr)
            image_url: str - 图片URL或本地路径
            prompt: str - 分析提示
        """
        operation = params.get("operation", "analyze")
        image_url = params.get("image_url", "")
        prompt = params.get("prompt", "")
        
        if operation == "analyze" or operation == "describe":
            # 图片描述
            return self._analyze_image(prompt or "描述这张图片的内容")
        elif operation == "detect_objects":
            return self._detect_objects(image_url)
        elif operation == "ocr":
            return self._ocr(image_url)
        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}
    
    def _analyze_image(self, prompt: str) -> dict:
        """
        使用 MiniMax Vision API 分析图片
        Phase 2: 实现真实 API 调用
        """
        # Phase 1: 返回模拟分析结果
        return {
            "success": True,
            "description": f"[Simulated] This image contains: {prompt}",
            "prompt": prompt,
            "objects_detected": ["person", "object", "background"],
            "colors": ["blue", "white"],
            "scene": "indoor/outdoor",
            "message": "Vision analysis is simulated in Phase 1. Connect to MiniMax/Claude Vision API for real analysis."
        }
    
    def _detect_objects(self, image_url: str) -> dict:
        """检测图片中的物体"""
        return {
            "success": True,
            "objects": [
                {"label": "person", "confidence": 0.95, "bbox": [100, 100, 200, 300]},
                {"label": "car", "confidence": 0.88, "bbox": [300, 200, 500, 400]}
            ],
            "count": 2,
            "message": "Object detection is simulated in Phase 1."
        }
    
    def _ocr(self, image_url: str) -> dict:
        """光学字符识别"""
        return {
            "success": True,
            "text": "Sample text extracted from image",
            "language": "en",
            "regions": [
                {"text": "Sample text", "bbox": [50, 100, 300, 150]}
            ],
            "message": "OCR is simulated in Phase 1. Connect to Tesseract/Google Vision API for real OCR."
        }
    
    def get_capabilities(self) -> list:
        return ["vision", "分析图片", "图像识别", "OCR", "目标检测"]
