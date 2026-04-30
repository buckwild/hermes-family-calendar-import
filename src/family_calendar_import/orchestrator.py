from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from dotenv import load_dotenv

from .calendar_client import CalendarClient
from .converter import ensure_supported_format
from .flash_client import FlashClient, FlashClientError, FlashEvent
from .logging_config import setup_logging

load_dotenv()

logger = logging.getLogger(__name__)


@dataclass
class ImportSummary:
    detected_events: list[FlashEvent]
    created_event_ids: list[str]


class CalendarImportError(Exception):
    pass


def import_family_calendar_photo(photo_path: str) -> ImportSummary:
    setup_logging()
    logger.info("Starting import from %s", photo_path)

    calendar_id = os.getenv("FAMILY_CALENDAR_ID")
    service_account_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "google-calendar-service-account.json")
    logger.debug("calendar_id=%s service_account_file=%s", calendar_id, service_account_file)

    if not (calendar_id and os.path.exists(service_account_file)):
        raise CalendarImportError("Missing Google Calendar configuration")

    calendar_client = CalendarClient(service_account_file, calendar_id)
    flash_client = FlashClient()

    normalized_photo = ensure_supported_format(photo_path)
    logger.info("Processing normalized photo %s", normalized_photo)

    try:
        flash_events = flash_client.extract_events(normalized_photo)
    except FlashClientError as exc:
        logger.error("Flash event extraction failed: %s", exc)
        raise CalendarImportError(str(exc)) from exc

    if not flash_events:
        raise CalendarImportError("No events detected in the provided photo")

    logger.info("Detected %d event(s)", len(flash_events))

    calendar_events = []
    for event in flash_events:
        calendar_events.append(
            {
                "summary": event.title,
                "start": _to_calendar_datetime(event.start_date, event.start_time),
                "end": _to_calendar_datetime(event.end_date or event.start_date, event.end_time or event.start_time),
                "description": event.notes or "Imported from wall calendar",
                "location": event.location,
            }
        )

    logger.info("Inserting %d event(s) into calendar %s", len(calendar_events), calendar_id)
    try:
        inserted = calendar_client.insert_events(calendar_events)
    except Exception as exc:
        logger.error("Google Calendar insert failed: %s", exc, exc_info=True)
        raise CalendarImportError(f"Google Calendar insert failed: {exc}") from exc

    created_ids = [item.get("id", "") for item in inserted]
    logger.info("Successfully inserted %d event(s)", len(created_ids))

    return ImportSummary(
        detected_events=flash_events,
        created_event_ids=created_ids,
    )


def _to_calendar_datetime(date_str: str, time_str: str | None) -> dict:
    from datetime import datetime

    time_str = time_str or "00:00"
    dt_str = f"{date_str} {time_str}"
    dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
    return {
        "dateTime": dt.isoformat(),
        "timeZone": "America/Los_Angeles",
    }
