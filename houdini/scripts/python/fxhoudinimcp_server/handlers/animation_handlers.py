"""Animation handlers for FXHoudini-MCP.

Provides tools for keyframing, frame control, playback range, and
playbar control.
"""

from __future__ import annotations

# Built-in
import math

# Third-party
import hou

# Internal
from fxhoudinimcp_server.dispatcher import register_handler

###### Helpers


def _get_parm(node_path: str, parm_name: str) -> hou.Parm:
    """Return a parameter object or raise if the node/parm is not found."""
    node = hou.node(node_path)
    if node is None:
        raise hou.NodeError(f"Node not found: {node_path}")
    parm = node.parm(parm_name)
    if parm is None:
        raise hou.OperationFailed(
            f"Parameter '{parm_name}' not found on node '{node_path}'. "
            f"Available parameters: {[p.name() for p in node.parms()[:30]]}"
        )
    return parm


def _keyframe_to_dict(key: hou.Keyframe) -> dict:
    """Convert a hou.Keyframe to a plain Python dict.

    ``in_slope`` / ``in_accel`` are ``None`` when that side is *tied* to the
    outgoing side (Houdini raises ``KeyframeValueNotSet`` for a tied side), so
    the companion ``slope_tied`` / ``accel_tied`` flags say whether ``None``
    means "mirrors the outgoing handle" or "not set at all".
    """
    result = {
        "frame": key.frame(),
        "value": key.value(),
    }
    try:
        result["slope"] = key.slope()
    except Exception:
        result["slope"] = None
    try:
        result["accel"] = key.accel()
    except Exception:
        result["accel"] = None
    try:
        expr = key.expression()
        result["expression"] = expr if expr else None
    except Exception:
        result["expression"] = None
    try:
        result["in_slope"] = key.inSlope()
    except Exception:
        result["in_slope"] = None
    try:
        result["in_accel"] = key.inAccel()
    except Exception:
        result["in_accel"] = None
    for field, method in (
        ("slope_tied", "isSlopeTied"),
        ("accel_tied", "isAccelTied"),
        ("slope_auto", "isSlopeAuto"),
        ("in_slope_auto", "isInSlopeAuto"),
        ("accel_ratio", "isAccelInterpretedAsRatio"),
    ):
        try:
            result[field] = bool(getattr(key, method)())
        except Exception:
            result[field] = None
    return result


def _build_keyframe(spec: dict) -> hou.Keyframe:
    """Build a hou.Keyframe from a plain dict describing both tangent sides.

    Recognised keys: ``frame``, ``value``, ``expression``, ``slope``, ``accel``,
    ``in_slope``, ``in_accel``, ``slope_auto``, ``in_slope_auto``,
    ``tie_handles``, ``accel_ratio``.

    Order matters: ``setInSlope`` / ``setInAccel`` untie the handle, so they run
    after the outgoing side; ``tie_handles=True`` re-ties and therefore runs last.
    """
    frame = spec.get("frame")
    value = spec.get("value")
    if frame is None or value is None:
        raise hou.OperationFailed(f"Each keyframe must have 'frame' and 'value'. Got: {spec}")

    in_slope = spec.get("in_slope")
    in_accel = spec.get("in_accel")
    tie_handles = spec.get("tie_handles")

    if tie_handles is True and (in_slope is not None or in_accel is not None):
        raise hou.OperationFailed(
            "tie_handles=True ties the incoming handle to the outgoing one, so "
            "in_slope/in_accel would be discarded. Pass one or the other."
        )
    if tie_handles is False and in_slope is None and in_accel is None:
        raise hou.OperationFailed(
            "tie_handles=False unties the incoming handle, which only means "
            "something once it has its own values: pass in_slope and/or in_accel."
        )

    key = hou.Keyframe()
    key.setFrame(float(frame))
    key.setValue(float(value))

    expression = spec.get("expression")
    if expression is not None:
        key.setExpression(str(expression))

    accel_ratio = spec.get("accel_ratio")
    if accel_ratio is not None:
        key.interpretAccelAsRatio(bool(accel_ratio))

    slope = spec.get("slope")
    if slope is not None:
        key.setSlope(float(slope))
    accel = spec.get("accel")
    if accel is not None:
        key.setAccel(float(accel))

    if in_slope is not None:
        key.setInSlope(float(in_slope))
    if in_accel is not None:
        key.setInAccel(float(in_accel))

    slope_auto = spec.get("slope_auto")
    if slope_auto is not None:
        key.setSlopeAuto(bool(slope_auto))
    in_slope_auto = spec.get("in_slope_auto")
    if in_slope_auto is not None:
        key.setInSlopeAuto(bool(in_slope_auto))

    if tie_handles is True:
        key.unsetInSlope()
        key.unsetInAccel()

    return key


