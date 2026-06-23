from __future__ import annotations

import mimetypes
import os
import time
from typing import Any

import requests


API_URL = os.getenv(
    "GEMINI_API_URL",
    "https://api.evolink.ai/v1beta/models/gemini-3.1-pro-preview:generateContent",
)


class EvolinkError(RuntimeError):
    pass


def guess_mime(uri: str, fallback: str = "image/jpeg") -> str:
    guessed, _ = mimetypes.guess_type(uri.split("?")[0])
    return guessed or fallback


def extract_text(result: dict[str, Any]) -> str:
    chunks: list[str] = []
    for candidate in result.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            if "text" in part:
                chunks.append(part["text"])
    return "\n".join(chunks).strip()


def extract_images(result: dict[str, Any]) -> list[dict[str, str]]:
    images: list[dict[str, str]] = []
    for candidate in result.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            inline_data = part.get("inlineData") or part.get("inline_data")
            if not inline_data:
                continue
            data = inline_data.get("data")
            if data:
                images.append(
                    {
                        "mime_type": inline_data.get("mimeType") or inline_data.get("mime_type") or "image/png",
                        "data": data,
                    }
                )
    return images


def generate_content(prompt: str, file_uris: list[str] | None = None) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        raise EvolinkError("GEMINI_API_KEY is not configured")

    parts: list[dict[str, Any]] = []
    for uri in file_uris or []:
        parts.append({"fileData": {"mimeType": guess_mime(uri), "fileUri": uri}})
    parts.append({"text": prompt})

    response = None
    retry_statuses = {429, 500, 502, 503, 504, 524}
    for attempt in range(3):
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={"contents": [{"role": "user", "parts": parts}]},
            timeout=180,
        )
        if response.status_code not in retry_statuses:
            break
        if attempt < 2:
            time.sleep(8 * (attempt + 1))
    if response.status_code != 200:
        raise EvolinkError(f"{response.status_code}: {response.text}")
    try:
        raw = response.json()
    except ValueError as exc:
        raise EvolinkError(f"Invalid JSON response: {response.text[:1000]}") from exc
    return {"text": extract_text(raw), "images": extract_images(raw), "raw": raw}
