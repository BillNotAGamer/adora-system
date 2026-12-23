"""Exact adapter contracts; no cloud or database provisioning."""

from pathlib import Path

import pytest

from app.infrastructure.baseline_compatibility import (
    ADAPTED_SEARCH_PATH,
    BASELINE_CHECKSUMS,
    ORIGINAL_SEARCH_PATH,
    adapt_statement,
    verify_baseline,
)

ROOT = Path(__file__).resolve().parents[3]


def test_known_baseline_and_exactly_one_allowed_transformation() -> None:
    verify_baseline(ROOT)
    sql = (ROOT / "infrastructure/db/sql/0001_adora_baseline.sql").read_text(encoding="utf-8")
    statements = [
        s.strip()
        for s in "\n".join(
            line for line in sql.splitlines() if not line.lstrip().startswith("--")
        ).split(";")
        if s.strip()
    ]
    adapted = [adapt_statement(s) for s in statements]
    assert [(a, b) for a, b in zip(statements, adapted, strict=True) if a != b] == [
        (ORIGINAL_SEARCH_PATH, ADAPTED_SEARCH_PATH),
    ]
    for unchanged in (
        "SELECT 'SET search_path TO adora, public'",
        ORIGINAL_SEARCH_PATH + ";",
        "SET search_path TO other, public",
    ):
        assert adapt_statement(unchanged) == unchanged


@pytest.mark.parametrize("relative", BASELINE_CHECKSUMS)
def test_artifact_tampering_fails_closed(tmp_path: Path, relative: str) -> None:
    for path in BASELINE_CHECKSUMS:
        destination = tmp_path / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((ROOT / path).read_bytes())
    with (tmp_path / relative).open("ab") as output:
        output.write(b"\n-- unexpected change\n")
    with pytest.raises(ValueError, match="checksum"):
        verify_baseline(tmp_path)


def test_known_checkout_line_endings_are_portable(tmp_path: Path) -> None:
    for path in BASELINE_CHECKSUMS:
        destination = tmp_path / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        canonical = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
        destination.write_bytes(canonical.replace(b"\n", b"\r\n"))
    verify_baseline(tmp_path)
