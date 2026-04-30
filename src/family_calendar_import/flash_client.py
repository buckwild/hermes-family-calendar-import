from __future__ import annotations

import base64
import json
import mimetypes
import os
from dataclasses import dataclass
from pathlib import Path
from typing import List

import requests
from dotenv import load_dotenv

# Load project-local and Hermes-global env files for standalone runs
load_dotenv()
load_dotenv(Path.home() / ".hermes" / ".env")

import logging

logger = logging.getLogger(__name__)

DEFAULT_PROMPT = """You are reading a photo of a handwritten or printed family wall calendar.
Extract every event you see and return ONLY valid JSON matching this schema:
[
  {
    "title": "string, required",
    "start": { "date": "YYYY-MM-DD", "time": "HH:MM" },
    "end": { "date": "YYYY-MM-DD", "time": "HH:MM" } | null,
    "location": "string or null",
    "notes": "string or null"
  }
]
- Assume the calendar is in America/Los_Angeles unless text says otherwise.
- If no explicit end time, set end to one hour after start.
- If no explicit time, set time to "00:00" and leave notes describing context.
- Preserve multi-line notes like "no school" or "dentist appt" in the notes field.
Return JSON only, no Markdown fences or prose.
"""

OPENROUTER_API_URL = os.getenv("OPENROUTER_API_URL", "https://openrouter.ai/api/v1/chat/completions")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001")


@dataclass
class FlashEvent:
    title: str
    start_date: str
    start_time: str
    end_date: str | None
    end_time: str | None
    location: str | None
    notes: str | None


class FlashClientError(Exception):
    pass


class FlashClient:
    def __init__(self, model: str | None = None, prompt: str = DEFAULT_PROMPT) -> None:
        self.model = model or OPENROUTER_MODEL
        self.prompt = prompt

    def _build_messages(self, image_path: str) -> list[dict]:
        path = Path(image_path)
        if not path.exists():
            raise FlashClientError(f"Image not found: {image_path}")

        mime, _ = mimetypes.guess_type(path)
        mime = mime or "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        data_url = f"data:{mime};base64,{b64}"

        return [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": self.prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ]

    @staticmethod
    def _json_schema() -> dict:
        return {
            "name": "calendar_events",
            "strict": True,
            "schema": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "title": {"type": "string"},
                        "start": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "date": {"type": "string"},
                                "time": {"type": "string"},
                            },
                            "required": ["date", "time"],
                        },
                        "end": {
                            "type": ["object", "null"],
                            "additionalProperties": False,
                            "properties": {
                                "date": {"type": "string"},
                                "time": {"type": "string"},
                            },
                            "required": ["date", "time"],
                        },
                        "location": {"type": ["string", "null"]},
                        "notes": {"type": ["string", "null"]},
                    },
                    "required": ["title", "start", "end", "location", "notes"],
                },
            },
        }

    @staticmethod
    def _extract_response_text(data: dict) -> str:
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise FlashClientError(f"Unexpected OpenRouter response structure: {data}") from exc

        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(item.get("text", ""))
            joined = "\n".join(part for part in parts if part)
            if joined:
                return joined

        raise FlashClientError(f"Unsupported OpenRouter content format: {content}")

    def extract_events(self, image_path: str) -> List[FlashEvent]:
        logger.info("Extracting events from %s using model %s", image_path, self.model)
        if not OPENROUTER_API_KEY:
            raise FlashClientError("OPENROUTER_API_KEY is not set")

        payload = {
            "model": self.model,
            "messages": self._build_messages(image_path),
            "response_format": {
                "type": "json_schema",
                "json_schema": self._json_schema(),
            },
        }
        headers = {
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        }

        logger.debug("POST %s", OPENROUTER_API_URL)
        response = requests.post(OPENROUTER_API_URL, headers=headers, json=payload, timeout=90)
        if response.status_code != 200:
            logger.error("OpenRouter returned %s: %s", response.status_code, response.text)
            raise FlashClientError(f"OpenRouter API error: {response.status_code} {response.text}")

        data = response.json()
        raw = self._extract_response_text(data)
        logger.debug("Raw response length: %d", len(raw))

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("Invalid JSON from model: %s", raw[:200])
            raise FlashClientError(f"Model returned invalid JSON: {raw}") from exc

        if not isinstance(parsed, list):
            logger.error("Model returned non-list: %s", type(parsed))
            raise FlashClientError(f"Model returned non-list payload: {parsed}")

        events: list[FlashEvent] = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            start = item.get("start") or {}
            end = item.get("end") or {}
            events.append(
                FlashEvent(
                    title=item.get("title") or "(untitled)",
                    start_date=start.get("date", ""),
                    start_time=start.get("time", "00:00"),
                    end_date=end.get("date") if isinstance(end, dict) else None,
                    end_time=end.get("time") if isinstance(end, dict) else None,
                    location=item.get("location"),
                    notes=item.get("notes"),
                )
            )

        logger.info("Extracted %d event(s)", len(events))
        return events
