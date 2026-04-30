from family_calendar_import.calendar_client import CalendarClient


class _FakeExec:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class _FakeEventsAPI:
    def __init__(self, existing_items=None):
        self.existing_items = existing_items or []
        self.insert_calls = []
        self.list_calls = []

    def list(self, **kwargs):
        self.list_calls.append(kwargs)
        return _FakeExec({"items": list(self.existing_items)})

    def insert(self, **kwargs):
        self.insert_calls.append(kwargs)
        payload = {"id": "new-id", **kwargs.get("body", {})}
        return _FakeExec(payload)


class _FakeService:
    def __init__(self, events_api):
        self._events_api = events_api

    def events(self):
        return self._events_api


def _build_client(existing_items=None):
    api = _FakeEventsAPI(existing_items=existing_items)
    client = CalendarClient.__new__(CalendarClient)
    client.calendar_id = "family-calendar"
    client.service = _FakeService(api)
    return client, api


def _sample_event(summary="Soccer", start="2026-04-29T17:00:00", end="2026-04-29T18:00:00"):
    return {
        "summary": summary,
        "description": "Imported from wall calendar",
        "location": "School Field",
        "start": {"dateTime": start, "timeZone": "America/Los_Angeles"},
        "end": {"dateTime": end, "timeZone": "America/Los_Angeles"},
    }


def test_insert_events_skips_duplicate_and_returns_existing_event():
    existing = {
        "id": "existing-123",
        "summary": "Soccer",
        "start": {"dateTime": "2026-04-29T17:00:00", "timeZone": "America/Los_Angeles"},
        "end": {"dateTime": "2026-04-29T18:00:00", "timeZone": "America/Los_Angeles"},
        "location": "School Field",
    }
    client, api = _build_client(existing_items=[existing])

    inserted = client.insert_events([_sample_event()])

    assert len(inserted) == 1
    assert inserted[0]["id"] == "existing-123"
    assert len(api.insert_calls) == 0
    assert len(api.list_calls) == 1


def test_insert_events_inserts_when_no_duplicate_found():
    client, api = _build_client(existing_items=[])

    inserted = client.insert_events([_sample_event(summary="Dentist")])

    assert len(inserted) == 1
    assert inserted[0]["id"] == "new-id"
    assert len(api.insert_calls) == 1
    assert len(api.list_calls) == 1
