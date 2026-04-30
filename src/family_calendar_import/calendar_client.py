from __future__ import annotations

import datetime as dt
from typing import Iterable

from google.oauth2 import service_account
from googleapiclient.discovery import build


class CalendarClient:
    def __init__(self, service_account_file: str, calendar_id: str) -> None:
        credentials = service_account.Credentials.from_service_account_file(
            service_account_file,
            scopes=["https://www.googleapis.com/auth/calendar"],
        )
        self.calendar_id = calendar_id
        self.service = build("calendar", "v3", credentials=credentials)

    @staticmethod
    def _normalize_text(value: str | None) -> str:
        return (value or "").strip().lower()

    @staticmethod
    def _event_datetime(event_payload: dict, key: str) -> str:
        block = event_payload.get(key, {}) or {}
        return block.get("dateTime") or block.get("date") or ""

    @classmethod
    def _is_duplicate_event(cls, candidate: dict, existing: dict) -> bool:
        summary_matches = cls._normalize_text(candidate.get("summary")) == cls._normalize_text(existing.get("summary"))
        if not summary_matches:
            return False

        candidate_start = cls._event_datetime(candidate, "start")
        existing_start = cls._event_datetime(existing, "start")
        if candidate_start != existing_start:
            return False

        candidate_end = cls._event_datetime(candidate, "end")
        existing_end = cls._event_datetime(existing, "end")
        if candidate_end and existing_end and candidate_end != existing_end:
            return False

        candidate_location = cls._normalize_text(candidate.get("location"))
        existing_location = cls._normalize_text(existing.get("location"))
        if candidate_location and existing_location and candidate_location != existing_location:
            return False

        return True

    def _find_existing_duplicate(self, body: dict) -> dict | None:
        start_dt = self._event_datetime(body, "start")
        end_dt = self._event_datetime(body, "end")

        list_kwargs = {
            "calendarId": self.calendar_id,
            "singleEvents": True,
            "maxResults": 50,
            "q": body.get("summary", ""),
        }

        if start_dt:
            list_kwargs["timeMin"] = start_dt
        if end_dt:
            list_kwargs["timeMax"] = end_dt

        try:
            existing_items = self.service.events().list(**list_kwargs).execute().get("items", [])
        except Exception:
            # If duplicate lookup query fails (e.g., strict RFC3339 issues on some payloads),
            # continue with insert rather than failing the full import.
            return None

        for existing in existing_items:
            if self._is_duplicate_event(body, existing):
                return existing

        return None

    def insert_events(self, events: Iterable[dict]) -> list[dict]:
        inserted = []
        for event in events:
            body = {
                "summary": event["summary"],
                "description": event.get("description", "Imported from wall calendar"),
                "start": event["start"],
                "end": event["end"],
            }
            if event.get("location"):
                body["location"] = event["location"]

            existing = self._find_existing_duplicate(body)
            if existing:
                inserted.append(existing)
                continue

            result = self.service.events().insert(calendarId=self.calendar_id, body=body).execute()
            inserted.append(result)

        return inserted

    @staticmethod
    def to_calendar_event(parsed_event) -> dict:
        start = parsed_event.start
        end = parsed_event.end or (start + dt.timedelta(hours=1))
        return {
            "summary": parsed_event.title,
            "start": {
                "dateTime": start.isoformat(),
                "timeZone": "America/Los_Angeles",
            },
            "end": {
                "dateTime": end.isoformat(),
                "timeZone": "America/Los_Angeles",
            },
        }
