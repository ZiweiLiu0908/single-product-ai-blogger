from pathlib import Path

from fastapi.testclient import TestClient


def test_prompts_load_from_prd(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    from app.main import create_app

    client = TestClient(create_app())
    response = client.get("/api/prompts")

    assert response.status_code == 200
    prompts = response.json()["prompts"]
    assert len(prompts) >= 6
    assert prompts[0]["key"] == "prompt_1"
    assert "TikTok 单视频分类模型" in prompts[0]["content"]


def test_prompt_update_persists(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    from app.main import create_app

    client = TestClient(create_app())
    response = client.put("/api/prompts/prompt_2", json={"content": "新的总结 prompt"})

    assert response.status_code == 200
    assert response.json()["prompt"]["content"] == "新的总结 prompt"
    assert client.get("/api/prompts").json()["prompts"][1]["content"] == "新的总结 prompt"


def test_create_task_with_product_images(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    from app.main import create_app

    client = TestClient(create_app())
    files = [
        ("product_images", ("item-a.jpg", b"image-a", "image/jpeg")),
        ("product_images", ("item-b.jpg", b"image-b", "image/jpeg")),
    ]
    response = client.post("/api/tasks", data={"creator_count": "1"}, files=files)

    assert response.status_code == 200
    task = response.json()["task"]
    assert task["creator_count"] == 1
    assert task["search_video_count_per_product"] == 10
    assert len(task["items"]) == 2
    assert task["items"][0]["product_id"]
    assert task["items"][0]["product_image"].startswith("/uploads/")
    assert task["items"][0]["is_search_completed"] is False
    assert task["items"][0]["videos"] == []


def test_video_upload_requires_view_and_adds_video(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    from app.main import create_app

    client = TestClient(create_app())
    task = client.post(
        "/api/tasks",
        data={"creator_count": "1"},
        files=[("product_images", ("item.jpg", b"image", "image/jpeg"))],
    ).json()["task"]
    product_id = task["items"][0]["product_id"]

    response = client.post(
        f"/api/tasks/{task['id']}/products/{product_id}/videos",
        data={"view": "12345"},
        files={"video_file": ("video.mp4", b"video-bytes", "video/mp4")},
    )

    assert response.status_code == 200
    item = response.json()["item"]
    assert item["videos"][0]["view"] == 12345
    assert item["videos"][0]["video_file"].startswith("/uploads/")
    assert item["videos"][0]["frames_source"] == "not_configured"


def test_batch_video_upload_saves_views_and_frames(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module

    monkeypatch.setattr(
        main_module,
        "extract_uploaded_video_frames",
        lambda request, task_id, video_path, video_id, max_frames=5: {
            "frames": [{"index": 0, "url": "https://frame.test/1.jpg"}],
            "frames_source": "extractor",
            "extractor_task_id": "extract_1",
            "frame_error": "",
        },
    )

    client = TestClient(main_module.create_app())
    task = client.post(
        "/api/tasks",
        data={"creator_count": "1"},
        files=[("product_images", ("item.jpg", b"image", "image/jpeg"))],
    ).json()["task"]
    product_id = task["items"][0]["product_id"]

    response = client.post(
        f"/api/tasks/{task['id']}/products/{product_id}/videos/batch",
        files=[
            ("views", (None, "100")),
            ("views", (None, "200")),
            ("video_files", ("video-a.mp4", b"video-a", "video/mp4")),
            ("video_files", ("video-b.mp4", b"video-b", "video/mp4")),
        ],
    )

    assert response.status_code == 200
    item = response.json()["item"]
    assert [video["view"] for video in item["videos"]] == [100, 200]
    assert item["videos"][0]["frames"][0]["url"] == "https://frame.test/1.jpg"
    assert response.json()["task"]["workflow"]["step1"]["status"] == "completed"


def test_select_fastmose_videos_keeps_minimum_per_blogger():
    from app.fastmose_import import select_fastmose_videos

    videos = [
        {"blogger_id": "a", "video_source_id": "a1", "view_count": 10, "frame_shots": ["f"]},
        {"blogger_id": "a", "video_source_id": "a2", "view_count": 9, "frame_shots": ["f"]},
        {"blogger_id": "a", "video_source_id": "a3", "view_count": 100, "frame_shots": ["f"]},
        {"blogger_id": "b", "video_source_id": "b1", "view_count": 8, "frame_shots": []},
        {"blogger_id": "b", "video_source_id": "b2", "view_count": 7, "frame_shots": []},
        {"blogger_id": "c", "video_source_id": "c1", "view_count": 1000, "frame_shots": ["f"]},
    ]

    selected = select_fastmose_videos(videos, limit=5, min_videos_per_blogger=2)

    assert [video["video_source_id"] for video in selected[:4]] == ["a1", "a2", "b1", "b2"]
    assert len(selected) == 5


def test_step2_concurrency_defaults_to_50_and_caps(monkeypatch):
    from app.main import get_step2_concurrency

    monkeypatch.delenv("STEP2_GEMINI_CONCURRENCY", raising=False)
    assert get_step2_concurrency() == 50

    monkeypatch.setenv("STEP2_GEMINI_CONCURRENCY", "99")
    assert get_step2_concurrency() == 50

    monkeypatch.setenv("STEP2_GEMINI_CONCURRENCY", "8")
    assert get_step2_concurrency() == 8


def test_step3_sends_one_representative_image_per_video(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = []

    def fake_generate_content(prompt, file_uris=None):
        calls.append({"prompt": prompt, "file_uris": file_uris or []})
        return {
            "text": '{"人设特征":"ok persona","人脸特征":"ok face","身材特征":{"body_frame":{"label":"average","description":"普通身高"},"body_build":{"label":"curvy","description":"丰满有曲线"},"body_summary":"average frame with curvy build"},"5个表现好的视频截图名称":["https://img.test/a.jpg"]}',
            "raw": {},
        }

    monkeypatch.setattr(main_module, "generate_content", fake_generate_content)

    store = TaskStore(tmp_path / "data")
    store.save(
        {
            "id": "task_step3",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [
                {
                    "product_id": "product_1",
                    "product_image": "/uploads/item.jpg",
                    "is_search_completed": True,
                    "videos": [
                        {
                            "video_id": "video_1",
                            "product_id": "product_1",
                            "view": 100,
                                "video_file": "https://video.test/1.mp4",
                                "frames": [{"url": "https://img.test/1a.jpg"}, {"url": "https://img.test/1b.jpg"}],
                                "classification_result": {
                                    "gender_or_sexuality_classification": {"label": "女"},
                                },
                            },
                            {
                                "video_id": "video_2",
                            "product_id": "product_1",
                            "view": 200,
                                "video_file": "https://video.test/2.mp4",
                                "frames": [{"url": "https://img.test/2a.jpg"}, {"url": "https://img.test/2b.jpg"}],
                                "classification_result": {
                                    "gender_or_sexuality_classification": {"label": "女"},
                                },
                            },
                    ],
                }
            ],
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_step3/summarize")

    assert response.status_code == 200
    task = response.json()["task"]
    assert task["workflow"]["step3"]["status"] == "completed"
    assert "summary_batches" not in task
    assert task["summary_result"]["人设特征"] == "ok persona"
    assert task["summary_result"]["人脸特征"] == "ok face"
    assert task["summary_result"]["身材特征"]["body_frame"]["label"] == "average"
    assert task["summary_result"]["身材特征"]["body_build"]["label"] == "curvy"
    assert len(calls) == 1
    assert calls[0]["file_uris"] == [
        "https://img.test/1b.jpg",
        "https://img.test/2b.jpg",
    ]
    assert '"id": "video_1"' in calls[0]["prompt"]
    assert '"id": "video_2"' in calls[0]["prompt"]
    assert "gender_or_sexuality_classification" in calls[0]["prompt"]
    assert "每个视频只选择 1 张代表图片" in calls[0]["prompt"]
    assert "只能保留一种最突出" in calls[0]["prompt"]
    assert "body_frame" in calls[0]["prompt"]
    assert "body_build" in calls[0]["prompt"]
    assert "summary_batches" not in store.get("task_step3")


def test_step3_reduces_video_count_after_timeout(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = []

    def fake_generate_content(prompt, file_uris=None):
        calls.append({"prompt": prompt, "file_uris": file_uris or []})
        if len(calls) == 1:
            raise RuntimeError("524 timeout")
        return {
            "text": '{"人设特征":"reduced persona","人脸特征":"reduced face","身材特征":{"body_frame":{"label":"petite","description":"小骨架"},"body_build":{"label":"slim","description":"偏瘦"},"body_summary":"petite slim body"},"5个表现好的视频截图名称":["https://img.test/2.jpg"]}',
            "raw": {},
        }

    monkeypatch.setattr(main_module, "generate_content", fake_generate_content)

    videos = []
    for index in range(6):
        videos.append(
            {
                "video_id": f"video_{index}",
                "product_id": "product_1",
                "view": index,
                "video_file": f"https://video.test/{index}.mp4",
                "frames": [{"url": f"https://img.test/{index}_a.jpg"}, {"url": f"https://img.test/{index}_b.jpg"}],
                "classification_result": {"gender_or_sexuality_classification": {"label": "女"}},
            }
        )

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_step3_retry",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [
                {
                    "product_id": "product_1",
                    "product_image": "/uploads/item.jpg",
                    "is_search_completed": True,
                    "videos": videos,
                }
            ],
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_step3_retry/summarize")

    assert response.status_code == 200
    task = response.json()["task"]
    assert task["workflow"]["step3"]["status"] == "completed"
    assert task["summary_result"]["身材特征"]["body_frame"]["label"] == "petite"
    assert task["summary_result"]["身材特征"]["body_build"]["label"] == "slim"
    assert len(calls) == 2
    assert len(calls[0]["file_uris"]) == 6
    assert len(calls[1]["file_uris"]) == 5


def test_task_response_omits_heavy_internal_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_heavy",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [
                {
                    "product_id": "product_1",
                    "product_image": "/uploads/item.jpg",
                    "is_search_completed": True,
                    "videos": [
                        {
                            "video_id": "video_1",
                            "product_id": "product_1",
                            "view": 100,
                            "video_file": "https://video.test/1.mp4",
                            "classification_result": {"label": "a"},
                            "classification_raw": {"raw": "large"},
                        }
                    ],
                }
            ],
            "summary_batches": [{"raw": "large"}],
            "summary_raw": {"raw": "large"},
            "summary_result": {"ok": True},
            "remix_candidates": [{"candidate_id": "r1", "raw": {"raw": "large"}, "result": "ok"}],
        }
    )

    client = TestClient(main_module.create_app())
    task = client.get("/api/tasks/task_heavy").json()["task"]

    assert "summary_batches" not in task
    assert "summary_raw" not in task
    assert "classification_raw" not in task["items"][0]["videos"][0]
    assert "raw" not in task["remix_candidates"][0]


def test_selected_image_falls_back_to_http_candidate():
    from app.main import normalize_selected_image, selected_image_for_task

    task = {
        "selected_remix": {"selected_image": "image_2.jpg"},
        "remix_candidates": [{"candidate_image_url": "https://img.test/candidate.jpg"}],
        "summary_result": {"5个表现好的视频截图名称": ["https://img.test/summary.jpg"]},
    }

    selected = selected_image_for_task(task)
    normalize_selected_image(task, selected)

    assert selected == "https://img.test/candidate.jpg"
    assert task["selected_remix"]["selected_image"] == "https://img.test/candidate.jpg"


def test_step4_generates_five_nano_candidates(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = []

    def fake_generate_nano_image(prompt, image_urls):
        calls.append((prompt, image_urls))
        return {"task_id": f"nano_{len(calls)}", "result_urls": [f"https://nano.test/{len(calls)}.jpg"]}

    monkeypatch.setattr(main_module, "make_reference_contact_sheet", lambda task_id, refs: "https://asset.test/sheet.jpg")
    monkeypatch.setattr(main_module, "generate_nano_image", fake_generate_nano_image)
    monkeypatch.setattr(main_module, "save_remote_images", lambda task_id, urls, prefix: [url.replace("nano.test", "saved.test") for url in urls])

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_remix",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [],
            "summary_result": {
                "人设特征": "confident creator",
                "人脸特征": "clear expressive face",
                "身材特征": {
                    "body_frame": {"label": "tall", "description": "明显高挑"},
                    "body_build": {"label": "curvy", "description": "丰满有曲线"},
                    "body_summary": "tall curvy body",
                },
                "5个表现好的视频截图名称": [f"https://img.test/ref{i}.jpg" for i in range(1, 6)],
            },
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_remix/remix", json={})

    assert response.status_code == 200
    task = response.json()["task"]
    assert len(task["remix_candidates"]) == 5
    assert task["remix_candidates"][0]["candidate_image_url"] == "https://saved.test/1.jpg"
    assert task["workflow"]["step4_select"]["status"] == "not_started"
    assert len(calls) == 5
    assert "Candidate 5/5" in calls[-1][0]
    assert "人设特征" in calls[0][0]
    assert "人脸特征" in calls[0][0]
    assert "身材特征" in calls[0][0]
    assert "body_frame" in calls[0][0]
    assert "body_build" in calls[0][0]
    assert "curvy" in calls[0][0]
    assert "身材强约束" in calls[0][0]


def test_step4_retries_failed_nano_candidate(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = []

    def fake_generate_nano_image(prompt, image_urls):
        calls.append((prompt, image_urls))
        if len(calls) == 2:
            raise RuntimeError("generation_failed_no_content")
        return {"task_id": f"nano_{len(calls)}", "result_urls": [f"https://nano.test/{len(calls)}.jpg"]}

    monkeypatch.setattr(main_module, "make_reference_contact_sheet", lambda task_id, refs: "https://asset.test/sheet.jpg")
    monkeypatch.setattr(main_module, "generate_nano_image", fake_generate_nano_image)
    monkeypatch.setattr(main_module, "save_remote_images", lambda task_id, urls, prefix: [url.replace("nano.test", "saved.test") for url in urls])

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_remix_retry",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [],
            "summary_result": {
                "人设特征": "confident creator",
                "人脸特征": "clear expressive face",
                "身材特征": {
                    "body_frame": {"label": "average", "description": "普通身高"},
                    "body_build": {"label": "average", "description": "标准"},
                    "body_summary": "average frame and build",
                },
                "5个表现好的视频截图名称": [f"https://img.test/ref{i}.jpg" for i in range(1, 6)],
            },
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_remix_retry/remix", json={})

    assert response.status_code == 200
    task = response.json()["task"]
    assert len(task["remix_candidates"]) == 5
    assert len(calls) == 6
    assert task["workflow"]["step4"]["status"] == "completed"


def test_select_remix_maps_candidate_number(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = []

    def fake_generate_content(prompt, file_uris=None):
        calls.append({"prompt": prompt, "file_uris": file_uris or []})
        return {"text": '{"selected_image":"Candidate 3","reason":"best"}', "images": [], "raw": {}}

    monkeypatch.setattr(main_module, "generate_content", fake_generate_content)

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_select",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [],
            "summary_result": {
                "人设特征": "confident creator",
                "人脸特征": "clear expressive face",
                "身材特征": {
                    "body_frame": {"label": "tall", "description": "明显高挑"},
                    "body_build": {"label": "slim", "description": "偏瘦"},
                    "body_summary": "tall slim body",
                },
            },
            "remix_candidates": [
                {"candidate_image_url": f"https://img.test/candidate{i}.jpg", "candidate_id": f"r{i}", "index": i}
                for i in range(1, 6)
            ],
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_select/select-remix", json={})

    assert response.status_code == 200
    assert response.json()["task"]["selected_remix"]["selected_image"] == "https://img.test/candidate3.jpg"
    assert "人设特征" in calls[0]["prompt"]
    assert "人脸特征" in calls[0]["prompt"]
    assert "身材特征" in calls[0]["prompt"]
    assert "body_frame" in calls[0]["prompt"]
    assert "body_build" in calls[0]["prompt"]


def test_avatar_uses_nano_from_selected_four_panel(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = []

    def fake_generate_nano_image(prompt, image_urls):
        calls.append((prompt, image_urls))
        return {"task_id": "nano_avatar", "result_urls": ["https://nano.test/avatar.jpg"]}

    monkeypatch.setattr(main_module, "generate_nano_image", fake_generate_nano_image)
    monkeypatch.setattr(main_module, "save_remote_images", lambda task_id, urls, prefix: ["https://saved.test/avatar.jpg"])

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_avatar",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [],
            "summary_result": {
                "人设特征": "warm lifestyle creator",
                "人脸特征": "bright expressive face",
                "身材特征": {
                    "body_frame": {"label": "petite", "description": "明显娇小"},
                    "body_build": {"label": "curvy", "description": "丰满有曲线"},
                    "body_summary": "petite curvy upper body",
                },
            },
            "selected_remix": {"selected_image": "https://img.test/four-panel.jpg"},
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_avatar/avatar", json={})

    assert response.status_code == 200
    task = response.json()["task"]
    assert calls[0][1] == ["https://img.test/four-panel.jpg"]
    assert "人设特征" in calls[0][0]
    assert "身材特征" in calls[0][0]
    assert "body_frame" in calls[0][0]
    assert "body_build" in calls[0][0]
    assert "bright expressive face" not in calls[0][0]
    assert task["avatar_image_url"] == "https://saved.test/avatar.jpg"
    assert task["avatar_result"]["input_four_panel_image"] == "https://img.test/four-panel.jpg"


def test_profile_retries_until_name_and_signature_are_english(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PRD_PATH", str(Path(__file__).resolve().parents[2] / "单品带货品牌号创建模块PRD.md"))

    import app.main as main_module
    from app.storage import TaskStore

    calls = {"count": 0}

    def fake_generate_content(prompt, file_uris=None):
        calls["count"] += 1
        if "改成英文" in prompt:
            return {"text": '{"博主名称":"Mia Style Daily","博主签名":"Real outfits, bright finds.","人设标签":{}}', "images": [], "raw": {}}
        return {"text": '{"博主名称":"Mia_Style","博主签名":"活力每一天","人设标签":{}}', "images": [], "raw": {}}

    monkeypatch.setattr(main_module, "generate_content", fake_generate_content)

    TaskStore(tmp_path / "data").save(
        {
            "id": "task_profile",
            "creator_count": 1,
            "search_video_count_per_product": 10,
            "items": [],
            "summary_result": {
                "人设特征": "warm lifestyle creator",
                "人脸特征": "bright expressive face",
                "身材特征": "healthy athletic body",
            },
            "selected_remix": {"selected_image": "https://img.test/face.jpg"},
        }
    )

    client = TestClient(main_module.create_app())
    response = client.post("/api/tasks/task_profile/profile", json={})

    assert response.status_code == 200
    task = response.json()["task"]
    assert calls["count"] == 2
    assert task["profile_result"]["博主名称"] == "Mia Style Daily"
    assert task["profile_result"]["博主签名"] == "Real outfits, bright finds."
    assert task["profile_name_signature_english"] is True
