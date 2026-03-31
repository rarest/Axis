"""
Video Generator Skill - 视频生成

MiniMax Video-01 / Hailuo 视频生成 API 真实实现。
支持文生视频、图生视频、首尾帧视频、角色参考视频。
异步任务模式：创建任务 → 轮询状态 → 获取 file_id → 下载。
"""

import os
import sys
import json
import urllib.request
import urllib.error
from typing import Optional

SKILL_NAME = "video_generator"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
try:
    from integrations.embedding_client import get_skills_adapter
    _adapter = get_skills_adapter()
except Exception:
    _adapter = None

# MiniMax Video Generation API endpoints
MINIMAX_VIDEO_CREATE_URL = "https://api.minimax.io/v1/video_generation"
MINIMAX_VIDEO_QUERY_URL = "https://api.minimax.io/v1/query/video_generation"
MINIMAX_FILE_API_URL = "https://api.minimax.io/v1/files/retrieve"

# 支持的模型
VIDEO_MODELS = {
    "MiniMax-Hailuo-2.3": "Hailuo 2.3 (最新, 推荐)",
    "MiniMax-Hailuo-02": "Hailuo 02",
    "S2V-01": "Subject-to-Video 01",
}

DEFAULT_MODEL = "MiniMax-Hailuo-2.3"
DEFAULT_DURATION = 6
DEFAULT_RESOLUTION = "1080P"

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "prompt": {"type": "string", "description": "视频内容文字描述"},
        "model": {"type": "string", "description": "视频模型", "default": DEFAULT_MODEL},
        "duration": {"type": "integer", "description": "时长（秒）", "default": DEFAULT_DURATION},
        "resolution": {"type": "string", "description": "分辨率", "default": DEFAULT_RESOLUTION},
        "first_frame_image": {"type": "string", "description": "首帧图片URL（图生视频模式）"},
        "last_frame_image": {"type": "string", "description": "尾帧图片URL"},
        "subject_reference": {
            "type": "array",
            "description": "角色参考图片列表",
            "items": {"type": "string"}
        },
        "wait_for_completion": {"type": "boolean", "description": "是否等待生成完成（可能需要2-3分钟）", "default": False}
    },
    "required": ["prompt"]
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "task_id": {"type": "string"},
        "status": {"type": "string"},
        "video_url": {"type": "string"},
        "video_path": {"type": "string"},
        "file_id": {"type": "string"},
        "message": {"type": "string"}
    }
}


