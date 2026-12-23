"""Regression: keywords match whole Vietnamese words, and a rejected mode is never selected."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, cast

import pytest

from app.core.config import Settings
from app.modules.concierge.orchestrator import (
    ConciergeOrchestrator,
    TurnOutcome,
    _extract_vietnamese_signals,
)
from app.modules.concierge.provider import (
    ConciergeProvider,
    ProviderFunctionCall,
    ProviderStreamChunk,
)
from app.modules.concierge.schemas import JourneyCanvasState, TravelPreferences
from app.modules.concierge.tools import _cluster_from_text
from app.modules.demo_planning.knowledge import Knowledge, load_verified
from app.modules.demo_planning.regions import mentioned
from app.modules.discovery_survey.matching import _VN_KEYWORD_INTENTS


@pytest.fixture(scope="module")
def knowledge() -> Knowledge:
    return load_verified()


def read(knowledge: Knowledge, text: str, **current: object) -> dict[str, object]:
    prefs = TravelPreferences.model_validate(current)
    return _extract_vietnamese_signals(text, knowledge, prefs)


@pytest.mark.parametrize(
    "text",
    [
        "Lưu hành trình này",
        "đi nhanh 2 ngày",
        "Mình muốn đi nhanh",
        "Tìm khách sạn ở thành phố này",
        "Hân hạnh được gặp",
        "Mình bị hạn chế thời gian",
        "Dạo sông Hàn buổi tối",
        "Chuyến từ Hàn Quốc sang",
        "luu hanh trinh nay",
        "My dad thích đi biển",
        "Vé cho Hà Nội",
        "Đi thứ tư Đà Nẵng",
        "Mình muốn bay vào DAD",
    ],
)
def test_text_without_a_departure_sets_no_origin(knowledge: Knowledge, text: str) -> None:
    assert "origin" not in read(knowledge, text)


@pytest.mark.parametrize(
    ("text", "origin"),
    [
        ("bay từ HAN vào Đà Lạt", "HAN"),
        ("bay tu han vao Da Lat", "HAN"),
        ("từ Hà Nội đi Đà Lạt", "HAN"),
        ("HAN đi Đà Lạt", "HAN"),
        ("đi xe khách từ Sài Gòn", "SGN"),
        ("sgn", "SGN"),
        ("Sgn đi Đà Lạt", "SGN"),
        ("Xuất phát từ TP. Hồ Chí Minh", "SGN"),
        ("Bay từ SGN, ở Hà Nội 3 ngày", "SGN"),
        ("từ sân bay DAD", "DAD"),
        ("Đi Đà Lạt từ Đà Nẵng", "DAD"),
    ],
)
def test_departure_wording_and_codes_set_the_origin(
    knowledge: Knowledge, text: str, origin: str
) -> None:
    assert read(knowledge, text)["origin"] == origin


@pytest.mark.parametrize(
    "text",
    [
        "đi xem hoa ở Đà Lạt",
        "Cho mình xem thêm lựa chọn",
        "Xem lịch trình",
        "di xem hoa",
        "Đi xe máy quanh Đà Lạt",
        "Khách sạn có xe khách sạn đưa đón",
        "Ngắm mây bay ở Đà Lạt",
        "Bảy tháng nữa mới đi",
        "không đi tàu",
    ],
)
def test_lookalike_words_carry_no_transport_signal(knowledge: Knowledge, text: str) -> None:
    signals = read(knowledge, text)
    assert "preferred_transport_mode" not in signals
    assert "avoid_flight" not in signals


@pytest.mark.parametrize(
    "text",
    [
        "không muốn đi xe khách",
        "tránh đi xe khách",
        "tránh xe khách",
        "đừng chọn xe khách",
        "Không thích đi bằng xe khách",
        "bỏ xe khách",
        "Xe khách thì không.",
        "Không đi tàu hay xe khách",
        "Đi máy bay chứ không đi xe khách",
        "không muốn đi limousine",
    ],
)
def test_rejected_coach_is_never_selected(knowledge: Knowledge, text: str) -> None:
    assert read(knowledge, text)["preferred_transport_mode"] == "flight"


@pytest.mark.parametrize(
    "text",
    [
        "đi xe khách từ Sài Gòn",
        "Mình không ngại đi xe khách",
        "Đi xe khách, tránh chuyến bay đêm",
        "Không đi máy bay, đi xe khách",
        "Tránh xe khách đêm",
        "Đi đường bộ",
    ],
)
def test_wanted_coach_is_still_selected(knowledge: Knowledge, text: str) -> None:
    assert read(knowledge, text)["preferred_transport_mode"] == "coach"


def test_rejecting_both_modes_prefers_neither(knowledge: Knowledge) -> None:
    signals = read(knowledge, "Không đi máy bay hay xe khách")
    assert signals["avoid_flight"] is True
    assert signals["preferred_transport_mode"] == "local"


def test_rejecting_coach_keeps_an_earlier_flight_rejection(knowledge: Knowledge) -> None:
    signals = read(
        knowledge,
        "Không muốn đi xe khách",
        avoid_flight=True,
        preferred_transport_mode="coach",
    )
    assert signals["preferred_transport_mode"] == "local"
    assert "avoid_flight" not in signals


@pytest.mark.parametrize(
    "text",
    [
        "Không muốn đi máy bay",
        "đi xem hoa",
        "Mình cần hỗ trợ",
        "Họ muốn đi",
        "Địa điểm phổ biến",
        "Mình không đồng ý",
        "Xuất phát từ Hồ Chí Minh",
    ],
)
def test_lookalike_words_add_no_interest_or_crowd_preference(
    knowledge: Knowledge, text: str
) -> None:
    signals = read(knowledge, text)
    assert "interests" not in signals
    assert "crowd_preference" not in signals


@pytest.mark.parametrize("text", ["Thích biển", "di bien", "Dạo quanh hồ", "ven ho", "Lên núi"])
def test_landscape_words_still_add_nature(knowledge: Knowledge, text: str) -> None:
    assert read(knowledge, text)["interests"] == ["nature"]


@pytest.mark.parametrize(
    "text",
    ["Mình cần thuê xe", "Ngắm hoa huệ", "Tính giá lại giúp mình", "Cuối tuần về nhà nội"],
)
def test_lookalike_words_name_no_destination(knowledge: Knowledge, text: str) -> None:
    signals = read(knowledge, text)
    assert "cluster" not in signals
    assert "unsupported_label" not in signals


@pytest.mark.parametrize(
    ("text", "cluster"),
    [("Đi Huế", "hue"), ("di hue", "hue"), ("Đi Gia Lai", "pleiku"), ("di gia lai", "pleiku")],
)
def test_real_place_names_still_resolve(knowledge: Knowledge, text: str, cluster: str) -> None:
    signals = read(knowledge, text)
    assert signals["cluster"] == cluster
    assert "unsupported_label" not in signals


def test_a_region_without_itineraries_is_named_as_unsupported(knowledge: Knowledge) -> None:
    assert read(knowledge, "Đi Lai Châu")["unsupported_label"] == "Lai Châu"


@pytest.mark.parametrize("text", ["Cần thở một chút", "Ba bé nhỏ đi cùng", "Muốn hội ăn uống"])
def test_typed_accents_rule_out_similar_names(text: str) -> None:
    assert mentioned(text) == []


@pytest.mark.parametrize(
    ("text", "cluster"),
    [("Đà Nẳng", "danang-hoian"), ("Vũng Tầu", "vungtau"), ("sa pa", "sapa-bacha")],
)
def test_common_spelling_slips_still_name_the_region(text: str, cluster: str) -> None:
    assert mentioned(text) == [cluster]


def test_tool_destination_matching_uses_whole_words() -> None:
    assert _cluster_from_text("về nhà nội") is None
    assert _cluster_from_text("Hà Nội") == "hanoi"


def survey_intents(text: str) -> set[str]:
    return {i for pattern, mapped in _VN_KEYWORD_INTENTS if pattern.search(text) for i in mapped}


def test_survey_free_text_matches_whole_words() -> None:
    assert survey_intents("Cần thông tin về Hồ Chí Minh, lâu rồi chưa hồi âm") == set()
    assert survey_intents("Muốn dạo hồ và rừng thông") == {"nature"}


async def turn(
    knowledge: Knowledge,
    text: str,
    canvas: JourneyCanvasState,
    said: tuple[str, ...] = (),
    provider: ConciergeProvider | None = None,
) -> TurnOutcome:
    orchestrator = ConciergeOrchestrator(
        Settings(environment="test", gemini_enabled=False), knowledge, provider=provider
    )
    async for event in orchestrator.run_turn_stream(
        conversation_id="00000000-0000-0000-0000-000000000003",
        turn_seq=len(said) + 1,
        history=[{"role": "user", "content": message} for message in said],
        user_text=text,
        canvas=canvas,
        ai_consent_granted=provider is not None,
    ):
        if event.event == "done":
            outcome: TurnOutcome = event.data["outcome"]
            return outcome
    raise AssertionError("turn finished without an outcome")


BY_COACH = "Đi Đà Lạt 3 ngày từ TP.HCM bằng xe khách."


async def test_rejected_coach_replaces_a_selected_coach_end_to_end(knowledge: Knowledge) -> None:
    planned = await turn(knowledge, BY_COACH, JourneyCanvasState())
    assert planned.canvas.selected_transport is not None
    assert planned.canvas.selected_transport.mode == "coach"

    changed = await turn(knowledge, "Mình không muốn đi xe khách nữa.", planned.canvas)
    assert changed.canvas.selected_transport is not None
    assert changed.canvas.selected_transport.mode == "flight"


def assert_no_transport_chosen(outcome: TurnOutcome) -> None:
    canvas = outcome.canvas
    assert canvas.selected_transport is None
    assert canvas.preferences.transport_id is None
    if canvas.composition is not None and canvas.composition.composition is not None:
        assert canvas.composition.composition.inbound is None
        assert canvas.composition.composition.outbound is None


async def test_refusing_both_modes_selects_neither_and_asks(knowledge: Knowledge) -> None:
    first = await turn(
        knowledge,
        "Đi Đà Lạt 3 ngày từ TP.HCM, không đi máy bay hay xe khách.",
        JourneyCanvasState(),
    )
    assert_no_transport_chosen(first)
    assert "chấp nhận một trong hai" in first.assistant_text
    assert "0 điểm tham quan" not in first.assistant_text

    # The refusal outlives the message, and accepting one mode later lifts it.
    longer = await turn(knowledge, "Tăng lên 4 ngày", first.canvas)
    assert_no_transport_chosen(longer)
    assert "0 điểm tham quan" not in longer.assistant_text
    accepted = await turn(knowledge, "Vậy đi xe khách cũng được.", longer.canvas)
    assert accepted.canvas.selected_transport is not None
    assert accepted.canvas.selected_transport.mode == "coach"


async def test_refusing_both_modes_in_separate_messages(knowledge: Knowledge) -> None:
    planned = await turn(knowledge, BY_COACH, JourneyCanvasState())
    said = (BY_COACH, "Mình không muốn đi xe khách nữa.")
    by_air = await turn(knowledge, said[1], planned.canvas, said[:1])
    neither = await turn(knowledge, "Cũng không đi máy bay.", by_air.canvas, said)
    assert_no_transport_chosen(neither)
    assert "chấp nhận một trong hai" in neither.assistant_text


async def test_refusing_a_wanted_flight_still_offers_the_coach(knowledge: Knowledge) -> None:
    wish = "Đi Đà Lạt 3 ngày từ TP.HCM bằng máy bay."
    planned = await turn(knowledge, wish, JourneyCanvasState())
    changed = await turn(knowledge, "Không đi máy bay nữa.", planned.canvas, (wish,))
    assert changed.canvas.selected_transport is not None
    assert changed.canvas.selected_transport.mode == "coach"


async def test_confirmed_journey_proposal_drops_both_refused_modes(knowledge: Knowledge) -> None:
    planned = await turn(knowledge, BY_COACH, JourneyCanvasState())
    planned.canvas.confirmed_selections_locked = True
    changed = await turn(knowledge, "Không đi máy bay hay xe khách.", planned.canvas, (BY_COACH,))
    assert_no_transport_chosen(changed)


async def test_model_cannot_choose_a_mode_the_traveler_just_refused(knowledge: Knowledge) -> None:
    class InsistentProvider:
        """Asks for a coach although the traveller refused it, then answers."""

        async def stream_turn(
            self, *, continuation_round: int = 0, **_: Any
        ) -> AsyncIterator[ProviderStreamChunk]:
            if continuation_round == 0:
                yield ProviderStreamChunk(
                    kind="function_call",
                    function_call=ProviderFunctionCall(
                        name="compose_itinerary",
                        args={
                            "destination_id_or_cluster": "dalat",
                            "preferred_transport_mode": "coach",
                        },
                    ),
                )
            else:
                yield ProviderStreamChunk(kind="text_delta", text="Bạn muốn di chuyển thế nào?")

    outcome = await turn(
        knowledge,
        "Đi Đà Lạt 3 ngày, không đi máy bay hay xe khách.",
        JourneyCanvasState(),
        provider=cast(ConciergeProvider, InsistentProvider()),
    )
    assert outcome.mode == "live-ai"
    assert_no_transport_chosen(outcome)