def _tangent_warnings(spec: dict, applied: dict | None) -> list:
    """Flag the silent trap: a slope with zero acceleration is still a line.

    A fresh ``hou.Keyframe`` carries ``accel = 0``, which collapses the bezier
    handle to zero length — the segment then interpolates linearly no matter
    what slope was asked for, and nothing says so.
    """
    if not applied:
        return []
    expression = applied.get("expression")
    if expression not in (None, "", "bezier()"):
        return []
    touched_slope = any(
        spec.get(name) is not None for name in ("slope", "in_slope", "slope_auto", "in_slope_auto")
    )
    if not touched_slope:
        return []
    if applied.get("accel") or applied.get("in_accel"):
        return []
    return [
        "Tangent slope was set but acceleration is 0 on both sides: a new "
        "keyframe defaults to accel=0, which collapses the tangent handle to "
        "zero length and makes the segment interpolate linearly. Pass accel / "
        "in_accel (0.3-1.0 is a usual range) for the slope to shape the curve."
    ]


def _read_back_keyframe(parm: hou.Parm, frame: float) -> dict | None:
    """Return the keyframe Houdini actually stored at ``frame``, as a dict."""
    for key in parm.keyframes():
        if abs(key.frame() - float(frame)) < 0.0001:
            return _keyframe_to_dict(key)
    return None


###### Handlers


