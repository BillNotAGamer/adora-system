"""F-13: refusals, changed destinations, money and party wording, read without any catalogue."""

from __future__ import annotations

from typing import Any

import pytest

from app.modules.concierge.orchestrator import _destination_norm, _norm, _trip_norm
from app.modules.concierge.trip_signals import (
    duration_signals,
    money_signals,
    party_signals,
    read_destination,
    refused_earlier,
    unsupported_origin,
)
from app.modules.concierge.vietnamese_signals import as_typed, detect_origin


@pytest.mark.parametrize(
    ("text", "chosen", "refused"),
    [
        ("không thích Đà Nẵng", None, ["danang-hoian"]),
        ("Khong di Da Lat", None, ["dalat"]),
        ("Tránh Hà Nội giúp mình", None, ["hanoi"]),
        ("Đà Lạt thì không", None, ["dalat"]),
        ("không đi Đà Lạt nữa, chuyển sang Hà Nội", "hanoi", ["dalat"]),
        ("Đổi từ Hà Nội sang Đà Lạt", "dalat", ["hanoi"]),
        ("Chuyển điểm đến thành Hội An", "danang-hoian", []),
        ("Đi Đà Lạt thay vì Đà Nẵng", "dalat", ["danang-hoian"]),
        ("Thay vì Đà Nẵng thì đi Đà Lạt", "dalat", ["danang-hoian"]),
        ("Không thích Đà Nẵng hay Hà Nội, đi Đà Lạt", "dalat", ["danang-hoian", "hanoi"]),
        ("Không thích nơi đông đúc, đi Đà Lạt", "dalat", []),
        ("Mình không ngại đi Đà Nẵng", "danang-hoian", []),
        ("Không chỉ Đà Lạt đẹp đâu", "dalat", []),
        ("Đi Đà Nẵng không?", "danang-hoian", []),
        ("Đà Nẵng thôi", "danang-hoian", []),
        ("Đi Đà Nẵng và Hội An 4 ngày", "danang-hoian", []),
        ("Ở Hà Nội 3 ngày", "hanoi", []),
        ("Mình ở Hà Nội, muốn đi chơi", None, []),
        ("Bay từ Hà Nội vào Đà Nẵng", "danang-hoian", []),
        ("Chuyến từ Hà Nội sang Đà Nẵng", "danang-hoian", []),
        ("Đi Đà Lạt rồi về Hà Nội", "dalat", []),
    ],
)
def test_destination_wording(text: str, chosen: str | None, refused: list[str]) -> None:
    reading = read_destination(_destination_norm(as_typed(text)))
    assert (reading.chosen, sorted(reading.refused)) == (chosen, sorted(refused))
    assert reading.unclear == []


@pytest.mark.parametrize(
    ("text", "unclear"),
    [
        ("Không biết nên đi Đà Lạt hay Đà Nẵng", ["dalat", "danang-hoian"]),
        ("Hà Nội hoặc Đà Lạt đều được", ["hanoi", "dalat"]),
        ("Không thích Đà Nẵng, thích Hội An", ["danang-hoian"]),
    ],
)
def test_two_readings_are_reported_as_unclear(text: str, unclear: list[str]) -> None:
    reading = read_destination(_destination_norm(as_typed(text)))
    assert reading.chosen is None
    assert reading.unclear == unclear


def test_a_refusal_lasts_until_the_place_is_chosen_again() -> None:
    said = [_destination_norm(t) for t in ("Không thích Đà Nẵng", "Tránh Hà Nội")]
    assert refused_earlier(said) == ["danang-hoian", "hanoi"]
    assert refused_earlier([*said, _destination_norm("Thôi đi Đà Nẵng")]) == ["hanoi"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ngân sách 5 triệu", {"budget_vnd": 5_000_000}),
        ("khoảng 5tr", {"budget_vnd": 5_000_000}),
        ("5tr5", {"budget_vnd": 5_500_000}),
        ("5 triệu rưỡi", {"budget_vnd": 5_500_000}),
        ("7,5 triệu", {"budget_vnd": 7_500_000}),
        ("5.000.000 đ", {"budget_vnd": 5_000_000}),
        ("800k", {"budget_vnd": 800_000}),
        ("10 - 15 triệu", {"budget_vnd": 15_000_000}),
        ("từ 10 đến 15 triệu", {"budget_vnd": 15_000_000}),
        ("Đi 3 ngày", {}),
    ],
)
def test_stated_budgets(text: str, expected: dict[str, Any]) -> None:
    assert money_signals(_trip_norm(text), None) == expected


def test_a_budget_per_person_needs_the_group_size() -> None:
    norm = _trip_norm("3 triệu/người")
    assert money_signals(norm, 4) == {"budget_vnd": 12_000_000}
    assert money_signals(norm, None) == {"budget_per_person_vnd": 3_000_000}
    assert party_signals(norm, None) == {}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2 người lớn 1 bé", {"travelers": 3}),
        ("hai người lớn và hai trẻ em", {"travelers": 4}),
        ("vợ chồng mình và 2 con", {"travelers": 4}),
        ("hai vợ chồng", {"travelers": 2}),
        ("Đi 4 người", {"travelers": 4}),
        ("gia đình 4 người", {"travelers": 4}),
        ("đi cùng 2 bạn", {"travelers": 3}),
        ("4 người, trong đó có 1 bé", {"travelers": 4}),
        ("đi một mình", {"travelers": 1}),
        ("15 người", {"travelers_out_of_range": 15}),
        ("đi với 1 bé", {"ask_party": "1 bé"}),
        ("đi cùng gia đình", {"ask_party": "gia đình"}),
        ("Đi Đà Lạt 3 ngày", {}),
    ],
)
def test_party_wording(text: str, expected: dict[str, Any]) -> None:
    assert party_signals(_trip_norm(text), None) == expected


def test_relative_party_changes_start_from_the_current_group() -> None:
    assert party_signals(_trip_norm("thêm 1 người"), 2) == {"travelers": 3}
    assert party_signals(_trip_norm("bớt một người"), 3) == {"travelers": 2}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Đi bảy ngày", {"days": 7}),
        ("ba ngày", {"days": 3}),
        ("Không muốn bảy ngày, chỉ ba thôi", {}),
        ("Không muốn 5 ngày, chỉ 3 ngày thôi", {"days": 3}),
        ("10 ngày", {"days_out_of_range": 10}),
        ("nửa ngày", {"short_trip": "half_day"}),
        ("một ngày", {"short_trip": "one_day"}),
        ("đi 1 tuần", {"days": 7}),
        ("thêm 1 ngày", {"days": 5}),
        ("bớt 1 ngày", {"days": 3}),
        ("2 ngày nữa đi", {}),
        ("bay ngày 5 tháng 1", {}),
        ("khởi hành tháng 5 ngày 3", {}),
    ],
)
def test_duration_wording(text: str, expected: dict[str, Any]) -> None:
    assert duration_signals(_trip_norm(text), 4) == expected


def test_origins() -> None:
    names = [("can tho", "Cần Thơ"), ("hue", "Huế")]

    def lacking(text: str) -> str | None:
        return unsupported_origin(text, _trip_norm(text), names)

    assert lacking("Từ Cần Thơ đi Đà Lạt") == "Cần Thơ"
    assert lacking("Đi Cần Thơ") is None
    assert detect_origin("Từ Đà Lạt ra Hà Nội", _norm("Từ Đà Lạt ra Hà Nội")) == "DLI"
