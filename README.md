# Family Calendar Importer

Automates turning a photo of the family wall calendar into events on the shared Google Calendar.

Current primary flow:
- Receive image from Telegram (supports HEIC upload from iPhone)
- Convert to supported image format when needed
- Send image directly to OpenRouter model `google/gemini-2.0-flash-001`
- Parse structured events from model JSON output
- Insert events into Google Calendar

Deduplication behavior:
- Before inserting, the importer checks existing events in the target calendar.
- If an event with matching summary + start time (and compatible end/location) already exists,
  it is treated as a duplicate and skipped (existing event is reused).
- This prevents double-inserts when the same calendar image is uploaded more than once.

## Components

- `converter.py` – normalize image formats (HEIC/HEIF -> JPEG)
- `flash_client.py` – call OpenRouter vision model and extract structured events
- `calendar_client.py` – Google Calendar insert helpers
- `orchestrator.py` – orchestrates full import flow (`import_family_calendar_photo`)
- `telegram_bot.py` – Telegram handler (photo in, calendar events out)

Legacy support modules still present:
- `uploader.py`, `textract_client.py`, `event_parser.py`

## Setup

1. Copy `.env.example` to `.env`.
2. Set `OPENROUTER_API_KEY` in `.env`.
3. Ensure `OPENROUTER_MODEL=google/gemini-2.0-flash-001` (default is already set).
4. Ensure `GOOGLE_SERVICE_ACCOUNT_FILE` points to a valid service account JSON file.
5. Ensure `FAMILY_CALENDAR_ID` points to the target Google Calendar.
6. Install dependencies:
   - `python3 -m venv .venv`
   - `./.venv/bin/pip install -r requirements.txt`

Notes:
- The checked-in `requirements.txt` may include an old editable path from OpenClaw. If install fails,
  remove the `-e /home/openclaw/...` line and reinstall.

## Usage

CLI:

```bash
PYTHONPATH=src ./.venv/bin/python -m family_calendar_import /path/to/calendar_photo.jpg
```

Telegram bot:

```bash
PYTHONPATH=src ./.venv/bin/python -m family_calendar_import.telegram_bot
```

Then send `/import_calendar` with an attached photo, or just send a photo to the bot.
