"""
Roblox TikTok Animator - remote MCP server for Railway.
Requires Python 3.10+ and the packages in requirements.txt.

Railway environment variables:
  KLING_API_KEY       Your private Kling API key.
  MCP_ACCESS_CODE     A private passcode required for every tool call.
  PORT                Set automatically by Railway.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from mcp.server.fastmcp import FastMCP

API_BASE = "https://api-singapore.klingai.com"
MODEL = "kling-4.5-preview"
mcp = FastMCP("Roblox TikTok Animator")


def _check_access(access_code: str) -> None:
    expected = os.environ.get("MCP_ACCESS_CODE", "")
    if not expected:
        raise RuntimeError("MCP_ACCESS_CODE has not been set in Railway Variables.")
    if not access_code or access_code != expected:
        raise PermissionError("Access code is incorrect.")


def _api_request(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    api_key = os.environ.get("KLING_API_KEY")
    if not api_key:
        raise RuntimeError("KLING_API_KEY has not been set in Railway Variables.")

    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        API_BASE + path,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Kling API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Kling API: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("Kling returned an invalid JSON response.") from exc

    if result.get("code", 0) != 0:
        raise RuntimeError(
            f"Kling API error {result.get('code')}: {result.get('message', 'Unknown error')}"
        )
    return result


@mcp.tool()
def create_roblox_tiktok_video(
    access_code: str,
    story_prompt: str,
    duration_seconds: int = 5,
    resolution: str = "480p",
) -> dict[str, Any]:
    """Create a vertical Roblox-inspired 3D video. Generation uses paid Kling credits.

    access_code: The private MCP_ACCESS_CODE set in Railway Variables.
    story_prompt: Describe characters, setting, actions, and story.
    duration_seconds: 3 to 45 seconds.
    resolution: 480p draft or 1080p final.
    """
    _check_access(access_code)
    if not story_prompt or not story_prompt.strip():
        raise ValueError("Please describe the video story.")
    if not 3 <= duration_seconds <= 45:
        raise ValueError("Video length must be from 3 to 45 seconds.")
    if resolution not in ("480p", "1080p"):
        raise ValueError("Resolution must be 480p or 1080p.")

    prompt = (
        "Create a vertical 9:16 short-form 3D animated video. Visual style: "
        "a blocky, toy-like sandbox game world with cubic game avatars, simple "
        "expressive faces, block-style limbs, smooth plastic-like materials, "
        "bright readable colors, detailed game environments, cinematic lighting, "
        "fluid animation and clear staging. Keep each character's clothing, colors, "
        "face, proportions and accessories consistent throughout the video. "
        "Use original characters and environments. Do not use Roblox logos or "
        "existing copyrighted characters. Story: " + story_prompt.strip()
    )

    result = _api_request(
        "POST",
        f"/text-to-video/{MODEL}",
        {
            "prompt": prompt[:52000],
            "settings": {
                "duration": duration_seconds,
                "resolution": resolution,
                "aspect_ratio": "9:16",
            },
            "options": {"watermark_info": {"enabled": False}},
        },
    )
    data = result.get("data", {})
    return {
        "task_id": data.get("id"),
        "status": data.get("status", "submitted"),
        "message": "Video task submitted. Check its status using the task ID.",
        "model": MODEL,
        "duration_seconds": duration_seconds,
        "resolution": resolution,
        "aspect_ratio": "9:16",
        "cost_note": "Kling generation consumes paid credits. Check your Kling account before generating.",
    }


@mcp.tool()
def check_roblox_video_status(access_code: str, task_id: str) -> dict[str, Any]:
    """Check a video task and return its video URL when ready.

    access_code: The private MCP_ACCESS_CODE set in Railway Variables.
    task_id: The task ID returned by create_roblox_tiktok_video.
    """
    _check_access(access_code)
    if not task_id or not task_id.strip():
        raise ValueError("Please provide a task ID.")

    query = urllib.parse.urlencode({"task_ids": task_id.strip()})
    result = _api_request("GET", f"/tasks?{query}")
    tasks = result.get("data", [])
    if not tasks:
        return {"task_id": task_id, "status": "not_found"}

    task = tasks[0]
    videos = [item for item in task.get("outputs", []) if item.get("type") == "video"]
    output: dict[str, Any] = {
        "task_id": task.get("id", task_id),
        "status": task.get("status"),
        "message": task.get("message", ""),
    }
    if videos:
        output["video_url"] = videos[0].get("url")
        output["watermarked_video_url"] = videos[0].get("watermark_url")
        output["duration"] = videos[0].get("duration")
        output["expires_at"] = videos[0].get("expires_at")
        output["note"] = "Save the video promptly. Kling says generated files are cleared after 30 days."
    if task.get("usage"):
        output["usage"] = task["usage"]
    return output


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=port,
        path="/mcp",
    )
