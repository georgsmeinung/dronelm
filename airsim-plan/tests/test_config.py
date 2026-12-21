"""Tests for the Settings dataclass."""
from __future__ import annotations

import os

from airsim_plan.config import Settings, get_settings


def test_settings_defaults() -> None:
    s = Settings()
    assert s.lmstudio_base_url.startswith("http://")
    assert 0.0 <= s.planner_temperature <= 1.0
    assert isinstance(s.default_ignore_classes, list)


def test_settings_env_overrides(monkeypatch, tmp_path) -> None:
    # OLLAMA_MODEL tiene prioridad sobre LMSTUDIO_MODEL (config/.env define OLLAMA_MODEL).
    monkeypatch.setenv("OLLAMA_MODEL", "custom-llm")
    monkeypatch.setenv("LMSTUDIO_MODEL", "otro-llm")
    monkeypatch.setenv("DEFAULT_TAKEOFF_ALT", "-25.5")
    # Ruta absoluta en la plataforma actual ("/tmp/..." no lo es en Windows).
    monkeypatch.setenv("MISSION_DIR", str(tmp_path))
    s = Settings()
    assert s.lmstudio_model == "custom-llm"
    assert s.default_takeoff_alt == -25.5
    assert s.mission_dir == tmp_path


def test_settings_lmstudio_model_fallback(monkeypatch) -> None:
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("LMSTUDIO_MODEL", "custom-llm")
    assert Settings().lmstudio_model == "custom-llm"


def test_get_settings_caches() -> None:
    a = get_settings()
    b = get_settings()
    assert a is b
