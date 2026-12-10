"""A failed tool tells the model why, on mcp 1 and mcp 2 alike."""

from __future__ import annotations

# Built-in
from importlib.metadata import version

# Third-party
import pytest

# Internal
import fxhoudinimcp.resources  # noqa: F401  (registers the resources)
import fxhoudinimcp.tools  # noqa: F401  (registers all tools on import)
from fxhoudinimcp._sdk import ToolError
from fxhoudinimcp.errors import ConnectionError
from fxhoudinimcp.server import mcp, tool_error_message


@pytest.mark.asyncio
async def test_a_tool_refusal_reaches_the_model_with_its_reason():
    with pytest.raises(ToolError, match="give 1 to 64 with step >= 1"):
        await mcp.call_tool("render_sheet", {"start": 1, "end": 100})


def test_no_houdini_says_so():
    error = ConnectionError("Cannot connect to Houdini at http://localhost:8100.")
    assert tool_error_message(error) == "Cannot connect to Houdini at http://localhost:8100."


def test_an_unexpected_failure_names_its_type():
    assert tool_error_message(KeyError("hip")) == "KeyError: 'hip'"


@pytest.mark.skipif(
    version("mcp").startswith("2.0."),
    reason="mcp 2.0 turns every resource failure into a ValueError of its own.",
)
@pytest.mark.asyncio
async def test_a_resource_with_no_houdini_says_so(monkeypatch):
    from fxhoudinimcp import server

    class NoHoudini:
        async def execute(self, *args, **kwargs):
            raise ConnectionError("Cannot connect to Houdini at http://localhost:8100.")

    monkeypatch.setattr(server, "_bridge", NoHoudini())
    with pytest.raises(Exception, match="Cannot connect to Houdini"):
        await mcp.read_resource("houdini://scene/info")
    with pytest.raises(Exception, match="Cannot connect to Houdini"):
        await mcp.read_resource("houdini://scene/nodes/obj")
