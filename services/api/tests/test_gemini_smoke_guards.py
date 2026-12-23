"""Smoke preparation cannot invoke the provider without explicit opt-in."""

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.core.config import Settings
from scripts import smoke_gemini


def test_default_is_preparation_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    request = AsyncMock(side_effect=AssertionError("No live requests authorized"))
    monkeypatch.setattr(smoke_gemini.GeminiProvider, "request", request)
    monkeypatch.setattr("sys.argv", ["smoke_gemini.py"])
    smoke_gemini.main()
    assert '"live_calls": 0' in capsys.readouterr().out
    request.assert_not_awaited()


def test_cli_flag_alone_is_insufficient(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADORA_PE02L_LIVE_SMOKE", raising=False)
    monkeypatch.setattr("sys.argv", ["smoke_gemini.py", "--approve-live"])
    with pytest.raises(SystemExit):
        smoke_gemini.main()


@pytest.mark.asyncio
async def test_existing_ledger_cannot_be_overwritten(tmp_path: Path) -> None:
    ledger = tmp_path / "existing.json"
    ledger.write_text("unchanged", encoding="utf-8")
    with pytest.raises(ValueError, match="fresh"):
        await smoke_gemini.run(ledger, Settings(_env_file=None))
    assert ledger.read_text() == "unchanged"
