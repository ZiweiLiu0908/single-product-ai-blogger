from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any


PROMPT_PATTERN = re.compile(
    r"#### Prompt (?P<number>\d+)：(?P<title>.+?)\n\n(?:调用说明：.*?\n\n)?```text\n(?P<content>.*?)\n```",
    re.DOTALL,
)


class PromptStore:
    def __init__(self, data_dir: Path, prd_path: Path):
        self.data_dir = data_dir
        self.prd_path = prd_path
        self.path = data_dir / "prompts.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            self.reset()
        with self.path.open("r", encoding="utf-8") as f:
            return json.load(f)["prompts"]

    def update(self, key: str, content: str) -> dict[str, Any]:
        prompts = self.list()
        for prompt in prompts:
            if prompt["key"] == key:
                prompt["content"] = content
                self._write(prompts)
                return prompt
        raise KeyError(key)

    def get(self, key: str) -> str:
        for prompt in self.list():
            if prompt["key"] == key:
                return prompt["content"]
        raise KeyError(key)

    def reset(self) -> list[dict[str, Any]]:
        text = self.prd_path.read_text(encoding="utf-8")
        prompts = []
        for match in PROMPT_PATTERN.finditer(text):
            number = int(match.group("number"))
            prompts.append(
                {
                    "key": f"prompt_{number}",
                    "number": number,
                    "title": match.group("title").strip(),
                    "content": match.group("content").strip(),
                }
            )
        prompts.sort(key=lambda item: item["number"])
        self._write(prompts)
        return prompts

    def _write(self, prompts: list[dict[str, Any]]) -> None:
        tmp_path = self.path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump({"prompts": prompts}, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)
