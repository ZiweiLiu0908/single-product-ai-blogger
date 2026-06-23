from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class TaskStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.path = data_dir / "tasks.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write([])

    def list(self) -> list[dict[str, Any]]:
        return self._read()

    def get(self, task_id: str) -> dict[str, Any]:
        for task in self._read():
            if task["id"] == task_id:
                return task
        raise KeyError(task_id)

    def save(self, task: dict[str, Any]) -> dict[str, Any]:
        tasks = self._read()
        for index, current in enumerate(tasks):
            if current["id"] == task["id"]:
                task["updated_at"] = utc_now()
                tasks[index] = task
                self._write(tasks)
                return task
        task["created_at"] = utc_now()
        task["updated_at"] = task["created_at"]
        tasks.insert(0, task)
        self._write(tasks)
        return task

    def delete(self, task_id: str) -> None:
        tasks = [task for task in self._read() if task["id"] != task_id]
        self._write(tasks)

    def _read(self) -> list[dict[str, Any]]:
        with self.path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, tasks: list[dict[str, Any]]) -> None:
        tmp_path = self.path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(tasks, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)


def video_count_for_creator_count(creator_count: int) -> int:
    if creator_count <= 3:
        return 10
    return 10 + (creator_count - 3) * 5
