from __future__ import annotations

import json
import os
import re
import shutil
import uuid
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
import psycopg
from bs4 import BeautifulSoup
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

from .evolink import EvolinkError, generate_content
from .fastmose_import import FastmoseImportError, VideoExtractorClient, fetch_fastmose_videos
from .nano_image import NanoImageError, generate_nano_image
from .prompt_store import PromptStore
from .storage import TaskStore, new_id, video_count_for_creator_count


ROOT_DIR = Path(os.getenv("APP_ROOT", Path(__file__).resolve().parents[2])).resolve()


class PromptUpdate(BaseModel):
    content: str


class CompleteUpdate(BaseModel):
    is_search_completed: bool = True


class RemixRequest(BaseModel):
    reference_image_urls: list[str] = []
    candidate_count: int = 5


class SelectRemixRequest(BaseModel):
    candidate_image_urls: list[str] = []
    manual_selected_image: str | None = None


class AvatarRequest(BaseModel):
    selected_image_url: str | None = None


class ProfileRequest(BaseModel):
    selected_image_url: str | None = None


class FastmoseImportRequest(BaseModel):
    limit: int = 100
    videos_per_product: int = 10
    min_videos_per_original_blogger: int = 2
    max_frames: int = 5
    overwrite: bool = True
    extract_missing_frames: bool = True


def get_data_dir() -> Path:
    return Path(os.getenv("DATA_DIR", ROOT_DIR / "data")).resolve()


def get_prd_path() -> Path:
    return Path(os.getenv("PRD_PATH", ROOT_DIR / "单品带货品牌号创建模块PRD.md")).resolve()


def public_url(request: Request, path: str) -> str:
    base = os.getenv("PUBLIC_BASE_URL") or str(request.base_url).rstrip("/")
    return f"{base}{path}"


def safe_name(name: str) -> str:
    stem = Path(name).stem[:60] or "file"
    suffix = Path(name).suffix[:16]
    return f"{stem}_{uuid.uuid4().hex[:8]}{suffix}"


def save_upload(upload_dir: Path, upload: UploadFile) -> str:
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = safe_name(upload.filename or "upload.bin")
    target = upload_dir / filename
    with target.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return filename


def extractor_client_from_env() -> VideoExtractorClient | None:
    extractor_key = os.getenv("VIDEO_EXTRACTOR_API_KEY")
    if not extractor_key:
        return None
    extractor_base = os.getenv("VIDEO_EXTRACTOR_API_BASE", "http://8.232.221.16")
    return VideoExtractorClient(extractor_base, extractor_key)


def extract_uploaded_video_frames(request: Request, task_id: str, video_path: str, video_id: str, max_frames: int = 5) -> dict[str, Any]:
    extractor = extractor_client_from_env()
    if not extractor:
        return {"frames": [], "frames_source": "not_configured", "extractor_task_id": None, "frame_error": ""}
    video_url = public_url(request, video_path) if video_path.startswith("/") else video_path
    try:
        extractor_task_id, frames = extractor.extract_frames(video_url, video_id, max_frames=max_frames)
        return {
            "frames": frames[:max_frames],
            "frames_source": "extractor",
            "extractor_task_id": extractor_task_id,
            "frame_error": "",
        }
    except Exception as exc:
        return {"frames": [], "frames_source": "extract_failed", "extractor_task_id": None, "frame_error": str(exc)}


def task_upload_dir(task_id: str) -> Path:
    return get_data_dir() / "uploads" / task_id


def uploads_path(task_id: str, filename: str) -> str:
    return f"/uploads/{task_id}/{filename}"


def generated_task_dir(task_id: str) -> Path:
    return get_data_dir() / "generated" / task_id


def generated_path(task_id: str, filename: str) -> str:
    return f"/generated/{task_id}/{filename}"


def public_asset_url(path: str) -> str:
    base = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    if base and path.startswith("/"):
        return f"{base}{path}"
    return path


def extension_for_mime(mime_type: str) -> str:
    return {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }.get(mime_type.lower(), ".png")


