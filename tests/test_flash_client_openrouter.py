import json

from family_calendar_import.flash_client import FlashClient, FlashClientError


def test_extract_response_text_supports_string_content():
    payload = {
        "choices": [
            {
                "message": {
                    "content": '[{"title":"A","start":{"date":"2026-04-20","time":"09:00"},"end":null,"location":null,"notes":null}]'
                }
            }
        ]
    }

    text = FlashClient._extract_response_text(payload)

    parsed = json.loads(text)
    assert isinstance(parsed, list)
    assert parsed[0]["title"] == "A"


def test_extract_response_text_supports_typed_text_array():
    payload = {
        "choices": [
            {
                "message": {
                    "content": [
                        {
                            "type": "text",
                            "text": '[{"title":"B","start":{"date":"2026-04-21","time":"10:00"},"end":null,"location":null,"notes":null}]',
                        }
                    ]
                }
            }
        ]
    }

    text = FlashClient._extract_response_text(payload)

    parsed = json.loads(text)
    assert parsed[0]["title"] == "B"


def test_extract_response_text_rejects_unknown_content_shape():
    payload = {"choices": [{"message": {"content": [{"type": "image", "url": "x"}]}}]}

    try:
        FlashClient._extract_response_text(payload)
    except FlashClientError as exc:
        assert "Unsupported OpenRouter content format" in str(exc)
    else:
        raise AssertionError("Expected FlashClientError for unsupported content shape")
