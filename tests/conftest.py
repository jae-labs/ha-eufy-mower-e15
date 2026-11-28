"""Pytest configuration allowing API tests to run without full Home Assistant installed."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

if importlib.util.find_spec("homeassistant") is None:
    root = Path(__file__).resolve().parent.parent
    cc_pkg = types.ModuleType("custom_components")
    cc_pkg.__path__ = [str(root / "custom_components")]
    sys.modules.setdefault("custom_components", cc_pkg)

    e15_pkg = types.ModuleType("custom_components.eufy_mower_e15")
    e15_pkg.__path__ = [str(root / "custom_components" / "eufy_mower_e15")]
    sys.modules.setdefault("custom_components.eufy_mower_e15", e15_pkg)
