from __future__ import annotations

import os
import time
from typing import Any

import requests


NANO_API_URL = os.getenv("NANO_API_URL", "https://api.evolink.ai/v1/images/generations")
TASK_API_BASE = os.getenv("EVOLINK_TASK_API_BASE", "https://api.evolink.ai/v1/tasks")


class NanoImageError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        raise NanoImageError("GEMINI_API_KEY is not configured")
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def create_nano_image_task(prompt: str, image_urls: list[str], size: str = "1:1", quality: str = "2K") -> dict[str, Any]:
    payload = {
        "model": "gemini-3.1-flash-image-preview",
        "prompt": prompt[:7600],
        "image_urls": image_urls,
        "size": size,
        "quality": quality,
        "model_params": {"thinking_level": "high"},
    }
    response = requests.post(NANO_API_URL, headers=_headers(), json=payload, timeout=60)
    if response.status_code != 200:
        raise NanoImageError(f"{response.status_code}: {response.text}")
    return response.json()


def get_task_detail(task_id: str) -> dict[str, Any]:
    response = requests.get(f"{TASK_API_BASE}/{task_id}", headers=_headers(), timeout=30)
    if response.status_code != 200:
        raise NanoImageError(f"{response.status_code}: {response.text}")
    return response.json()


def wait_for_nano_task(task_id: str, timeout_seconds: int = 360, interval_seconds: int = 5) -> dict[str, Any]:
    deadline = time.time() + timeout_seconds
    last_detail: dict[str, Any] = {}
    while time.time() < deadline:
        detail = get_task_detail(task_id)
        last_detail = detail
        status = detail.get("status")
        if status == "completed":
            return detail
        if status == "failed":
            raise NanoImageError(str(detail.get("error") or detail))
        time.sleep(interval_seconds)
    raise NanoImageError(f"Nano image task timeout: {task_id}, last={last_detail}")


def generate_nano_image(prompt: str, image_urls: list[str]) -> dict[str, Any]:
    created = create_nano_image_task(prompt, image_urls)
    task_id = created.get("id")
    if not task_id:
        raise NanoImageError(f"Nano image task id missing: {created}")
    detail = wait_for_nano_task(task_id)
    result_urls = detail.get("results") or []
    if not result_urls:
        raise NanoImageError(f"Nano image task completed without results: {detail}")
    return {"task_id": task_id, "result_urls": result_urls, "created": created, "detail": detail}
