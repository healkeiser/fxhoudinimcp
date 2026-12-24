"""Keyframes reach both tangent handles, and the reply is what Houdini stored.

set_keyframe(s) knew only the outgoing slope and accel: an ease into a key, a
hold or a smooth (auto) tangent could not be asked for, and a slope without an
acceleration made a straight line without a word.
"""

from __future__ import annotations

# Built-in
import os
import sys
from unittest.mock import MagicMock

# Third-party
import pytest

# Mock Houdini modules before importing the in-Houdini server package
sys.modules.setdefault("hou", MagicMock())
sys.modules.setdefault("hdefereval", MagicMock())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "houdini", "scripts", "python"))

# Internal
import fxhoudinimcp_server.handlers.animation_handlers as anim  # noqa: E402

from fxhoudinimcp.tools.animation import set_keyframe, set_keyframes  # noqa: E402


class _OperationFailed(Exception):
    pass


class _NotSet(Exception):
    """Stands in for hou.KeyframeValueNotSet — raised by a tied/unset side."""


class _FakeKeyframe:
    """Records the HOM calls a real hou.Keyframe would receive.

    Tie semantics mirror the live H22 API: setInSlope/setInAccel untie the
    incoming side, unsetInSlope/unsetInAccel tie it back.
    """

    def __init__(self):
        self.calls = []
        self._frame = None
        self._value = None
        self._slope = None
        self._accel = None
        self._in_slope = None
        self._in_accel = None
        self._expression = None
        self.slope_auto = None
        self.in_slope_auto = None
        self.ratio = None

    # -- setters ---------------------------------------------------------
    def setFrame(self, v):
        self.calls.append(("setFrame", v))
        self._frame = v

    def setValue(self, v):
        self.calls.append(("setValue", v))
        self._value = v

    def setSlope(self, v):
        self.calls.append(("setSlope", v))
        self._slope = v

    def setAccel(self, v):
        self.calls.append(("setAccel", v))
        self._accel = v

    def setInSlope(self, v):
        self.calls.append(("setInSlope", v))
        self._in_slope = v

    def setInAccel(self, v):
        self.calls.append(("setInAccel", v))
        self._in_accel = v

    def setSlopeAuto(self, v):
        self.calls.append(("setSlopeAuto", v))
        self.slope_auto = v

    def setInSlopeAuto(self, v):
        self.calls.append(("setInSlopeAuto", v))
        self.in_slope_auto = v

    def setExpression(self, v):
        self.calls.append(("setExpression", v))
        self._expression = v

    def interpretAccelAsRatio(self, v):
        self.calls.append(("interpretAccelAsRatio", v))
        self.ratio = v

    def unsetInSlope(self):
        self.calls.append(("unsetInSlope", None))
        self._in_slope = None

    def unsetInAccel(self):
        self.calls.append(("unsetInAccel", None))
        self._in_accel = None

    # -- getters ---------------------------------------------------------
    def frame(self):
        return self._frame

    def value(self):
        return self._value

    def slope(self):
        return self._slope if self._slope is not None else 0.0

    def accel(self):
        return self._accel if self._accel is not None else 0.0

    def inSlope(self):
        if self._in_slope is None:
            raise _NotSet("tied")
        return self._in_slope

    def inAccel(self):
        if self._in_accel is None:
            raise _NotSet("tied")
        return self._in_accel

    def expression(self):
        if self._expression is None:
            return "bezier()"
        return self._expression

    def isSlopeTied(self):
        return self._in_slope is None

    def isAccelTied(self):
        return self._in_accel is None

    def isSlopeAuto(self):
        return bool(self.slope_auto)

    def isInSlopeAuto(self):
        return bool(self.in_slope_auto)

    def isAccelInterpretedAsRatio(self):
        return bool(self.ratio)


class _FakeParm:
    """A parameter that stores the keyframes handed to it."""

    def __init__(self):
        self.keys = []

    def setKeyframe(self, key):
        self.keys = [k for k in self.keys if k.frame() != key.frame()]
        self.keys.append(key)

    def keyframes(self):
        return tuple(self.keys)


@pytest.fixture
def hou_env(monkeypatch):
    """Give the mocked hou real Keyframe/exception behaviour."""
    monkeypatch.setattr(anim.hou, "OperationFailed", _OperationFailed, raising=False)
    monkeypatch.setattr(anim.hou, "Keyframe", _FakeKeyframe, raising=False)


@pytest.fixture
def parm(monkeypatch, hou_env):
    """Route _get_parm to a fake parameter."""
    fake = _FakeParm()
    monkeypatch.setattr(anim, "_get_parm", lambda node_path, parm_name: fake)
    return fake


def _calls(parm, index=0):
    return dict(parm.keys[index].calls)


