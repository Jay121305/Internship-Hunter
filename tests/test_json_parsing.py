import pytest

from pipeline.llm.base import InvalidLLMJSONError, extract_json_object


def test_extract_json_object_from_fenced_response():
    text = "Here is the result:\n```json\n{\"category\": \"AI Startup\", \"score\": 91}\n```"

    assert extract_json_object(text) == {"category": "AI Startup", "score": 91}


def test_extract_json_object_from_leading_text():
    text = "Sure. {\"ok\": true, \"nested\": {\"x\": 1}} Thanks"

    assert extract_json_object(text) == {"ok": True, "nested": {"x": 1}}


def test_extract_json_object_rejects_missing_json():
    with pytest.raises(InvalidLLMJSONError):
        extract_json_object("no json here")