def save_generated_images(task_id: str, images: list[dict[str, str]], prefix: str) -> list[str]:
    if not images:
        return []
    output_dir = generated_task_dir(task_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    urls: list[str] = []
    for index, image in enumerate(images, start=1):
        mime_type = image.get("mime_type", "image/png")
        filename = f"{prefix}_{uuid.uuid4().hex[:8]}_{index}{extension_for_mime(mime_type)}"
        target = output_dir / filename
        target.write_bytes(base64.b64decode(image["data"]))
        urls.append(public_asset_url(generated_path(task_id, filename)))
    return urls


def save_remote_image(task_id: str, image_url: str, prefix: str) -> str:
    response = requests.get(image_url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    mime_type = response.headers.get("Content-Type", "image/jpeg").split(";")[0]
    output_dir = generated_task_dir(task_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{prefix}_{uuid.uuid4().hex[:8]}{extension_for_mime(mime_type)}"
    target = output_dir / filename
    target.write_bytes(response.content)
    return public_asset_url(generated_path(task_id, filename))


def save_remote_images(task_id: str, image_urls: list[str], prefix: str) -> list[str]:
    saved = []
    for index, image_url in enumerate(image_urls, start=1):
        try:
            saved.append(save_remote_image(task_id, image_url, f"{prefix}_{index}"))
        except Exception:
            saved.append(image_url)
    return saved


def make_reference_contact_sheet(task_id: str, image_urls: list[str]) -> str:
    output_dir = generated_task_dir(task_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 320, 420
    margin = 16
    sheet = Image.new("RGB", (tile_w * len(image_urls) + margin * (len(image_urls) + 1), tile_h + margin * 2), "white")
    for index, image_url in enumerate(image_urls):
        response = requests.get(image_url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        response.raise_for_status()
        temp_path = output_dir / f"ref_tmp_{uuid.uuid4().hex[:8]}"
        temp_path.write_bytes(response.content)
        try:
            image = Image.open(temp_path).convert("RGB")
            image.thumbnail((tile_w, tile_h))
            tile = Image.new("RGB", (tile_w, tile_h), (242, 245, 249))
            x = (tile_w - image.width) // 2
            y = (tile_h - image.height) // 2
            tile.paste(image, (x, y))
            sheet.paste(tile, (margin + index * (tile_w + margin), margin))
        finally:
            temp_path.unlink(missing_ok=True)
    filename = f"remix_reference_sheet_{uuid.uuid4().hex[:8]}.jpg"
    target = output_dir / filename
    sheet.save(target, format="JPEG", quality=92)
    return public_asset_url(generated_path(task_id, filename))


def nano_four_panel_prompt(base_prompt: str, index: int, total: int, feature_context: str = "") -> str:
    return (
        base_prompt
        + "\n\n【本次 Nano 调用补充】"
        + "\n你收到的是一张横向 contact sheet，里面从左到右包含 5 张参考人脸图。"
        + "\n请把 contact sheet 中的 5 张人脸视为 5 个平等参考来源，不要只选其中一张。"
        + ("\n\n【Step 3 JSON 特征输入】\n" + feature_context if feature_context else "")
        + ("\n\n【身材强约束】四格中的人物身材比例、体态、胸腰臀腿侧面轮廓必须符合 Step 3 JSON 里的“身材特征”，尤其是 body_frame 与 body_build 两个维度。参考图只提供人脸与气质来源，不能忽略或弱化身材特征。" if feature_context else "")
        + f"\n本次需要生成 Candidate {index}/{total}：输出 1 张全新的 2×2 人脸四拼图候选图。"
        + "\n同一个任务会调用 5 次生成 5 张候选，因此本次只输出一张候选四拼图。"
    )


def find_item(task: dict[str, Any], product_id: str) -> dict[str, Any]:
    for item in task["items"]:
        if item["product_id"] == product_id:
            return item
    raise HTTPException(status_code=404, detail="Product not found")


def parse_json_or_text(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:
        return text


def extract_urls_from_value(value: Any) -> list[str]:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return list(dict.fromkeys(re.findall(r"https?://[^\s\"'<>]+", text)))


CJK_RE = re.compile(r"[\u3400-\u9fff]")


def contains_cjk(value: Any) -> bool:
    return bool(CJK_RE.search(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)))


def profile_needs_english_retry(profile: Any) -> bool:
    if not isinstance(profile, dict):
        return True
    name = str(profile.get("博主名称", ""))
    signature = str(profile.get("博主签名", ""))
    return "_" in name or contains_cjk(name) or contains_cjk(signature)


def is_http_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def first_http_url(values: list[Any]) -> str | None:
    for value in values:
        if is_http_url(value):
            return value
    return None


def remix_candidate_urls(task: dict[str, Any]) -> list[str]:
    urls = [
        candidate.get("candidate_image_url")
        for candidate in task.get("remix_candidates", []) or []
        if candidate.get("candidate_image_url")
    ]
    remix_result = task.get("remix_result") or {}
    urls.extend(remix_result.get("candidate_image_urls") or [])
    return [url for url in dict.fromkeys(urls) if is_http_url(url)]


def selected_candidate_url_from_ai(selected: Any, candidate_urls: list[str]) -> str:
    if not candidate_urls:
        return ""
    if isinstance(selected, dict):
        selected_image = selected.get("selected_image")
        if is_http_url(selected_image):
            return selected_image
        text = json.dumps(selected, ensure_ascii=False)
    else:
        text = str(selected)

    for pattern in (
        r"(?:candidate|Candidate|候选|第|图片|image|Image)\s*#?\s*[_-]?\s*(\d+)",
        r"\b(\d+)\b",
    ):
        for match in re.finditer(pattern, text):
            index = int(match.group(1))
            if 1 <= index <= len(candidate_urls):
                return candidate_urls[index - 1]
    return candidate_urls[0]


def selected_image_for_task(task: dict[str, Any], requested: str | None = None) -> str | None:
    selected = (task.get("selected_remix") or {}).get("selected_image")
    remix_result = task.get("remix_result") or {}
    candidates: list[Any] = [
        requested,
        selected,
    ]
    if selected and not is_http_url(selected):
        candidates.extend(remix_candidate_urls(task))
    candidates.extend(remix_result.get("selected_image_urls") or [])
    return first_http_url(candidates)


def normalize_selected_image(task: dict[str, Any], selected: str | None) -> None:
    if selected and not is_http_url((task.get("selected_remix") or {}).get("selected_image")):
        task.setdefault("selected_remix", {})["selected_image"] = selected
        task["selected_remix"]["fallback_reason"] = "invalid selected_image was replaced with a valid candidate URL"


def summary_feature_payload(task: dict[str, Any], include_face: bool = True) -> dict[str, Any]:
    summary = parse_classification_result(task.get("summary_result"))
    old_combined = str(summary.get("高表现视频人设人脸特征") or "")
    payload = {
        "人设特征": str(summary.get("人设特征") or old_combined),
        "身材特征": summary.get("身材特征") or "",
    }
    if include_face:
        payload["人脸特征"] = str(summary.get("人脸特征") or old_combined)
    return payload


def summary_feature_text(task: dict[str, Any], include_face: bool = True) -> str:
    return json.dumps(summary_feature_payload(task, include_face=include_face), ensure_ascii=False, indent=2)


def client_task(task: dict[str, Any]) -> dict[str, Any]:
    payload = json.loads(json.dumps(task, ensure_ascii=False))
    for key in (
        "summary_batches",
        "summary_raw",
        "selected_remix_raw",
        "avatar_raw",
        "profile_raw",
    ):
        payload.pop(key, None)
    for item in payload.get("items", []):
        for video in item.get("videos", []):
            video.pop("classification_raw", None)
    for candidate in payload.get("remix_candidates", []) or []:
        candidate.pop("raw", None)
    return payload


def video_frame_uris(video: dict[str, Any]) -> list[str]:
    frames = video.get("frames") or video.get("frame_shots") or []
    uris: list[str] = []
    for frame in frames:
        if isinstance(frame, dict):
            uri = frame.get("url") or frame.get("path")
        else:
            uri = frame
        if uri:
            uris.append(uri)
    return uris


def representative_video_photo(request: Request, video: dict[str, Any]) -> str:
    frames = public_media_uris(request, video_frame_uris(video))
    if frames:
        return frames[len(frames) // 2]
    return public_media_uris(request, [video["video_file"]])[0]


def public_media_uris(request: Request, uris: list[str]) -> list[str]:
    return [public_url(request, uri) if isinstance(uri, str) and uri.startswith("/") else uri for uri in uris]


def task_videos(task: dict[str, Any]) -> list[dict[str, Any]]:
    return [video for item in task.get("items", []) for video in item.get("videos", [])]


def get_step2_concurrency() -> int:
    try:
        value = int(os.getenv("STEP2_GEMINI_CONCURRENCY", "50"))
    except ValueError:
        value = 50
    return max(1, min(value, 50))


def get_step3_image_batch_size() -> int:
    try:
        value = int(os.getenv("STEP3_IMAGE_BATCH_SIZE", "5"))
    except ValueError:
        value = 5
    return max(1, min(value, 5))


def get_step3_concurrency() -> int:
    try:
        value = int(os.getenv("STEP3_GEMINI_CONCURRENCY", "6"))
    except ValueError:
        value = 6
    return max(1, min(value, 12))


def truncate_text(value: Any, limit: int = 2000) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "...[truncated]"


def step3_batch_prompt(base_prompt: str, batch_units: list[dict[str, Any]], label: str) -> str:
    return (
        base_prompt
        + f"\n\n{label}\n"
        + "请只基于本次输入数据和本次随请求发送的图片，输出表现力好的视频人设与候选截图；不要输出过程分析。\n\n输入数据：\n"
        + json.dumps(batch_units, ensure_ascii=False)
    )


CLASSIFICATION_FIELDS = [
    "gender_or_sexuality_classification",
    "age_range_classification",
    "visual_ethnicity_classification",
    "body_type_classification",
    "height_impression_classification",
    "special_body_parts_classification",
    "consumption_tier_classification",
    "temperament_psychology_classification",
    "social_identity_classification",
    "occasion_classification",
]


def parse_classification_result(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        return {}
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}


def step3_all_units_prompt(base_prompt: str, units: list[dict[str, Any]]) -> str:
    return (
        base_prompt
        + "\n\n以下是本次任务的视频 unit 数据。每个视频只选择 1 张代表图片，所有 photos 对应的图片已随本次请求一次性上传给 Gemini。"
        + "请只基于本次输入数据和本次随请求发送的全部图片进行分析，不要使用外部信息，不要输出过程分析。"
        + "人设特征、人脸特征、身材特征都只能保留一种最突出、表现最好或占比最高的主导类型，不要输出 A 或 B 这类并列结果。"
        + "身材特征必须拆成 body_frame 与 body_build 两个维度：body_frame 只能选 petite、average、tall；body_build 只能选 slim、average、curvy、plus。\n\n输入数据：\n"
        + json.dumps(units, ensure_ascii=False)
    )


def step3_attempt_limits(total: int) -> list[int]:
    candidates = [total, 60, 50, 40, 30, 20, 15, 10, 5, 3, 2]
    limits: list[int] = []
    for candidate in candidates:
        limit = min(total, candidate)
        if limit > 0 and limit not in limits:
            limits.append(limit)
    if total == 1 and 1 not in limits:
        limits.append(1)
    return limits


def select_step3_units(units: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    if len(units) <= limit:
        return units

    groups: dict[str, list[dict[str, Any]]] = {}
    for unit in units:
        groups.setdefault(str(unit.get("product_id") or ""), []).append(unit)

    for group in groups.values():
        group.sort(key=lambda unit: int(unit.get("view") or 0), reverse=True)

    product_ids = sorted(
        groups.keys(),
        key=lambda product_id: int(groups[product_id][0].get("view") or 0) if groups[product_id] else 0,
        reverse=True,
    )
    selected: list[dict[str, Any]] = []
    while len(selected) < limit and any(groups.values()):
        for product_id in product_ids:
            if groups[product_id]:
                selected.append(groups[product_id].pop(0))
                if len(selected) >= limit:
                    break
    return selected


def step3_fallback_result(batch_units: list[dict[str, Any]], photos: list[str], error: Exception) -> dict[str, Any]:
    return {
        "fallback_used": True,
        "error": truncate_text(str(error), 1200),
        "video_ids": [unit["id"] for unit in batch_units],
        "photo_count": len(photos),
        "classification_inputs": [
            {
                "id": unit["id"],
                "view": unit["view"],
                "photos": unit["photos"],
                "classification": unit.get("classification"),
            }
            for unit in batch_units
        ],
    }


def run_step3_image_batch(
    base_prompt: str,
    batch_units: list[dict[str, Any]],
    photos: list[str],
    label: str,
) -> dict[str, Any]:
    try:
        result = generate_content(step3_batch_prompt(base_prompt, batch_units, label), photos)
        return {"mode": "batch", "result": parse_json_or_text(result["text"])}
    except Exception as exc:
        if len(batch_units) > 1:
            midpoint = len(batch_units) // 2
            left_units = batch_units[:midpoint]
            right_units = batch_units[midpoint:]
            children = [
                run_step3_image_batch(
                    base_prompt,
                    left_units,
                    list(dict.fromkeys(photo for unit in left_units for photo in unit["photos"])),
                    f"{label}，自动拆分 A",
                ),
                run_step3_image_batch(
                    base_prompt,
                    right_units,
                    list(dict.fromkeys(photo for unit in right_units for photo in unit["photos"])),
                    f"{label}，自动拆分 B",
                ),
            ]
            return {"mode": "split_by_video", "children": children}

        if len(photos) > 1:
            photo_results = []
            for index, photo in enumerate(photos):
                try:
                    result = generate_content(
                        step3_batch_prompt(base_prompt, [{**batch_units[0], "photos": [photo]}], f"{label}，单图 {index + 1}/{len(photos)}"),
                        [photo],
                    )
                    photo_results.append({"photo": photo, "result": parse_json_or_text(result["text"])})
                except Exception as photo_exc:
                    photo_results.append({"photo": photo, "result": step3_fallback_result(batch_units, [photo], photo_exc)})
            return {"mode": "split_by_photo", "results": photo_results}

        return {"mode": "fallback", "result": step3_fallback_result(batch_units, photos, exc)}


def step3_fallback_summary(batch_results: list[dict[str, Any]], units: list[dict[str, Any]], error: Exception) -> dict[str, Any]:
    urls = extract_urls_from_value(batch_results)
    if not urls:
        urls = list(dict.fromkeys(photo for unit in units for photo in unit["photos"]))
    return {
        "人设特征": "最终汇总调用失败，已保留输入 unit 和图片供调试。",
        "人脸特征": "",
        "身材特征": {
            "body_frame": {"label": "", "description": ""},
            "body_build": {"label": "", "description": ""},
            "body_summary": "",
        },
        "5个表现好的视频截图名称": urls[:5],
        "fallback_error": truncate_text(str(error), 1200),
    }


def step_progress(
    task: dict[str, Any],
    key: str,
    status: str,
    processed: int,
    total: int,
    message: str = "",
) -> None:
    workflow = task.setdefault("workflow", {})
    workflow[key] = {
        "status": status,
        "processed": processed,
        "total": total,
        "message": message,
    }


def scrape_brand_images(brand_link: str, limit: int = 10) -> list[str]:
    response = requests.get(brand_link, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    urls: list[str] = []

    for meta in soup.select('meta[property="og:image"], meta[name="twitter:image"]'):
        content = meta.get("content")
        if content:
            urls.append(urljoin(brand_link, content))
    for image in soup.find_all("img"):
        src = image.get("src") or image.get("data-src")
        if src:
            urls.append(urljoin(brand_link, src))

    deduped: list[str] = []
    seen = set()
    for url in urls:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or url in seen:
            continue
        seen.add(url)
        deduped.append(url)
        if len(deduped) >= limit:
            break
    return deduped


def create_app() -> FastAPI:
    app = FastAPI(title="单品带货品牌号创建系统")
    data_dir = get_data_dir()
    upload_root = data_dir / "uploads"
    generated_root = data_dir / "generated"
    static_dir = ROOT_DIR / "static"
    prompt_store = PromptStore(data_dir, get_prd_path())
    task_store = TaskStore(data_dir)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    upload_root.mkdir(parents=True, exist_ok=True)
    generated_root.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=upload_root), name="uploads")
    app.mount("/generated", StaticFiles(directory=generated_root), name="generated")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/prompts")
    def list_prompts() -> dict[str, Any]:
        return {"prompts": prompt_store.list()}

    @app.put("/api/prompts/{key}")
    def update_prompt(key: str, payload: PromptUpdate) -> dict[str, Any]:
        try:
            return {"prompt": prompt_store.update(key, payload.content)}
        except KeyError:
            raise HTTPException(status_code=404, detail="Prompt not found")

    @app.post("/api/prompts/reset")
    def reset_prompts() -> dict[str, Any]:
        return {"prompts": prompt_store.reset()}

    @app.get("/api/tasks")
    def list_tasks() -> dict[str, Any]:
        return {"tasks": [client_task(task) for task in task_store.list()]}

    @app.post("/api/tasks")
    async def create_task(
        creator_count: int = Form(1),
        brand_link: str | None = Form(None),
        product_images: list[UploadFile] | None = File(None),
    ) -> dict[str, Any]:
        if creator_count < 1:
            raise HTTPException(status_code=400, detail="creator_count must be >= 1")

        task_id = new_id("task")
        upload_dir = task_upload_dir(task_id)
        items: list[dict[str, Any]] = []

        for upload in product_images or []:
            filename = save_upload(upload_dir, upload)
            items.append(
                {
                    "product_id": new_id("product"),
                    "product_image": uploads_path(task_id, filename),
                    "is_search_completed": False,
                    "videos": [],
                }
            )

        if brand_link and not items:
            for image_url in scrape_brand_images(brand_link, 10):
                items.append(
                    {
                        "product_id": new_id("product"),
                        "product_image": image_url,
                        "is_search_completed": False,
                        "videos": [],
                    }
                )

        if not items:
            raise HTTPException(status_code=400, detail="Upload product images or provide brand_link")

        task = {
            "id": task_id,
            "creator_count": creator_count,
            "search_video_count_per_product": video_count_for_creator_count(creator_count),
            "brand_link": brand_link or "",
            "items": items,
            "summary_result": None,
            "remix_candidates": [],
            "selected_remix": None,
            "avatar_result": None,
            "profile_result": None,
        }
        return {"task": client_task(task_store.save(task))}

    @app.get("/api/tasks/{task_id}")
    def get_task(task_id: str) -> dict[str, Any]:
        try:
            return {"task": client_task(task_store.get(task_id))}
        except KeyError:
            raise HTTPException(status_code=404, detail="Task not found")

    @app.delete("/api/tasks/{task_id}")
    def delete_task(task_id: str) -> dict[str, str]:
        task_store.delete(task_id)
        shutil.rmtree(task_upload_dir(task_id), ignore_errors=True)
        return {"status": "deleted"}

    @app.post("/api/tasks/{task_id}/products/{product_id}/videos")
    async def add_video(
        request: Request,
        task_id: str,
        product_id: str,
        view: int = Form(...),
        video_file: UploadFile = File(...),
    ) -> dict[str, Any]:
        task = task_store.get(task_id)
        item = find_item(task, product_id)
        filename = save_upload(task_upload_dir(task_id), video_file)
        video_id = new_id("video")
        video_path = uploads_path(task_id, filename)
        frame_payload = extract_uploaded_video_frames(request, task_id, video_path, video_id, max_frames=5)
        item["videos"].append({
            "video_id": video_id,
            "video_file": video_path,
            "view": view,
            "classification_result": None,
            **frame_payload,
        })
        task_store.save(task)
        return {"item": item}

    @app.post("/api/tasks/{task_id}/products/{product_id}/videos/batch")
    async def add_videos_batch(
        request: Request,
        task_id: str,
        product_id: str,
        views: list[int] = Form(...),
        video_files: list[UploadFile] = File(...),
    ) -> dict[str, Any]:
        if len(video_files) > 10:
            raise HTTPException(status_code=400, detail="Each product supports at most 10 videos per save")
        if len(views) != len(video_files):
            raise HTTPException(status_code=400, detail="views count must match video_files count")
        task = task_store.get(task_id)
        item = find_item(task, product_id)
        step_progress(task, "step1", "running", 0, len(video_files), f"正在保存 {product_id} 的视频并抽帧")
        task_store.save(task)

        new_videos = []
        for index, upload in enumerate(video_files):
            filename = save_upload(task_upload_dir(task_id), upload)
            video_id = new_id("video")
            video_path = uploads_path(task_id, filename)
            frame_payload = extract_uploaded_video_frames(request, task_id, video_path, video_id, max_frames=5)
            video = {
                "video_id": video_id,
                "video_file": video_path,
                "view": int(views[index] or 0),
                "classification_result": None,
                **frame_payload,
            }
            item["videos"].append(video)
            new_videos.append(video)
            step_progress(task, "step1", "running", index + 1, len(video_files), f"正在保存 {product_id} 的视频并抽帧")
            task_store.save(task)

        item["is_search_completed"] = len(item["videos"]) >= task.get("search_video_count_per_product", 10)
        step_progress(task, "step1", "completed", len(new_videos), len(video_files), f"{product_id} 视频已保存并完成抽帧")
        task_store.save(task)
        return {"task": client_task(task), "item": item, "videos": new_videos}

    @app.patch("/api/tasks/{task_id}/products/{product_id}/complete")
    def update_complete(task_id: str, product_id: str, payload: CompleteUpdate) -> dict[str, Any]:
        task = task_store.get(task_id)
        item = find_item(task, product_id)
        item["is_search_completed"] = payload.is_search_completed
        task_store.save(task)
        return {"item": item}

    @app.post("/api/tasks/{task_id}/import-fastmose-videos")
    def import_fastmose_videos(task_id: str, payload: FastmoseImportRequest) -> dict[str, Any]:
        task = task_store.get(task_id)
        if payload.limit < 1 or payload.videos_per_product < 1:
            raise HTTPException(status_code=400, detail="limit and videos_per_product must be >= 1")
        if not task.get("items"):
            raise HTTPException(status_code=400, detail="Task has no product items")

        database_url = os.getenv("ECHO_MATRIX_DATABASE_URL") or os.getenv("DATABASE_URL")
        extractor_key = os.getenv("VIDEO_EXTRACTOR_API_KEY")
        extractor_base = os.getenv("VIDEO_EXTRACTOR_API_BASE", "http://8.232.221.16")
        if not database_url:
            raise HTTPException(status_code=400, detail="ECHO_MATRIX_DATABASE_URL is not configured")
        if not extractor_key:
            raise HTTPException(status_code=400, detail="VIDEO_EXTRACTOR_API_KEY is not configured")

        target_limit = min(payload.limit, len(task["items"]) * payload.videos_per_product)
        step_progress(task, "step1", "running", 0, target_limit, "正在导入 fastmose 视频并抽帧")
        task_store.save(task)
        try:
            source_videos = fetch_fastmose_videos(
                database_url,
                limit=target_limit,
                min_videos_per_blogger=payload.min_videos_per_original_blogger,
            )
            extractor = VideoExtractorClient(extractor_base, extractor_key)
            imported_videos = []
            for source in source_videos:
                media = extractor.prepare_media(
                    source,
                    extract_missing_frames=payload.extract_missing_frames,
                    max_frames=payload.max_frames,
                )
                imported_videos.append(
                    {
                        "video_id": new_id("video"),
                        "video_file": media["video_url"],
                        "source_url": source.get("source_url"),
                        "source_video_id": source["video_source_id"],
                        "view": int(source.get("view_count") or 0),
                        "like_count": int(source.get("like_count") or 0),
                        "thumbnail_url": source.get("thumbnail_url"),
                        "video_title": source.get("video_title"),
                        "source_blogger": {
                            "blogger_id": source["blogger_id"],
                            "name": source.get("blogger_name"),
                            "handle": source.get("blogger_handle"),
                        },
                        "fastmose_account": {
                            "account_id": source["account_id"],
                            "name": source.get("account_name"),
                            "handle": source.get("account_handle"),
                        },
                        "frames": media["frames"],
                        "frames_source": media["frames_source"],
                        "extractor_task_id": media["extractor_task_id"],
                        "classification_result": None,
                    }
                )
                step_progress(task, "step1", "running", len(imported_videos), target_limit, "正在导入 fastmose 视频并抽帧")
                task_store.save(task)
        except (FastmoseImportError, psycopg.Error, requests.RequestException) as exc:
            step_progress(task, "step1", "failed", len(task_videos(task)), target_limit, str(exc))
            task_store.save(task)
            raise HTTPException(status_code=502, detail=str(exc))

        if payload.overwrite:
            for item in task["items"]:
                item["videos"] = []
                item["is_search_completed"] = False

        for index, video in enumerate(imported_videos):
            product_index = index // payload.videos_per_product
            if product_index >= len(task["items"]):
                break
            task["items"][product_index]["videos"].append(video)

        for item in task["items"]:
            item["is_search_completed"] = len(item["videos"]) >= payload.videos_per_product

        task["fastmose_import_result"] = {
            "requested_limit": payload.limit,
            "imported_count": len(imported_videos),
            "videos_per_product": payload.videos_per_product,
            "original_blogger_count": len({video["source_blogger"]["blogger_id"] for video in imported_videos}),
            "existing_frame_count": sum(1 for video in imported_videos if video["frames_source"] == "existing"),
            "extracted_frame_count": sum(1 for video in imported_videos if video["frames_source"] == "extractor"),
        }
        step_progress(task, "step1", "completed", len(imported_videos), target_limit, "fastmose 视频已导入并完成抽帧")
        task_store.save(task)
        return {"task": client_task(task), "import_result": task["fastmose_import_result"]}

    @app.post("/api/tasks/{task_id}/analyze-videos")
    def analyze_videos(task_id: str, request: Request) -> dict[str, Any]:
        task = task_store.get(task_id)
        prompt = prompt_store.get("prompt_1")
        videos = task_videos(task)
        total = len(videos)
        processed = sum(1 for video in videos if video.get("classification_result"))
        analyzed = 0
        concurrency = get_step2_concurrency()
        targets: list[tuple[dict[str, Any], list[str]]] = []
        for video in videos:
            if video.get("classification_result"):
                continue
            frame_uris = public_media_uris(request, video_frame_uris(video))
            uris = frame_uris or [public_url(request, video["video_file"]) if video["video_file"].startswith("/") else video["video_file"]]
            targets.append((video, uris))

        step_progress(task, "step2", "running", processed, total, f"正在进行单视频人设层分类，并发 {concurrency}")
        task_store.save(task)
        try:
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                futures = {
                    executor.submit(generate_content, prompt, uris): video
                    for video, uris in targets
                }
                for future in as_completed(futures):
                    video = futures[future]
                    result = future.result()
                    video["classification_result"] = parse_json_or_text(result["text"])
                    video["classification_raw"] = result
                    analyzed += 1
                    processed += 1
                    step_progress(task, "step2", "running", processed, total, f"正在进行单视频人设层分类，并发 {concurrency}")
                    task_store.save(task)
        except Exception as exc:
            step_progress(task, "step2", "failed", processed, total, str(exc))
            task_store.save(task)
            raise
        step_progress(task, "step2", "completed", processed, total, f"单视频人设层分类完成，并发 {concurrency}")
        task_store.save(task)
        return {"task": client_task(task), "analyzed": analyzed}

    @app.post("/api/tasks/{task_id}/summarize")
    def summarize(task_id: str, request: Request) -> dict[str, Any]:
        task = task_store.get(task_id)
        units = []
        for item in task["items"]:
            for video in item["videos"]:
                photos = [representative_video_photo(request, video)]
                classification = parse_classification_result(video.get("classification_result"))
                unit = {
                    "id": video["video_id"],
                    "product_id": item["product_id"],
                    "view": video["view"],
                    "photos": photos,
                }
                for field in CLASSIFICATION_FIELDS:
                    if field in classification:
                        unit[field] = classification[field]
                units.append(unit)

        if not units:
            raise HTTPException(status_code=400, detail="Step 3 需要至少 1 个视频")

        attempt_limits = step3_attempt_limits(len(units))
        step_progress(task, "step3", "running", 0, len(units), f"正在提交 {len(units)} 个 unit，每个视频 1 张图，共 {len(units)} 张图片给 Gemini")
        task_store.save(task)
        base_prompt = prompt_store.get("prompt_2")
        attempts: list[dict[str, Any]] = []
        try:
            task.pop("summary_batches", None)
            task.pop("summary_retry_attempts", None)
            last_error: Exception | None = None
            for limit in attempt_limits:
                attempt_units = select_step3_units(units, limit)
                all_photos = list(dict.fromkeys(photo for unit in attempt_units for photo in unit["photos"]))
                step_progress(
                    task,
                    "step3",
                    "running",
                    len(attempts),
                    len(attempt_limits),
                    f"正在尝试 Step 3：{len(attempt_units)} 个视频，每个视频 1 张图，共 {len(all_photos)} 张图片",
                )
                task_store.save(task)
                try:
                    result = generate_content(step3_all_units_prompt(base_prompt, attempt_units), all_photos)
                    task["summary_result"] = parse_json_or_text(result["text"])
                    task["summary_raw"] = result
                    attempts.append({"status": "completed", "video_count": len(attempt_units), "photo_count": len(all_photos)})
                    task["summary_retry_attempts"] = attempts
                    final_message = f"高表现视频人设总结完成，已发送 {len(attempt_units)} 个视频和 {len(all_photos)} 张代表图片"
                    break
                except Exception as attempt_exc:
                    last_error = attempt_exc
                    attempts.append(
                        {
                            "status": "failed",
                            "video_count": len(attempt_units),
                            "photo_count": len(all_photos),
                            "error": truncate_text(str(attempt_exc), 1200),
                        }
                    )
                    task["summary_retry_attempts"] = attempts
                    task_store.save(task)
            else:
                raise last_error or RuntimeError("Step 3 summary failed")
        except Exception as exc:
            step_progress(task, "step3", "failed", len(attempts), len(attempt_limits), str(exc))
            task_store.save(task)
            raise HTTPException(status_code=502, detail=str(exc))
        step_progress(task, "step3", "completed", len(attempts), len(attempt_limits), final_message)
        task_store.save(task)
        return {"task": client_task(task)}

    @app.post("/api/tasks/{task_id}/remix")
    def generate_remix_candidates(task_id: str, payload: RemixRequest) -> dict[str, Any]:
        task = task_store.get(task_id)
        refs = payload.reference_image_urls[:5] or extract_urls_from_value(task.get("summary_result"))[:5]
        if len(refs) < 2:
            raise HTTPException(status_code=400, detail="Step 4 至少需要 2 张参考人脸图")
        total = min(max(1, payload.candidate_count), 5)
        step_progress(task, "step4", "running", 0, total, "正在用 Nano Remix 参考人脸生成 5 张四拼图候选")
        task_store.save(task)
        try:
            reference_sheet_url = make_reference_contact_sheet(task_id, refs)
            base_prompt = prompt_store.get("prompt_3")
            feature_context = summary_feature_text(task, include_face=True)
            candidates = []
            failures = []
            max_attempts = max(total * 3, total)
            for attempt_index in range(max_attempts):
                if len(candidates) >= total:
                    break
                candidate_index = len(candidates) + 1
                prompt = nano_four_panel_prompt(base_prompt, candidate_index, total, feature_context)
                try:
                    nano_result = generate_nano_image(prompt, [reference_sheet_url])
                    generated_urls = save_remote_images(task_id, nano_result["result_urls"], f"remix_four_panel_{candidate_index}")
                    candidate_image = first_http_url(generated_urls + nano_result["result_urls"]) or ""
                    candidates.append(
                        {
                            "candidate_id": new_id("remix"),
                            "index": candidate_index,
                            "reference_image_urls": refs,
                            "reference_sheet_url": reference_sheet_url,
                            "generated_image_urls": generated_urls,
                            "candidate_image_url": candidate_image,
                            "result": "Nano generated four-panel face model card candidate",
                            "nano_task_id": nano_result["task_id"],
                            "raw": nano_result,
                        }
                    )
                    message = "正在用 Nano Remix 参考人脸生成 5 张四拼图候选"
                except Exception as candidate_exc:
                    failures.append(
                        {
                            "attempt": attempt_index + 1,
                            "candidate_index": candidate_index,
                            "error": truncate_text(str(candidate_exc), 1200),
                        }
                    )
                    message = f"候选 {candidate_index} 生成失败，正在重试"
                step_progress(task, "step4", "running", len(candidates), total, message)
                task["remix_candidates"] = candidates
                task["remix_candidate_failures"] = failures
                task_store.save(task)
            if len(candidates) < total:
                raise NanoImageError(f"Nano failed to generate {total} candidates after {max_attempts} attempts: {failures[-3:]}")
        except Exception as exc:
            step_progress(task, "step4", "failed", len(task.get("remix_candidates", [])), total, str(exc))
            task_store.save(task)
            raise
        candidate_urls = [candidate["candidate_image_url"] for candidate in candidates if candidate.get("candidate_image_url")]
        task["remix_result"] = {
            "reference_image_urls": refs,
            "reference_sheet_url": reference_sheet_url,
            "candidate_image_urls": candidate_urls,
        }
        task["selected_remix"] = None
        step_progress(task, "step4", "completed", len(candidates), total, "Nano 已生成 5 张人脸四拼图候选")
        step_progress(task, "step4_select", "not_started", 0, 1, "等待 AI 从 5 张四拼图候选中选择")
        task_store.save(task)
        return {"task": client_task(task)}

    @app.post("/api/tasks/{task_id}/select-remix")
    def select_remix(task_id: str, payload: SelectRemixRequest) -> dict[str, Any]:
        task = task_store.get(task_id)
        step_progress(task, "step4_select", "running", 0, 1, "正在选择最终四拼图")
        task_store.save(task)
        if payload.manual_selected_image:
            task["selected_remix"] = {"selected_image": payload.manual_selected_image, "reason": "manual"}
        else:
            candidate_urls = payload.candidate_image_urls or [
                candidate.get("candidate_image_url")
                for candidate in task.get("remix_candidates", [])
                if candidate.get("candidate_image_url")
            ] or extract_urls_from_value(task.get("summary_result"))[:5]
            try:
                selection_prompt = (
                    prompt_store.get("prompt_4")
                    + "\n\n【Step 3 JSON 特征输入】\n"
                    + summary_feature_text(task, include_face=True)
                )
                result = generate_content(selection_prompt, candidate_urls)
                selected = parse_json_or_text(result["text"])
                if not isinstance(selected, dict):
                    selected = {"selected_image": selected_candidate_url_from_ai(selected, candidate_urls), "reason": selected}
                if not is_http_url(selected.get("selected_image")):
                    selected["selected_image"] = selected_candidate_url_from_ai(selected, candidate_urls)
                task["selected_remix"] = selected
                task["selected_remix_raw"] = result
            except Exception as exc:
                step_progress(task, "step4_select", "failed", 0, 1, str(exc))
                task_store.save(task)
                raise
        step_progress(task, "step4_select", "completed", 1, 1, "最终四拼图已选择")
        task_store.save(task)
        return {"task": client_task(task)}

    @app.post("/api/tasks/{task_id}/avatar")
    def generate_avatar(task_id: str, payload: AvatarRequest) -> dict[str, Any]:
        task = task_store.get(task_id)
        prompt = (
            prompt_store.get("prompt_5")
            + "\n\n【Step 3 JSON 特征输入】\n"
            + summary_feature_text(task, include_face=False)
        )
        selected = selected_image_for_task(task, payload.selected_image_url)
        if not selected:
            raise HTTPException(status_code=400, detail="Step 5 需要 Step 4 选中的最终四拼图")
        normalize_selected_image(task, selected)
        step_progress(task, "step5", "running", 0, 1, "正在根据最终四拼图生成头像")
        task_store.save(task)
        try:
            result = generate_nano_image(prompt, [selected])
        except Exception as exc:
            step_progress(task, "step5", "failed", 0, 1, str(exc))
            task_store.save(task)
            raise
        avatar_urls = save_remote_images(task_id, result["result_urls"], "avatar")
        task["avatar_image_url"] = first_http_url(avatar_urls + result["result_urls"]) or ""
        task["avatar_generated_image_urls"] = avatar_urls
        task["avatar_result"] = {
            "avatar_image_url": task["avatar_image_url"],
            "input_four_panel_image": selected,
            "result": "Nano generated realistic social avatar from selected four-panel image",
            "nano_task_id": result["task_id"],
        }
        task["avatar_raw"] = result
        step_progress(task, "step5", "completed", 1, 1, "头像生成完成")
        task_store.save(task)
        return {"task": client_task(task)}

    @app.post("/api/tasks/{task_id}/profile")
    def generate_profile(task_id: str, payload: ProfileRequest) -> dict[str, Any]:
        task = task_store.get(task_id)
        summary_text = json.dumps(task.get("summary_result"), ensure_ascii=False)
        english_rule = (
            "\n\n【强制英文输出要求】"
            "\n- \"博主名称\" 的值必须是英文，只能使用英文字母、数字、空格、点号、连字符或常见英文名符号。"
            "\n- \"博主名称\" 不允许使用下划线 \"_\"。"
            "\n- \"博主签名\" 的值必须是英文短句，不允许出现任何中文字符。"
            "\n- JSON 字段名保持模板不变，但字段值中的名称和签名必须是英文。"
        )
        prompt = prompt_store.get("prompt_6") + english_rule + "\n\n【Step 3 JSON 特征输入】\n" + summary_text
        selected = selected_image_for_task(task, payload.selected_image_url)
        normalize_selected_image(task, selected)
        step_progress(task, "step6", "running", 0, 1, "正在生成博主名称、签名与人设标签")
        task_store.save(task)
        try:
            result = generate_content(prompt, [selected] if selected else [])
            profile_result = parse_json_or_text(result["text"])
            if profile_needs_english_retry(profile_result):
                retry_prompt = (
                    "请把下面 JSON 中的 \"博主名称\" 和 \"博主签名\" 改成英文，并确保 \"博主名称\" 不包含下划线 \"_\"。"
                    "只输出合法 JSON object，不要输出解释。字段名保持不变，人设标签保持原样。\n\n"
                    + json.dumps(profile_result, ensure_ascii=False)
                )
                retry_result = generate_content(retry_prompt, [selected] if selected else [])
                retry_profile = parse_json_or_text(retry_result["text"])
                if not profile_needs_english_retry(retry_profile):
                    result = retry_result
                    profile_result = retry_profile
        except Exception as exc:
            step_progress(task, "step6", "failed", 0, 1, str(exc))
            task_store.save(task)
            raise
        task["profile_result"] = profile_result
        task["profile_name_signature_english"] = not profile_needs_english_retry(profile_result)
        task["profile_raw"] = result
        step_progress(task, "step6", "completed", 1, 1, "博主名称、签名与人设标签生成完成")
        task_store.save(task)
        return {"task": client_task(task)}

    if static_dir.exists():
        app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

        @app.get("/{path:path}")
        def serve_app(path: str = "") -> FileResponse:
            file_path = static_dir / path
            if path and file_path.exists() and file_path.is_file():
                return FileResponse(file_path)
            return FileResponse(static_dir / "index.html")

    return app


app = create_app()