class TestBuildKeyframe:
    def test_incoming_side_reaches_hom(self, hou_env):
        key = anim._build_keyframe(
            {"frame": 1, "value": 0.0, "slope": 0.5, "accel": 0.4, "in_slope": 0.0, "in_accel": 0.9}
        )
        assert dict(key.calls)["setInSlope"] == 0.0
        assert dict(key.calls)["setInAccel"] == 0.9
        # The regression this whole entry is about: the outgoing side alone
        # cannot express an asymmetric handle.
        assert key.isSlopeTied() is False
        assert key.isAccelTied() is False

    def test_outgoing_side_runs_before_incoming(self, hou_env):
        # setInSlope/setInAccel untie; reversing the order would let the
        # outgoing setter re-tie and silently drop the incoming values.
        key = anim._build_keyframe(
            {"frame": 1, "value": 0.0, "slope": 1.0, "accel": 0.4, "in_slope": 2.0, "in_accel": 0.9}
        )
        names = [name for name, _ in key.calls]
        assert names.index("setSlope") < names.index("setInSlope")
        assert names.index("setAccel") < names.index("setInAccel")

    def test_untouched_sides_are_left_alone(self, hou_env):
        key = anim._build_keyframe({"frame": 1, "value": 0.0})
        assert [name for name, _ in key.calls] == ["setFrame", "setValue"]

    def test_auto_and_ratio_and_expression_forwarded(self, hou_env):
        key = anim._build_keyframe(
            {
                "frame": 5,
                "value": 2.0,
                "slope_auto": True,
                "in_slope_auto": True,
                "accel_ratio": False,
                "expression": "linear()",
            }
        )
        calls = dict(key.calls)
        assert calls["setSlopeAuto"] is True
        assert calls["setInSlopeAuto"] is True
        assert calls["interpretAccelAsRatio"] is False
        assert calls["setExpression"] == "linear()"

    def test_tie_handles_true_reties_last(self, hou_env):
        key = anim._build_keyframe({"frame": 1, "value": 0.0, "slope": 1.0, "tie_handles": True})
        names = [name for name, _ in key.calls]
        assert names[-2:] == ["unsetInSlope", "unsetInAccel"]
        assert key.isSlopeTied() is True

    def test_tie_true_with_in_values_is_rejected(self, hou_env):
        with pytest.raises(_OperationFailed, match="one or the other"):
            anim._build_keyframe({"frame": 1, "value": 0.0, "tie_handles": True, "in_slope": 1.0})

    def test_tie_false_without_in_values_is_rejected(self, hou_env):
        with pytest.raises(_OperationFailed, match="in_slope"):
            anim._build_keyframe({"frame": 1, "value": 0.0, "tie_handles": False})

    def test_missing_frame_or_value_is_rejected(self, hou_env):
        with pytest.raises(_OperationFailed, match="'frame' and 'value'"):
            anim._build_keyframe({"frame": 1})

    def test_zero_is_not_treated_as_unset(self, hou_env):
        # 0.0 is a meaningful slope (a flat handle) — the whole point of the
        # lesson this came from.
        key = anim._build_keyframe({"frame": 1, "value": 0.0, "in_slope": 0.0, "in_accel": 0.0})
        calls = dict(key.calls)
        assert calls["setInSlope"] == 0.0
        assert calls["setInAccel"] == 0.0


class TestSetKeyframe:
    def test_incoming_tangent_is_applied_and_read_back(self, parm):
        result = anim._set_keyframe(
            "/obj/cam1",
            "tx",
            1.0,
            0.0,
            slope=0.0,
            accel=0.4,
            in_slope=0.0,
            in_accel=0.9,
        )
        assert result["status"] == "keyframe_set"
        assert result["keyframe"]["in_accel"] == 0.9
        assert result["keyframe"]["accel_tied"] is False
        assert result["warnings"] == []

    def test_readback_reports_tied_side_as_none(self, parm):
        result = anim._set_keyframe("/obj/cam1", "tx", 1.0, 0.0, slope=1.0, accel=0.5)
        assert result["keyframe"]["in_slope"] is None
        assert result["keyframe"]["slope_tied"] is True

    def test_slope_without_accel_warns_instead_of_silently_flattening(self, parm):
        result = anim._set_keyframe("/obj/cam1", "tx", 1.0, 0.0, slope=2.0)
        assert len(result["warnings"]) == 1
        assert "linearly" in result["warnings"][0]

    def test_no_warning_when_accel_shapes_the_handle(self, parm):
        result = anim._set_keyframe("/obj/cam1", "tx", 1.0, 0.0, slope=2.0, accel=0.5)
        assert result["warnings"] == []

    def test_no_warning_on_a_plain_keyframe(self, parm):
        assert anim._set_keyframe("/obj/cam1", "tx", 1.0, 0.0)["warnings"] == []

    def test_no_warning_when_interpolation_ignores_tangents(self, parm):
        result = anim._set_keyframe("/obj/cam1", "tx", 1.0, 0.0, slope=2.0, expression="linear()")
        assert result["warnings"] == []


