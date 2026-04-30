from __future__ import annotations

import argparse
import json
import sys

from .orchestrator import CalendarImportError, import_family_calendar_photo


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a family calendar photo into Google Calendar")
    parser.add_argument("photo", help="Path to the calendar photo (JPEG/PNG)")
    args = parser.parse_args()

    try:
        summary = import_family_calendar_photo(args.photo)
    except CalendarImportError as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "detected_events": [event.__dict__ for event in summary.detected_events],
                "created_event_ids": summary.created_event_ids,
            },
            indent=2,
            default=str,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