class VideoGeneratorSkill:
    """MiniMax 视频生成"""

    name = SKILL_NAME
    description = "根据描述生成视频（MiniMax Video-01 / Hailuo）"
    category = "multimodal"

    def __init__(self, api_key: Optional[str] = None):
        if _adapter:
            cfg = _adapter.get_image_generation_config()
            api_key = api_key or cfg.get("api_key")
        self.api_key = api_key or os.getenv("MINIMAX_API_KEY")

    def execute(self, params: dict) -> dict:
        prompt = params.get("prompt", "")
        if not prompt:
            return {"success": False, "error": "prompt is required"}

        if not self.api_key:
            return {"success": False, "error": "MINIMAX_API_KEY not configured"}

        model = params.get("model", DEFAULT_MODEL)
        duration = params.get("duration", DEFAULT_DURATION)
        resolution = params.get("resolution", DEFAULT_RESOLUTION)
        first_frame_image = params.get("first_frame_image")
        last_frame_image = params.get("last_frame_image")
        subject_reference_urls = params.get("subject_reference", [])
        wait_for_completion = params.get("wait_for_completion", False)

        try:
            # Step 1: 创建视频生成任务
            payload = {
                "model": model,
                "prompt": prompt,
                "duration": duration,
                "resolution": resolution,
            }

            if first_frame_image:
                payload["first_frame_image"] = first_frame_image
            if last_frame_image:
                payload["last_frame_image"] = last_frame_image
            if subject_reference_urls:
                payload["subject_reference"] = [
                    {"type": "character", "image": subject_reference_urls}
                ]

            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                MINIMAX_VIDEO_CREATE_URL,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))

            base_resp = result.get("base_resp", {})
            if base_resp.get("status_code", 0) != 0:
                return {
                    "success": False,
                    "error": f"MiniMax API error: {base_resp.get('status_msg', 'unknown')}",
                }

            task_id = result.get("task_id")
            if not task_id:
                return {"success": False, "error": f"No task_id in response: {result}"}

            # 如果不等待完成，直接返回 task_id
            if not wait_for_completion:
                return {
                    "success": True,
                    "task_id": task_id,
                    "status": "pending",
                    "message": (
                        f"Video generation task created. "
                        f"Use task_id={task_id} to poll status at "
                        f"GET {MINIMAX_VIDEO_QUERY_URL}?task_id={task_id}"
                    ),
                    "query_url": f"{MINIMAX_VIDEO_QUERY_URL}?task_id={task_id}",
                }

            # Step 2: 轮询等待完成
            status_result = self._poll_task_status(task_id)
            if not status_result["success"]:
                return status_result

            file_id = status_result.get("file_id")
            video_url = status_result.get("video_url")

            if file_id and not video_url:
                # 获取下载链接
                video_url = self._get_file_url(file_id)

            return {
                "success": True,
                "task_id": task_id,
                "status": "completed",
                "file_id": file_id,
                "video_url": video_url,
                "message": f"Video generated successfully: {video_url}",
            }

        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else str(e)
            return {"success": False, "error": f"HTTP {e.code}: {error_body}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _poll_task_status(self, task_id: str, max_wait_seconds: int = 300) -> dict:
        """轮询视频任务状态，最长等待5分钟"""
        import time

        interval = 10  # 每10秒轮询一次
        elapsed = 0

        while elapsed < max_wait_seconds:
            try:
                query_url = f"{MINIMAX_VIDEO_QUERY_URL}?task_id={task_id}"
                req = urllib.request.Request(
                    query_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    method="GET",
                )

                with urllib.request.urlopen(req, timeout=30) as response:
                    result = json.loads(response.read().decode("utf-8"))

                base_resp = result.get("base_resp", {})
                if base_resp.get("status_code", 0) != 0:
                    return {
                        "success": False,
                        "error": f"Query failed: {base_resp.get('status_msg', 'unknown')}",
                    }

                # 解析状态
                status = result.get("status", "")
                data = result.get("data", {})

                if status == "Success":
                    file_id = data.get("file_id", "")
                    video_url = data.get("video_url", "")
                    return {
                        "success": True,
                        "status": "Success",
                        "file_id": file_id,
                        "video_url": video_url,
                    }
                elif status in ("Pending", "Processing", "Queueing"):
                    elapsed += interval
                    time.sleep(interval)
                else:
                    return {
                        "success": False,
                        "error": f"Unexpected status '{status}': {result}",
                    }

            except Exception as e:
                return {"success": False, "error": f"Polling error: {str(e)}"}

        return {
            "success": False,
            "error": f"Timeout after {max_wait_seconds}s. Task still pending. Poll manually with task_id={task_id}",
        }

    def _get_file_url(self, file_id: str) -> str:
        """通过 file_id 获取文件下载链接"""
        try:
            query_url = f"{MINIMAX_FILE_API_URL}?file_id={file_id}"
            req = urllib.request.Request(
                query_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                method="GET",
            )

            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))

            base_resp = result.get("base_resp", {})
            if base_resp.get("status_code", 0) != 0:
                return ""

            data = result.get("data", {})
            return data.get("file_url", "")

        except Exception:
            return ""


def register(registry):
    """将 Video Generator Skill 注册到注册表"""
    from core.skill.skill_registry import Skill

    skill_instance = VideoGeneratorSkill()

    registry.register(
        Skill(
            name=SKILL_NAME,
            description=skill_instance.description,
            category=skill_instance.category,
            input_schema=INPUT_SCHEMA,
            output_schema=OUTPUT_SCHEMA,
            capabilities=["video", "视频", "生成视频", "制作视频", "视频生成"],
            handler=skill_instance.execute,
        )
    )