class TestSetKeyframesBatch:
    def test_batch_takes_the_same_tangent_keys_as_the_single_form(self, parm):
        result = anim._set_keyframes(
            "/obj/cam1",
            "rx",
            [
                {
                    "frame": 1,
                    "value": -90.0,
                    "slope": 0.0,
                    "accel": 0.3,
                    "in_slope": 0.0,
                    "in_accel": 0.3,
                },
                {
                    "frame": 145,
                    "value": 0.0,
                    "slope_auto": True,
                    "in_slope_auto": True,
                    "accel": 0.5,
                    "in_accel": 0.5,
                },
            ],
        )
        assert result["keyframes_set"] == 2
        assert result["keyframes"][0]["in_accel"] == 0.3
        assert result["keyframes"][1]["slope_auto"] is True
        assert _calls(parm, 1)["setInSlopeAuto"] is True

    def test_batch_shares_the_builder_with_the_single_form(self, parm, monkeypatch):
        seen = []
        real = anim._build_keyframe
        monkeypatch.setattr(
            anim, "_build_keyframe", lambda spec: (seen.append(spec), real(spec))[1]
        )
        anim._set_keyframe("/obj/cam1", "tx", 1.0, 0.0, in_accel=0.5)
        anim._set_keyframes("/obj/cam1", "tx", [{"frame": 2, "value": 1.0, "in_accel": 0.5}])
        assert [s["in_accel"] for s in seen] == [0.5, 0.5]

    def test_batch_warnings_are_deduplicated(self, parm):
        result = anim._set_keyframes(
            "/obj/cam1",
            "tx",
            [{"frame": 1, "value": 0.0, "slope": 1.0}, {"frame": 10, "value": 5.0, "slope": 1.0}],
        )
        assert len(result["warnings"]) == 1

    def test_empty_list_is_rejected(self, parm):
        with pytest.raises(_OperationFailed, match="must not be empty"):
            anim._set_keyframes("/obj/cam1", "tx", [])

    def test_bad_entry_is_rejected(self, parm):
        with pytest.raises(_OperationFailed, match="'frame' and 'value'"):
            anim._set_keyframes("/obj/cam1", "tx", [{"frame": 1}])


class TestSetKeyframeToolParams:
    @pytest.mark.asyncio
    async def test_only_given_params_are_forwarded(self, mock_ctx, mock_bridge):
        await set_keyframe(mock_ctx, node_path="/obj/cam1", parm_name="tx", frame=1.0, value=0.0)
        mock_bridge.execute.assert_called_once_with(
            "animation.set_keyframe",
            {"node_path": "/obj/cam1", "parm_name": "tx", "frame": 1.0, "value": 0.0},
        )

    @pytest.mark.asyncio
    async def test_full_tangent_signature_reaches_the_bridge(self, mock_ctx, mock_bridge):
        await set_keyframe(
            mock_ctx,
            node_path="/obj/cam1",
            parm_name="tx",
            frame=1.0,
            value=0.0,
            slope=0.0,
            accel=0.4,
            in_slope=0.0,
            in_accel=0.9,
            slope_auto=True,
            in_slope_auto=False,
            accel_ratio=False,
            expression="bezier()",
        )
        params = mock_bridge.execute.call_args[0][1]
        assert params["in_slope"] == 0.0
        assert params["in_accel"] == 0.9
        assert params["slope_auto"] is True
        assert params["in_slope_auto"] is False
        assert params["accel_ratio"] is False
        assert params["expression"] == "bezier()"

    @pytest.mark.asyncio
    async def test_tie_handles_reaches_the_bridge(self, mock_ctx, mock_bridge):
        await set_keyframe(
            mock_ctx, node_path="/obj/cam1", parm_name="tx", frame=1.0, value=0.0, tie_handles=True
        )
        assert mock_bridge.execute.call_args[0][1]["tie_handles"] is True

    @pytest.mark.asyncio
    async def test_batch_passes_entries_through_untouched(self, mock_ctx, mock_bridge):
        keys = [{"frame": 1, "value": 0.0, "in_slope": 0.0, "in_accel": 0.9}]
        await set_keyframes(mock_ctx, node_path="/obj/cam1", parm_name="tx", keyframes=keys)
        mock_bridge.execute.assert_called_once_with(
            "animation.set_keyframes",
            {"node_path": "/obj/cam1", "parm_name": "tx", "keyframes": keys},
        )
