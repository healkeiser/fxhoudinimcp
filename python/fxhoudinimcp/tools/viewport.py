"""MCP tool definitions for Houdini viewport and UI operations.

Provides tools for inspecting and controlling Houdini's viewport panes,
display modes, camera assignment, screenshot capture, network editor
navigation, and error node discovery.
"""

from __future__ import annotations

# Built-in
import asyncio
import os
import tempfile
import time
from typing import Any

# Third-party
from fxhoudinimcp._sdk import Context

# Internal
from fxhoudinimcp.server import _get_bridge, mcp


def capture_path(output_path: str | None, prefix: str) -> str:
    """``output_path``, or a fresh PNG under the temp dir when none was given.

    Without it the agent had to invent a path on every capture. The temp dir
    is this process's, which is Houdini's machine unless FXHOUDINIMCP_BIND
    opened the plugin to remote clients; pass a shared path then.
    """
    if output_path:
        return output_path
    folder = os.path.join(tempfile.gettempdir(), "fxhoudinimcp")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{prefix}_{time.time_ns() // 1_000_000}.png")


@mcp.tool()
async def list_panes(ctx: Context) -> dict:
    """List all visible pane tabs in the Houdini UI."""
    bridge = _get_bridge(ctx)
    return await bridge.execute("viewport.list_panes", {})


@mcp.tool()
async def get_viewport_info(
    ctx: Context,
    pane_name: str | None = None,
) -> dict:
    """Get viewport settings for a pane tab.

    Args:
        pane_name: Pane tab name.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {}
    if pane_name is not None:
        params["pane_name"] = pane_name
    return await bridge.execute("viewport.get_viewport_info", params)


@mcp.tool()
async def set_viewport_camera(
    ctx: Context,
    camera_path: str,
    pane_name: str | None = None,
) -> dict:
    """Set the viewport to look through a specific camera.

    Args:
        camera_path: Camera node path, or a USD camera prim path for a
            Solaris viewport. The result reports the camera the viewport is
            actually looking through, and fails if it did not take.
        pane_name: Pane tab name.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {"camera_path": camera_path}
    if pane_name is not None:
        params["pane_name"] = pane_name
    return await bridge.execute("viewport.set_viewport_camera", params)


@mcp.tool()
async def set_viewport_display(
    ctx: Context,
    display_mode: str | None = None,
    pane_name: str | None = None,
    environment_background: bool | None = None,
    reference_plane: bool | None = None,
    point_size: float | None = None,
    color_scheme: str | None = None,
) -> dict:
    """Set how the viewport draws: shading, environment background, grid,
    particle point size, colour scheme. Any of them in one call; each is read
    back in the reply.

    Args:
        display_mode: One of 'wireframe', 'shaded', 'smooth', 'smooth_wire',
            'hidden_line', 'flat', 'flat_wire', 'matcap', 'matcap_wire'.
        pane_name: Pane tab name.
        environment_background: False hides an environment (dome) light's
            map behind the scene, True shows it. Set on every view of the
            viewer; the reply reads it back per view.
        reference_plane: False hides the reference plane (the grid), True
            shows it.
        point_size: Diameter in pixels of particles drawn as points, on every
            view of the viewer.
        color_scheme: 'dark', 'darkgrey', 'grey' or 'light', on every view.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {}
    for key, value in (
        ("display_mode", display_mode),
        ("pane_name", pane_name),
        ("environment_background", environment_background),
        ("reference_plane", reference_plane),
        ("point_size", point_size),
        ("color_scheme", color_scheme),
    ):
        if value is not None:
            params[key] = value
    return await bridge.execute("viewport.set_viewport_display", params)


@mcp.tool()
async def set_viewport_renderer(
    ctx: Context,
    renderer: str,
    pane_name: str | None = None,
) -> dict:
    """Set the viewport's Hydra rendering delegate for live preview.

    Use this during lookdev to preview materials and lighting directly in the
    viewport instead of writing full renders to disk.

    Args:
        renderer: Renderer name. The result reports the delegate that is
            actually active afterwards, read back from Houdini rather than
            inferred from a setter not raising.
        renderer: Renderer name — "GL", "Storm", "Karma CPU", "Karma XPU", etc. Case-insensitive partial match.
        pane_name: Pane tab name.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {"renderer": renderer}
    if pane_name is not None:
        params["pane_name"] = pane_name
    return await bridge.execute("viewport.set_viewport_renderer", params)


@mcp.tool()
async def frame_selection(
    ctx: Context,
    pane_name: str | None = None,
) -> dict:
    """Frame the current selection in the viewport.

    Args:
        pane_name: Pane tab name.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {}
    if pane_name is not None:
        params["pane_name"] = pane_name
    return await bridge.execute("viewport.frame_selection", params)


@mcp.tool()
async def frame_all(
    ctx: Context,
    pane_name: str | None = None,
    node_paths: list[str] | None = None,
    bounds: list[float] | None = None,
) -> dict:
    """Frame all geometry in the viewport, or only some nodes or a box.

    Args:
        pane_name: Pane tab name.
        node_paths: Frame just these objects or SOPs (their world bounds),
            not the spread of everything in the scene. An object frames what
            it draws: a null its marker, a camera or a light its icon.
        bounds: Frame [xmin, ymin, zmin, xmax, ymax, zmax], world space. A
            point is framed as a 1-unit cube around it (`padded` in the reply).
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {}
    for key, value in (("pane_name", pane_name), ("node_paths", node_paths), ("bounds", bounds)):
        if value is not None:
            params[key] = value
    return await bridge.execute("viewport.frame_all", params)


@mcp.tool()
async def set_viewport_direction(
    ctx: Context,
    direction: str | None = None,
    pane_name: str | None = None,
    rotation: list[float] | None = None,
    pivot: list[float] | None = None,
    distance: float | None = None,
) -> dict:
    """Set the viewport to a standard viewing direction, or place the free view.

    rotation/pivot/distance orbit the viewport's own (non-camera) view:
    rotation [rx, ry, rz] in degrees about the pivot, distance from it. The
    reply reads the view back. Looking through a camera, move the camera.

    Args:
        direction: "front", "back", "top", "bottom", "left", "right", or "perspective".
        pane_name: Pane tab name.
        rotation: [rx, ry, rz] degrees for the free view.
        pivot: [x, y, z] the free view orbits.
        distance: Distance of the free view from its pivot along its view
            axis (the dolly); a sideways pan is not counted in it.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {}
    for key, value in (
        ("direction", direction),
        ("pane_name", pane_name),
        ("rotation", rotation),
        ("pivot", pivot),
        ("distance", distance),
    ):
        if value is not None:
            params[key] = value
    return await bridge.execute("viewport.set_viewport_direction", params)


@mcp.tool()
async def capture_screenshot(
    ctx: Context,
    output_path: str | None = None,
    pane_name: str | None = None,
    settle_seconds: float = 0,
) -> dict:
    """Capture a screenshot of the viewport or a specific pane tab.

    A pane behind another tab, a minimised window or a flat one-colour image
    is an error, not a capture.

    The image is written to disk only; open ``output_path`` with your file
    reader to look at it. Prefer get_geometry_info, get_node_info or
    get_scene_summary unless visual confirmation is genuinely needed.
    The frame is the viewport's own size and view. For a set size,
    render_viewport(resolution=...); to frame one object first,
    frame_all(node_paths=...), and for frames of one scale across a
    comparison sheet, frame_all(bounds=...) with the same box before each
    capture.
    A Scene Viewer capture names the network it shows (`viewer_network`);
    `viewer_note` says when that is a DOP network, drawn as the simulation's
    objects rather than the SOP display, or a SOP subnet, drawn as its own
    display node rather than the object's output; `visible_objects_note`,
    when the viewport's Visible Objects pattern leaves out the object the
    viewer is in, so the frame shows none of it.

    Args:
        output_path: Image file path; variables ($JOB) are expanded. Default: a
            new PNG in the temp dir.
        pane_name: Pane tab name.
        settle_seconds: Wait this long before capturing, without blocking
            Houdini, so a Karma viewport can converge after a change. Use
            this instead of a shell sleep between calls. Capped at 120.
    """
    bridge = _get_bridge(ctx)
    if settle_seconds > 0:
        await asyncio.sleep(min(settle_seconds, 120))
    params: dict[str, Any] = {"output_path": capture_path(output_path, "screenshot")}
    if pane_name is not None:
        params["pane_name"] = pane_name
    return await bridge.execute("viewport.capture_screenshot", params)


@mcp.tool()
async def capture_network_editor(
    ctx: Context,
    output_path: str | None = None,
    node_path: str | None = None,
) -> dict:
    """Capture a screenshot of the network editor.

    A pane behind another tab, a minimised window or a flat one-colour image
    is an error, not a capture.

    With node_path the view is put on that node at once (no animated flight),
    and the reply says what the frame shows: visible_bounds, node_bounds and
    node_in_view, all in network space.

    The image is written to disk only; open ``output_path`` with your file
    reader to look at it. Prefer get_node_info or list_children for inspecting
    node connections unless visual confirmation of wiring is genuinely needed.

    Args:
        output_path: Image file path; variables ($JOB) are expanded. Default: a
            new PNG in the temp dir.
        node_path: Node path to frame before capture.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {"output_path": capture_path(output_path, "network")}
    if node_path is not None:
        params["node_path"] = node_path
    return await bridge.execute("viewport.capture_network_editor", params)


@mcp.tool()
async def set_current_network(
    ctx: Context,
    network_path: str,
    other_objects: str | None = "hide",
) -> dict:
    """Navigate the network editor to a network; the viewer follows it in.

    Call it on the network you build in. By default the viewer then hides
    every other object (the viewport's Y hotkey, no display flag touched), so
    the work is seen on its own and the rest of the scene does not cook.

    A DOP network becomes the current one, where DOP shelf tools build (the
    reply names `current_dop_network`), as entering it in Houdini does; with
    other_objects=None that is all it changes besides the editor.

    A Visible Objects pattern (saved with the hip) that leaves this object
    out is set back to "*", named in `visible_objects_reset`.

    A node that is not a network (a SOP) is made current in its own network,
    named in `entered` and `current_node`.

    Args:
        network_path: Network path to navigate to.
        other_objects: "hide" (default), "ghost", "show", or null to leave
            the viewer as it is.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "viewport.set_current_network",
        {"network_path": network_path, "other_objects": other_objects},
    )


@mcp.tool()
async def find_error_nodes(
    ctx: Context,
    root_path: str = "/",
) -> dict:
    """Find all nodes with errors or warnings in the scene.

    Args:
        root_path: Root node path to search from.
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "viewport.find_error_nodes",
        {"root_path": root_path},
    )


