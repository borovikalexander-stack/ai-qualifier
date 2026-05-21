"""Тесты парсинга LLM-ответа и merge данных заявки."""
from app.services.runtime_service import merge_lead_data, parse_llm_json_response


def test_parse_llm_json_response_valid_json():
    result = parse_llm_json_response(
        '{"reply":"Здравствуйте","lead_update":{"phone":"+79990000000"},"should_handoff":true,"handoff_reason":"оставил телефон"}'
    )

    assert result["reply"] == "Здравствуйте"
    assert result["lead_update"]["phone"] == "+79990000000"
    assert result["should_handoff"] is True
    assert result["handoff_reason"] == "оставил телефон"


def test_parse_llm_json_response_json_fences():
    result = parse_llm_json_response(
        '```json\n{"reply":"Ответ","lead_update":{},"should_handoff":false,"handoff_reason":null}\n```'
    )

    assert result["reply"] == "Ответ"
    assert result["should_handoff"] is False


def test_parse_llm_json_response_invalid_json_fallback():
    result = parse_llm_json_response("обычный текст")

    assert set(result) == {"reply", "lead_update", "should_handoff", "handoff_reason"}
    assert result["reply"] == "обычный текст"
    assert result["lead_update"] == {}
    assert result["should_handoff"] is False


def test_parse_llm_json_response_strips_bom_and_whitespace():
    result = parse_llm_json_response(
        '\ufeff  {"reply":"Готово","lead_update":{},"should_handoff":false,"handoff_reason":null}  '
    )

    assert result["reply"] == "Готово"


def test_parse_llm_json_response_default_reply_when_empty():
    result = parse_llm_json_response(
        '{"reply":"   ","lead_update":{},"should_handoff":false,"handoff_reason":null}'
    )

    assert result["reply"].startswith("Извините")


def test_merge_lead_data_does_not_overwrite_with_null_or_empty():
    result = merge_lead_data(
        {"phone": "+79990000000", "city": "Москва"},
        {"phone": None, "city": "", "service": "  "},
    )

    assert result == {"phone": "+79990000000", "city": "Москва"}


def test_merge_lead_data_updates_non_empty_values():
    result = merge_lead_data(
        {"city": "Москва"},
        {"phone": "+79990000000", "service": "Проверка автомобиля"},
    )

    assert result["city"] == "Москва"
    assert result["phone"] == "+79990000000"
    assert result["service"] == "Проверка автомобиля"


def test_merge_lead_data_none_inputs():
    assert merge_lead_data(None, {"city": "Казань"}) == {"city": "Казань"}
    assert merge_lead_data({"city": "Казань"}, None) == {"city": "Казань"}
