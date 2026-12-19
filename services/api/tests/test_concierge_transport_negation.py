"""Regression: a negated flight phrase must never be read as a flight preference."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.modules.concierge.orchestrator import (
    ConciergeOrchestrator,
    TurnOutcome,
    _extract_vietnamese_signals,
)
from app.modules.concierge.schemas import JourneyCanvasState, TravelPreferences
from app.modules.demo_planning.knowledge import Knowledge, load

WORKSPACE = Path(__file__).resolve().parents[4] / "adora-data-workspace"
# Mirrors the starter prompt in apps/web/src/lib/concierge-v2.ts.
STARTER_PROMPT = "Đi 4 ngày từ TP.HCM, không muốn đi máy bay."


@pytest.fixture(scope="module")
def knowledge() -> Knowledge:
    if not WORKSPACE.exists():
        pytest.skip("Accepted adora-data-workspace not present")
    return load(WORKSPACE)


@pytest.mark.parametrize(
    "text",
    [
        STARTER_PROMPT,
        "Không muốn đi máy bay",
        "khong di may bay",
        "Mình tránh máy bay",
        "Đừng chọn máy bay nhé",
        "Đừng đặt vé máy bay",
        "Tôi không thích bay",
        "Không đi bằng đường hàng không",
        "Sợ đi máy bay lắm",
        "Hạn chế chuyến bay",
        "Đi xe thay vì máy bay",
        "Máy bay thì không.",
    ],
)
def test_negated_flight_phrases_are_never_a_flight_preference(
    knowledge: Knowledge, text: str
) -> None:
    signals = _extract_vietnamese_signals(text, knowledge, TravelPreferences())
    assert signals.get("avoid_flight") is True
    assert signals.get("preferred_transport_mode") == "coach"


@pytest.mark.parametrize(
    "text",
    [
        "Đi máy bay cho nhanh",
        "Mình không ngại đi máy bay",
        "Không gian yên tĩnh, đi máy bay",
        "Đổi sang máy bay để tiết kiệm thời gian",
        "Tránh chuyến bay đêm",
        "Dùng máy bay",
    ],
)
def test_positive_flight_phrases_still_select_flight(knowledge: Knowledge, text: str) -> None:
    signals = _extract_vietnamese_signals(text, knowledge, TravelPreferences())
    assert signals.get("avoid_flight") is False
    assert signals.get("preferred_transport_mode") == "flight"


@pytest.mark.parametrize("text", ["Đi bảy ngày", "Không muốn bảy ngày, chỉ ba thôi"])
def test_unrelated_phrases_carry_no_transport_signal(knowledge: Knowledge, text: str) -> None:
    signals = _extract_vietnamese_signals(text, knowledge, TravelPreferences())
    assert "avoid_flight" not in signals
    assert "preferred_transport_mode" not in signals


async def test_starter_prompt_end_to_end_keeps_flights_out(knowledge: Knowledge) -> None:
    orchestrator = ConciergeOrchestrator(
        Settings(environment="test", gemini_enabled=False), knowledge
    )

    async def turn(text: str, canvas: JourneyCanvasState, seq: int) -> TurnOutcome:
        async for event in orchestrator.run_turn_stream(
            conversation_id="00000000-0000-0000-0000-000000000002",
            turn_seq=seq,
            history=[],
            user_text=text,
            canvas=canvas,
            ai_consent_granted=False,
        ):
            if event.event == "done":
                outcome: TurnOutcome = event.data["outcome"]
                return outcome
        raise AssertionError("turn finished without an outcome")

    discovery = await turn(STARTER_PROMPT, JourneyCanvasState(), 1)
    assert discovery.canvas.preferences.days == 4
    assert discovery.canvas.preferences.avoid_flight is True
    assert discovery.canvas.preferences.preferred_transport_mode == "coach"
    assert "không đi máy bay" in discovery.assistant_text

    planned = await turn("Chọn Đà Lạt.", discovery.canvas, 3)
    assert planned.canvas.selected_transport is not None
    assert planned.canvas.selected_transport.mode == "coach"
