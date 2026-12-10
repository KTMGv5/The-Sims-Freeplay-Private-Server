"""Global pytest fixtures guaranteeing hermetic SQLite + open-admin defaults even when `.env` exists."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_env_for_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SFP_DATABASE_URL", "")
    monkeypatch.setenv("SFP_ADMIN_AUTH_ENABLED", "false")
    monkeypatch.setenv("SFP_ADMIN_PORTAL_PATH", "/_sfp_master")
