from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _history_and_env_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every test's command history and .env out of the project's own files."""
    monkeypatch.setenv("APHIAM_HISTORY_DIR", str(tmp_path / "history"))
    monkeypatch.setenv("APHIAM_ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.delenv("APHIAM_COMMAND_ID", raising=False)
    monkeypatch.delenv("APHIAM_COMMAND_ORIGIN", raising=False)
