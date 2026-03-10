from __future__ import annotations

from src.core.ws.models import WSMessage, WSResponse


class TestWSMessage:
    def test_basic_message(self) -> None:
        msg = WSMessage(type="battle.action", payload={"action": "attack"})
        assert msg.type == "battle.action"
        assert msg.payload == {"action": "attack"}
        assert msg.request_id is None

    def test_message_with_request_id(self) -> None:
        msg = WSMessage(type="battle.forfeit", payload={}, request_id="req-123")
        assert msg.request_id == "req-123"

    def test_serialization_roundtrip(self) -> None:
        msg = WSMessage(type="test", payload={"key": "value"}, request_id="r1")
        json_str = msg.model_dump_json()
        restored = WSMessage.model_validate_json(json_str)
        assert restored == msg


class TestWSResponse:
    def test_basic_response(self) -> None:
        resp = WSResponse(type="battle.turn_result", payload={"events": []})
        assert resp.type == "battle.turn_result"
        assert resp.error is None

    def test_error_response(self) -> None:
        resp = WSResponse(
            type="error",
            payload={"code": "INVALID", "detail": "bad"},
            error=True,
        )
        assert resp.error is True

    def test_serialization_roundtrip(self) -> None:
        resp = WSResponse(
            type="test",
            payload={"data": 42},
            request_id="r2",
            error=False,
        )
        json_str = resp.model_dump_json()
        restored = WSResponse.model_validate_json(json_str)
        assert restored == resp
