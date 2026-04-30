#!/usr/bin/env python3
"""Clear all events from the family calendar."""
import os
import sys

# add source to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from family_calendar_import.calendar_client import CalendarClient

CALENDAR_ID = (
    "a45cd9b759290b0bb102e532ceebba7a2e9cd9cabd5549224c9dabe026cb7bb4"
    "@group.calendar.google.com"
)
SERVICE_ACCOUNT = "/home/procvar/.hermes/family-calendar-import/google-calendar-service-account.json"

client = CalendarClient(SERVICE_ACCOUNT, CALENDAR_ID)

page_token = None
total = 0
batch = 0
while True:
    resp = client.service.events().list(
        calendarId=client.calendar_id,
        pageToken=page_token,
        maxResults=2500,
    ).execute()
    items = resp.get("items", [])
    if not items:
        break
    for ev in items:
        client.service.events().delete(
            calendarId=client.calendar_id, eventId=ev["id"]
        ).execute()
        total += 1
        print(f"Deleted ({total}): {ev.get('summary', '(no title)')}")
    page_token = resp.get("nextPageToken")
    if not page_token:
        break

print(f"\nDone. Cleared {total} events from calendar.")
