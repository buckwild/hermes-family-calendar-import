#!/usr/bin/env python3
"""Hermes integration wrapper: run family calendar import on a given photo path."""
from __future__ import annotations

import argparse
import json
import sys
import os

# Make sure family_calendar_import is importable regardless of CWD
_project_root = os.path.dirname(os.path.abspath(__file__))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from family_calendar_import.orchestrator import (
    CalendarImportError,
    import_family_calendar_photo,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Hermes-triggered family calendar import")
    parser.add_argument("photo_path", help="Path to the calendar photo")
    args = parser.parse_args()

    if not os.path.exists(args.photo_path):
        print(f"Photo not found: {args.photo_path}", file=sys.stderr)
        return 1

    try:
        summary = import_family_calendar_photo(args.photo_path)
    except CalendarImportError as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1

    result = {
        "detected_events": [
            {
                "title": e.title,
                "start_date": e.start_date,
                "start_time": e.start_time,
                "end_date": e.end_date,
                "end_time": e.end_time,
                "location": e.location,
                "notes": e.notes,
            }
            for e in summary.detected_events
        ],
        "created_event_ids": summary.created_event_ids,
    }
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