def _set_keyframe(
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
    """Set a single keyframe on a parameter, both tangent sides included."""
    parm = _get_parm(node_path, parm_name)

    spec = {
        "frame": frame,
        "value": value,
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
    parm.setKeyframe(_build_keyframe(spec))
    applied = _read_back_keyframe(parm, frame)

    return {
        "node_path": node_path,
        "parm_name": parm_name,
        "frame": frame,
        "value": value,
        "slope": slope,
        "accel": accel,
        "in_slope": in_slope,
        "in_accel": in_accel,
        "keyframe": applied,
        "warnings": _tangent_warnings(spec, applied),
        "status": "keyframe_set",
    }


def _set_keyframes(
    node_path: str,
    parm_name: str,
    keyframes: list,
) -> dict:
    """Batch-set multiple keyframes on a parameter.

    Each entry is a dict taking the same keys as ``_set_keyframe``: ``frame``,
    ``value``, ``slope``, ``accel``, ``in_slope``, ``in_accel``, ``slope_auto``,
    ``in_slope_auto``, ``tie_handles``, ``accel_ratio``, ``expression``.
    """
    parm = _get_parm(node_path, parm_name)

    if not keyframes:
        raise hou.OperationFailed("keyframes list must not be empty.")

    for kf_data in keyframes:
        parm.setKeyframe(_build_keyframe(kf_data))
    # Read back only once every key is in: an auto slope is computed from the
    # neighbouring keys, and a key read right after its own write has none yet.
    applied_keys = []
    warnings = []
    for kf_data in keyframes:
        applied = _read_back_keyframe(parm, kf_data.get("frame"))
        applied_keys.append(applied)
        warnings.extend(_tangent_warnings(kf_data, applied))

    return {
        "node_path": node_path,
        "parm_name": parm_name,
        "keyframes_set": len(applied_keys),
        "keyframes": applied_keys,
        "warnings": sorted(set(warnings)),
        "status": "keyframes_set",
    }


def _delete_keyframe(
    node_path: str,
    parm_name: str,
    frame: float,
) -> dict:
    """Delete a keyframe at the specified frame."""
    parm = _get_parm(node_path, parm_name)

    # Find the keyframe at the given frame
    existing_keys = parm.keyframes()
    found = False
    for key in existing_keys:
        if abs(key.frame() - frame) < 0.0001:
            parm.deleteKeyframeAtFrame(key.frame())
            found = True
            break

    if not found:
        raise hou.OperationFailed(
            f"No keyframe found at frame {frame} on parameter '{parm_name}' of node '{node_path}'."
        )

    return {
        "node_path": node_path,
        "parm_name": parm_name,
        "deleted_frame": frame,
        "remaining_keyframes": len(parm.keyframes()),
        "status": "keyframe_deleted",
    }


def _get_keyframes(
    node_path: str,
    parm_name: str,
) -> dict:
    """Get all keyframes on a parameter."""
    parm = _get_parm(node_path, parm_name)

    keys = parm.keyframes()
    keyframe_list = [_keyframe_to_dict(k) for k in keys]

    return {
        "node_path": node_path,
        "parm_name": parm_name,
        "keyframe_count": len(keyframe_list),
        "keyframes": keyframe_list,
    }


def _set_frame(frame: float) -> dict:
    """Set the current frame.

    Args:
        frame: Frame number. Non-numeric input used to reach hou.setFrame and come
            back as "in method 'setFrame', argument 1 of type 'double'", a SWIG
            binding message that names neither the argument nor this server.
    """
    try:
        frame = float(frame)
    except (TypeError, ValueError):
        raise ValueError(f"frame must be a number, not {type(frame).__name__}: {frame!r}") from None
    hou.setFrame(frame)
    return {
        "frame": hou.frame(),
        "status": "frame_set",
    }


def _get_frame() -> dict:
    """Get the current frame."""
    return {
        "frame": hou.frame(),
        "fps": hou.fps(),
    }


def _set_frame_range(start: float, end: float) -> dict:
    """Set the global frame range."""
    if start >= end:
        raise hou.OperationFailed(f"start ({start}) must be less than end ({end}).")
    hou.playbar.setFrameRange(start, end)

    # Read back actual values
    actual_start, actual_end = hou.playbar.frameRange()
    return {
        "start": actual_start,
        "end": actual_end,
        "status": "frame_range_set",
    }


def _set_playback_range(start: float, end: float) -> dict:
    """Set the playback range, widening the global range when Houdini clamps it.

    A graphical Houdini clamps a playback range to the global one without a
    word: 1-1200 asked of a 1-240 scene answered start 1, end 240,
    "playback_range_set" (22.0.368). hython keeps 1-1200 as asked, so the
    global range is widened only when the read-back shows the clamp. Widening
    moves $FSTART/$FEND, and with them every ROP and File Cache left at its
    default range; the reply names the global range before and after.
    """
    if not (math.isfinite(start) and math.isfinite(end)):
        raise hou.OperationFailed(f"start ({start}) and end ({end}) must be finite frames.")
    if start >= end:
        raise hou.OperationFailed(f"start ({start}) must be less than end ({end}).")
    global_start, global_end = hou.playbar.frameRange()
    hou.playbar.setPlaybackRange(start, end)
    actual_start, actual_end = hou.playbar.playbackRange()
    clamped = (start < global_start and actual_start > start) or (
        end > global_end and actual_end < end
    )
    if clamped:
        hou.playbar.setFrameRange(min(start, global_start), max(end, global_end))
        hou.playbar.setPlaybackRange(start, end)
        actual_start, actual_end = hou.playbar.playbackRange()

    result = {
        "start": actual_start,
        "end": actual_end,
        "status": "playback_range_set",
    }
    if clamped:
        result["frame_range_widened"] = {
            "from": [global_start, global_end],
            "to": list(hou.playbar.frameRange()),
            "note": "$FSTART/$FEND moved with it: ROPs and caches at their default "
            "range now cover the wider one.",
        }
    return result


def _playbar_control(
    action: str,
    real_time: bool | None = None,
    fps: float | None = None,
) -> dict:
    """Control playback: play, stop, or reverse."""
    action = action.lower().strip()
    valid_actions = ("play", "stop", "reverse")
    if action not in valid_actions:
        raise hou.OperationFailed(f"Invalid action '{action}'. Must be one of: {valid_actions}")

    # Apply optional settings before acting
    if real_time is not None:
        hou.playbar.setRealTime(real_time)

    if fps is not None:
        if fps <= 0:
            raise hou.OperationFailed(f"fps must be positive, got {fps}")
        hou.setFps(fps)

    if action == "play":
        hou.playbar.play()
    elif action == "stop":
        hou.playbar.stop()
    elif action == "reverse":
        hou.playbar.reverse()

    return {
        "action": action,
        "current_frame": hou.frame(),
        "is_playing": hou.playbar.isPlaying(),
        "real_time": hou.playbar.isRealTime(),
        "fps": hou.fps(),
        "status": "playbar_action_executed",
    }


###### Registration

register_handler("animation.set_keyframe", _set_keyframe)
register_handler("animation.set_keyframes", _set_keyframes)
register_handler("animation.delete_keyframe", _delete_keyframe)
register_handler("animation.get_keyframes", _get_keyframes)
register_handler("animation.set_frame", _set_frame)
register_handler("animation.get_frame", _get_frame)
register_handler("animation.set_frame_range", _set_frame_range)
register_handler("animation.set_playback_range", _set_playback_range)
register_handler("animation.playbar_control", _playbar_control)
