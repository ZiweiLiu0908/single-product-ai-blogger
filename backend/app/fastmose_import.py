from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any

import psycopg
import requests
from psycopg.rows import dict_row


class FastmoseImportError(RuntimeError):
    pass


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    return database_url


def has_frames(video: dict[str, Any]) -> bool:
    frames = video.get("frame_shots")
    return isinstance(frames, list) and len(frames) > 0


def select_fastmose_videos(
    videos: list[dict[str, Any]],
    limit: int = 100,
    min_videos_per_blogger: int = 2,
) -> list[dict[str, Any]]:
    grouped: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for video in videos:
        grouped.setdefault(video["blogger_id"], []).append(video)

    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    for blogger_videos in grouped.values():
        if len(blogger_videos) < min_videos_per_blogger:
            continue
        if len(selected) + min_videos_per_blogger > limit:
            break
        for video in blogger_videos[:min_videos_per_blogger]:
            selected.append(video)
            selected_ids.add(video["video_source_id"])

    remaining = [video for video in videos if video["video_source_id"] not in selected_ids]
    remaining.sort(key=lambda video: (not has_frames(video), -(video.get("view_count") or 0)))
    selected.extend(remaining[: max(0, limit - len(selected))])
    return selected[:limit]


def fetch_fastmose_videos(
    database_url: str,
    limit: int = 100,
    min_videos_per_blogger: int = 2,
) -> list[dict[str, Any]]:
    query = """
    with fast_accounts as (
      select distinct
        a.id as account_id,
        a.account_name,
        a.account_handle,
        a.created_at as account_created_at
      from accounts a
      join account_flags af on af.account_id = a.id
      join flags f on f.id = af.flag_id
      where lower(f.name) = 'fastmose'
        and coalesce(a.hidden, false) = false
    ), bound_bloggers as (
      select
        fa.*,
        tb.id as blogger_id,
        tb.blogger_name,
        tb.blogger_handle
      from fast_accounts fa
      join account_tiktok_bloggers atb on atb.account_id = fa.account_id
      join tiktok_bloggers tb on tb.id = atb.tiktok_blogger_id
    )
    select
      b.account_id::text,
      b.account_name,
      b.account_handle,
      b.blogger_id::text,
      b.blogger_name,
      b.blogger_handle,
      vs.id::text as video_source_id,
      vs.source_url,
      vs.video_url,
      vs.local_video_url,
      vs.local_gcs_video_url,
      vs.thumbnail_url,
      vs.video_title,
      vs.view_count,
      vs.like_count,
      vs.frame_shots,
      vs.media_status,
      vs.created_at
    from bound_bloggers b
    join video_sources vs on vs.tiktok_blogger_id = b.blogger_id
    where coalesce(vs.local_gcs_video_url, vs.local_video_url, vs.video_url, vs.source_url) is not null
    order by
      b.account_created_at desc,
      b.blogger_id,
      case
        when vs.frame_shots is not null and jsonb_array_length(vs.frame_shots) > 0 then 0
        else 1
      end,
      coalesce(vs.view_count, 0) desc
    """
    with psycopg.connect(normalize_database_url(database_url), row_factory=dict_row, connect_timeout=20) as conn:
        rows = [dict(row) for row in conn.execute(query)]
    return select_fastmose_videos(rows, limit, min_videos_per_blogger)


class VideoExtractorClient:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._last_request_at = 0.0

    @property
    def headers(self) -> dict[str, str]:
        return {"X-API-Key": self.api_key, "Content-Type": "application/json"}

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        for attempt in range(4):
            elapsed = time.monotonic() - self._last_request_at
            if elapsed < 0.6:
                time.sleep(0.6 - elapsed)
            response = requests.request(method, url, **kwargs)
            self._last_request_at = time.monotonic()
            if response.status_code != 429:
                return response
            time.sleep(20 * (attempt + 1))
        return response

    def resign(self, url: str, ttl_hours: int = 168) -> str:
        if not url:
            return url
        if not (url.startswith("gs://") or "storage.googleapis.com" in url):
            return url
        response = self.request(
            "POST",
            f"{self.base_url}/api/v1/sign/resign",
            headers=self.headers,
            json={"url": url, "ttl_hours": ttl_hours},
            timeout=30,
        )
        if response.status_code != 200:
            raise FastmoseImportError(f"resign failed: {response.status_code} {response.text}")
        return response.json()["data"]["signed_url"]

    def extract_frames(self, video_url: str, video_source_id: str, max_frames: int = 15) -> tuple[str, list[dict[str, Any]]]:
        response = self.request(
            "POST",
            f"{self.base_url}/api/v1/tasks",
            headers={**self.headers, "Idempotency-Key": f"single-product-fastmose-{video_source_id}"},
            json={
                "video_url": video_url,
                "algorithm": "interval",
                "algorithm_params": {"interval": 1.0, "max_frames": max_frames, "max_seconds": 15},
                "extract_audio": False,
                "upload_video": False,
            },
            timeout=30,
        )
        if response.status_code != 200:
            raise FastmoseImportError(f"extract task create failed: {response.status_code} {response.text}")

        task_id = response.json()["data"]["id"]
        deadline = time.time() + 240
        while time.time() < deadline:
            result = self.request(
                "GET",
                f"{self.base_url}/api/v1/tasks/{task_id}?sign=1",
                headers={"X-API-Key": self.api_key},
                timeout=30,
            )
            if result.status_code != 200:
                raise FastmoseImportError(f"extract task query failed: {result.status_code} {result.text}")
            data = result.json()["data"]
            if data["status"] == "completed":
                return task_id, data.get("frames") or []
            if data["status"] in {"failed", "cancelled"}:
                raise FastmoseImportError(data.get("error_message") or f"extract task {data['status']}")
            time.sleep(3)
        raise FastmoseImportError(f"extract task timeout: {task_id}")

    def prepare_media(
        self,
        video: dict[str, Any],
        extract_missing_frames: bool = True,
        max_frames: int = 15,
    ) -> dict[str, Any]:
        source_video_url = (
            video.get("local_gcs_video_url")
            or video.get("local_video_url")
            or video.get("video_url")
            or video.get("source_url")
            or ""
        )
        raw_frames = video.get("frame_shots") or []
        if raw_frames:
            display_video_url = video.get("source_url") or source_video_url
            frames = [
                {"index": index, "path": frame_url, "url": self.resign(frame_url)}
                for index, frame_url in enumerate(raw_frames[:max_frames])
            ]
            return {"video_url": display_video_url, "frames": frames, "extractor_task_id": None, "frames_source": "existing"}

        signed_video_url = self.resign(source_video_url)

        if not extract_missing_frames:
            return {"video_url": signed_video_url, "frames": [], "extractor_task_id": None, "frames_source": "none"}

        extractor_task_id, frames = self.extract_frames(signed_video_url, video["video_source_id"], max_frames)
        return {
            "video_url": signed_video_url,
            "frames": frames[:max_frames],
            "extractor_task_id": extractor_task_id,
            "frames_source": "extractor",
        }
