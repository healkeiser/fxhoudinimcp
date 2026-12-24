"""get_scene_info.memory_usage is the process's resident memory, not always null.

It called hou.ui.memoryUsageMessage(), which HOM does not have, and the
except around it turned that into null on every platform.
"""

from __future__ import annotations

# Built-in
import os
import sys
import types
from unittest.mock import MagicMock

sys.modules.setdefault("hou", MagicMock())
sys.modules.setdefault("hdefereval", MagicMock())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "houdini", "scripts", "python"))

# Internal
import fxhoudinimcp_server.handlers.scene_handlers as scene  # noqa: E402


def _psutil(rss):
    process = types.SimpleNamespace(memory_info=lambda: types.SimpleNamespace(rss=rss))
    return types.SimpleNamespace(Process=lambda: process)


def test_memory_usage_is_the_resident_size_in_bytes(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", _psutil(4_151_492_608))
    assert scene.get_scene_info()["memory_usage"] == 4_151_492_608


def test_without_psutil_it_is_null_and_the_rest_still_answers(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", None)
    reply = scene.get_scene_info()
    assert reply["memory_usage"] is None
    assert "hip_file" in reply
