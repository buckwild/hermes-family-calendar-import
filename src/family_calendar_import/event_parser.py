from __future__ import annotations

import calendar
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, List

WEEKDAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
MONTH_NAMES = [name for name in calendar.month_name if name]
DATE_NUMBER_PATTERN = re.compile(r"(\d{1,2})")
TIME_PATTERN = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.IGNORECASE)


@dataclass
class ParsedEvent:
    title: str
    start: datetime
    end: datetime | None = None
    notes: str | None = None


def _detect_month_year(blocks: Iterable[dict]) -> tuple[int, int]:
    month = datetime.now().month
    year = datetime.now().year
    for block in blocks:
        if block.get("BlockType") == "LINE":
            text = (block.get("Text") or "").upper()
            for idx, name in enumerate(MONTH_NAMES, start=1):
                pattern = rf"\b{re.escape(name.upper())}\b"
                if re.search(pattern, text):
                    month = idx
                    break
            match = re.search(r"(20\d{2})", text)
            if match:
                year = int(match.group(1))
    return month, year


def parse_events(blocks: Iterable[dict], month: int | None = None, year: int | None = None) -> List[ParsedEvent]:
    """Parse calendar grids (CELL blocks) into events."""
    detected_month, detected_year = _detect_month_year(blocks)
    year = year or detected_year
    month = month or detected_month

    block_lookup = {block.get("Id"): block for block in blocks}
    cells = [block for block in blocks if block.get("BlockType") == "CELL"]
    if not cells:
        return []

    max_row = max(cell.get("RowIndex", 0) for cell in cells)
    max_col = max(cell.get("ColumnIndex", 0) for cell in cells)

    def child_entries(cell: dict) -> list[dict]:
        entries: list[dict] = []
        for rel in cell.get("Relationships", []) or []:
            if rel.get("Type") == "CHILD":
                for child_id in rel.get("Ids", []) or []:
                    child = block_lookup.get(child_id)
                    if child and child.get("Text"):
                        bbox = child.get("Geometry", {}).get("BoundingBox", {})
                        entries.append({
                            "text": child["Text"],
                            "type": child.get("BlockType"),
                            "top": bbox.get("Top", 0.0),
                            "left": bbox.get("Left", 0.0),
                        })
        return entries

    def group_lines(entries: list[dict]) -> list[str]:
        """Group tokens into lines by Y coordinate and join text left-to-right."""
        if not entries:
            return []
        # use words only
        words = [e for e in entries if e["type"] in {"WORD", "LINE"}]
        if not words:
            return []
        words.sort(key=lambda e: (e["top"], e["left"]))
        lines: list[list[dict]] = []
        current: list[dict] = []
        current_top: float | None = None
        for word in words:
            if current_top is None or abs(word["top"] - current_top) < 0.01:
                current.append(word)
                current_top = word["top"] if current_top is None else (current_top + word["top"]) / 2
            else:
                lines.append(current)
                current = [word]
                current_top = word["top"]
        if current:
            lines.append(current)
        joined = [" ".join(token["text"] for token in line) for line in lines]
        return joined

    cell_entries: dict[tuple[int, int], list[dict]] = {}
    cell_lines: dict[tuple[int, int], list[str]] = {}
    for cell in cells:
        row = cell.get("RowIndex")
        col = cell.get("ColumnIndex")
        entries = child_entries(cell)
        cell_entries[(row, col)] = entries
        cell_lines[(row, col)] = group_lines(entries)

    weekday_columns: dict[int, str] = {}
    for col in range(1, max_col + 1):
        texts = " ".join(cell_lines.get((1, col), []))
        for name in WEEKDAY_NAMES:
            if name.lower() in texts.lower():
                weekday_columns[col] = name
                break
    if not weekday_columns:
        weekday_columns = {i + 1: WEEKDAY_NAMES[i % 7] for i in range(max_col)}

    events: list[ParsedEvent] = []
    current_month = month
    current_year = year
    first_month_started = False

    for row in range(2, max_row + 1):  # calendar rows start after header
        for col in range(1, max_col + 1):
            entries = cell_entries.get((row, col), [])
            if not entries:
                continue

            # Find the top-right numeric token for the day
            sorted_tokens = sorted(entries, key=lambda e: (e["top"], -e["left"]))
            day = None
            for token in sorted_tokens:
                match = DATE_NUMBER_PATTERN.fullmatch(token["text"].strip())
                if match:
                    candidate = int(match.group(1))
                    if 1 <= candidate <= 31:
                        day = candidate
                        break

            if day is None:
                continue

            lines = cell_lines.get((row, col), [])
            if not lines:
                continue

            # Remove the day number from the first line if present
            cleaned_lines: list[str] = []
            for line in lines:
                cleaned = re.sub(rf"\b{day}\b", "", line).strip()
                if cleaned:
                    cleaned_lines.append(cleaned)
            if not cleaned_lines:
                continue

            date: datetime | None = None
            if not first_month_started:
                if day == 1:
                    first_month_started = True
                    date = datetime(current_year, current_month, day)
                elif day > 20:
                    prev_month = current_month - 1 or 12
                    prev_year = current_year - 1 if prev_month == 12 else current_year
                    date = datetime(prev_year, prev_month, day)
                else:
                    date = datetime(current_year, current_month, day)
            else:
                if day == 1 and events and events[-1].start.day > 20:
                    current_month = (current_month % 12) + 1
                    if current_month == 1:
                        current_year += 1
                date = datetime(current_year, current_month, day)

            if not date or not cleaned_lines:
                continue

            title_line = cleaned_lines[0]
            time_match = TIME_PATTERN.search(title_line)
            start = date
            if time_match:
                hour = int(time_match.group(1))
                minute = int(time_match.group(2) or 0)
                meridian = (time_match.group(3) or "").lower()
                if meridian == "pm" and hour != 12:
                    hour += 12
                if meridian == "am" and hour == 12:
                    hour = 0
                # guard against stray numbers (e.g., 45) without meridian
                if meridian == "" and not (0 <= hour <= 23):
                    hour = 0
                start = start.replace(hour=min(hour, 23), minute=min(minute, 59))
            end = start + timedelta(hours=1)

            title = title_line
            if time_match:
                title = title_line[time_match.end():].strip()

            if not re.search(r"[A-Za-z]", title):
                continue

            notes = " ".join(cleaned_lines[1:]) if len(cleaned_lines) > 1 else None
            events.append(ParsedEvent(title=title or "(untitled)", start=start, end=end, notes=notes))

    return events
