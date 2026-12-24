"""MCP tool definitions for animation operations."""

from __future__ import annotations

# Built-in
from typing import Any

# Third-party
from fxhoudinimcp._sdk import Context

# Internal
from fxhoudinimcp.server import _get_bridge, mcp


@mcp.tool()
async def set_keyframe(
    ctx: Context,
    node_path: str,
    parm_name: str,
    frame: float,
    value: float,
    slope: float | None = None,
    accel: float | None = None,
    in_slope: float | None = None,
    in_accel: float | None = None,
    slope_auto: bool | None = None,
    in_slope_auto: bool | None = None,
    tie_handles: bool | None = None,
    accel_ratio: bool | None = None,
    expression: str | None = None,
) -> dict:
    """Set a single keyframe on a parameter, with full tangent control.

    A keyframe has TWO tangent handles: outgoing (slope/accel) and incoming
    (in_slope/in_accel). Setting an in_* value unties that handle from the
    outgoing one — that is the "untie handles" gesture of the Animation Editor.

    Trap: a fresh keyframe has accel = 0, which collapses the handle to zero
    length, so the segment interpolates LINEARLY however you set the slope.
    Give accel/in_accel (0.3-1.0 typically) or slope_auto=True for eases to
    appear at all. The result echoes the keyframe Houdini actually stored
    ("keyframe") plus any "warnings".

    Args:
        node_path: Node path.
        parm_name: Parameter name.
        frame: Frame number.
        value: Value at this keyframe.
        slope: Tangent slope leaving the keyframe.
        accel: Handle length (acceleration) leaving the keyframe.
        in_slope: Tangent slope entering the keyframe; unties the handles.
        in_accel: Handle length entering the keyframe; unties the handles.
        slope_auto: Let Houdini compute the outgoing slope (smooth tangent).
        in_slope_auto: Let Houdini compute the incoming slope.
        tie_handles: True re-ties the incoming handle to the outgoing one
            (mutually exclusive with in_slope/in_accel).
        accel_ratio: Keep in/out accelerations at a fixed ratio when the
            keyframe is later edited in the Animation Editor.
        expression: Interpolation function — "bezier()" (default), "linear()",
            "constant()" for a hold, "ease()", "cubic()".
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {
        "node_path": node_path,
        "parm_name": parm_name,
        "frame": frame,
        "value": value,
    }
    optional: dict[str, Any] = {
        "slope": slope,
        "accel": accel,
        "in_slope": in_slope,
        "in_accel": in_accel,
        "slope_auto": slope_auto,
        "in_slope_auto": in_slope_auto,
        "tie_handles": tie_handles,
        "accel_ratio": accel_ratio,
        "expression": expression,
    }
    params.update({k: v for k, v in optional.items() if v is not None})
    return await bridge.execute("animation.set_keyframe", params)


@mcp.tool()
async def set_keyframes(
    ctx: Context,
    node_path: str,
    parm_name: str,
    keyframes: list[dict],
) -> dict:
    """Batch-set multiple keyframes on a parameter, with full tangent control.

    Each entry takes the same keys as set_keyframe, including the incoming
    tangent side — same trap applies: without accel/in_accel the handles have
    zero length and the curve stays linear whatever the slope says.

    Args:
        node_path: Node path.
        parm_name: Parameter name.
        keyframes: List of dicts with "frame", "value", and optionally
            "slope", "accel", "in_slope", "in_accel", "slope_auto",
            "in_slope_auto", "tie_handles", "accel_ratio", "expression".
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "animation.set_keyframes",
        {
            "node_path": node_path,
            "parm_name": parm_name,
            "keyframes": keyframes,
        },
    )


@mcp.tool()
async def delete_keyframe(
    ctx: Context,
    node_path: str,
    parm_name: str,
    frame: float,
) -> dict:
    """Delete a keyframe at a specific frame.

    Args:
        node_path: Node path.
        parm_name: Parameter name.
        frame: Frame number to delete.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "animation.delete_keyframe",
        {"node_path": node_path, "parm_name": parm_name, "frame": frame},
    )


@mcp.tool()
async def get_keyframes(
    ctx: Context,
    node_path: str,
    parm_name: str,
) -> dict:
    """Get all keyframes on a parameter.

    Args:
        node_path: Node path.
        parm_name: Parameter name.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "animation.get_keyframes",
        {"node_path": node_path, "parm_name": parm_name},
    )


@mcp.tool()
async def set_frame(ctx: Context, frame: float) -> dict:
    """Set the current frame in the timeline.

    Args:
        frame: Frame number.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute("animation.set_frame", {"frame": frame})


@mcp.tool()
async def get_frame(ctx: Context) -> dict:
    """Get the current frame and FPS."""
    bridge = _get_bridge(ctx)
    return await bridge.execute("animation.get_frame", {})


@mcp.tool()
async def set_frame_range(ctx: Context, start: float, end: float) -> dict:
    """Set the global frame range.

    Args:
        start: Start frame.
        end: End frame.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "animation.set_frame_range",
        {"start": start, "end": end},
    )


@mcp.tool()
async def set_playback_range(ctx: Context, start: float, end: float) -> dict:
    """Set the playback range (green bar in the timeline).

    A range past the global frame range widens the global range to hold it
    (a graphical Houdini would clamp the playback range silently); the reply
    then has `frame_range_widened` with the global range before and after.
    That moves $FSTART/$FEND, so ROPs and caches left at their default range
    follow it.

    Args:
        start: Start frame.
        end: End frame.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "animation.set_playback_range",
        {"start": start, "end": end},
    )


@mcp.tool()
async def playbar_control(
    ctx: Context,
    action: str,
    real_time: bool | None = None,
    fps: float | None = None,
) -> dict:
    """Control playback: play, stop, or reverse.

    Args:
        action: One of "play", "stop", or "reverse".
        real_time: Enable or disable real-time playback.
        fps: Frames per second.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {"action": action}
    if real_time is not None:
        params["real_time"] = real_time
    if fps is not None:
        params["fps"] = fps
    return await bridge.execute("animation.playbar_control", params)