@mcp.tool()
async def log_status(
    ctx: Context,
    message: str,
    severity: str = "message",
) -> dict:
    """Display a status message in Houdini's status bar.

    Call this at the START of every major step so the user can follow
    along in real time without having to inspect tool call logs.
    Examples: "Creating base geometry...", "Wiring SOP chain...",
    "Setting up pyro simulation...", "Assigning materials...".

    Args:
        message: Status message to display (keep it short and human-readable).
        severity: "message" (default), "important", "warning", or "error".
    """
    bridge = _get_bridge(ctx)
    return await bridge.execute(
        "viewport.log_status",
        {"message": message, "severity": severity},
    )


@mcp.tool()
async def set_viewer_context(
    ctx: Context,
    network_path: str,
    current_node: str | None = None,
    pane_name: str | None = None,
) -> dict:
    """Point the Scene Viewer at a network, and optionally a node inside it.

    set_current_network moves the network EDITOR; this moves the VIEWER. That is
    what decides whether a scene graph view exists, so it is the prerequisite for
    previewing a USD stage or setting a Hydra delegate: call this with "/stage"
    before set_viewport_renderer or before binding a USD camera prim.

    The result reports is_scene_graph_view, which is the question you are usually
    really asking.

    Args:
        network_path: Network for the viewer to display, e.g. "/stage".
        current_node: Node inside it to make current, which selects the stage a
            Solaris viewport shows.
        pane_name: Pane tab name.
    """
    bridge = _get_bridge(ctx)
    params: dict[str, Any] = {"network_path": network_path}
    if current_node is not None:
        params["current_node"] = current_node
    if pane_name is not None:
        params["pane_name"] = pane_name
    return await bridge.execute("viewport.set_viewer_context", params)
