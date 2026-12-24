"""On a MaterialX VOP the bare parameter is the default signature's phantom.

`mtlxmultiply` with signature color3 and in2_color3 = (0.2, 0.4, 0.6) answered
get_parameter("in2") with 1.0: the hidden float of the default signature exists
and evaluates, and nothing said which parameter was live.
"""

from __future__ import annotations

# Built-in
import os
import sys
from unittest.mock import MagicMock

# Third-party
import pytest

sys.modules.setdefault("hou", MagicMock())
sys.modules.setdefault("hdefereval", MagicMock())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "houdini", "scripts", "python"))

# Internal
import fxhoudinimcp_server.handlers.parameter_handlers as parms  # noqa: E402

TAG = "sidefx::shader_parmname"


class _Type:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class _Template:
    def __init__(self, type_name="Float", tags=None, label=""):
        self._type = _Type(type_name)
        self._tags = tags or {}
        self._label = label

    def type(self):
        return self._type

    def tags(self):
        return self._tags

    def label(self):
        return self._label

    def isHidden(self):
        return False


class _Parm:
    def __init__(self, name, value, tags=None):
        self._name = name
        self._value = value
        self._template = _Template(tags=tags)
        self._tuple = None

    def name(self):
        return self._name

    def tuple(self):
        return self._tuple or _Tuple([self], self._name)

    def eval(self):
        return self._value

    def evalAsString(self):
        return str(self._value)

    def rawValue(self):
        return str(self._value)

    def parmTemplate(self):
        return self._template

    def isLocked(self):
        return False

    def isAtDefault(self):
        return self._value == 1.0

    def keyframes(self):
        return []

    def expression(self):
        return ""

    def expressionLanguage(self):
        return _Type("Hscript")

    def set(self, value):
        self._value = value


class _Tuple:
    def __init__(self, parms, name=None):
        self._parms = parms
        self._name = name

    def name(self):
        return self._name

    def __len__(self):
        return len(self._parms)

    def __iter__(self):
        return iter(self._parms)

    def parmTemplate(self):
        return self._parms[0].parmTemplate()

    def isAtDefault(self):
        return all(p.isAtDefault() for p in self._parms)

    def set(self, values):
        for parm, value in zip(self._parms, values, strict=True):
            parm.set(value)


class _VopNode:
    """A MaterialX multiply: bare names plus typed sets, currentSignatureName()."""

    def __init__(self, signature="color3"):
        self._signature = signature
        typed = {TAG: "in2"}
        typed1 = {TAG: "in1"}
        self._parms = {
            "signature": _Parm("signature", signature),
            "in1": _Parm("in1", 1.0),
            "in2": _Parm("in2", 1.0),
            "in1_color3r": _Parm("in1_color3r", 1.0, typed1),
            "in1_color3g": _Parm("in1_color3g", 1.0, typed1),
            "in1_color3b": _Parm("in1_color3b", 1.0, typed1),
            # Another signature whose name begins with this one's.
            "in1_color3FAr": _Parm("in1_color3FAr", 1.0, typed1),
            "in1_color3FAg": _Parm("in1_color3FAg", 1.0, typed1),
            "in1_color3FAb": _Parm("in1_color3FAb", 1.0, typed1),
            "in2_color3r": _Parm("in2_color3r", 0.2, typed),
            "in2_color3g": _Parm("in2_color3g", 0.4, typed),
            "in2_color3b": _Parm("in2_color3b", 0.6, typed),
            "in2_vector3x": _Parm("in2_vector3x", 0.0, typed),
            "in2_vector3y": _Parm("in2_vector3y", 0.0, typed),
            "in2_vector3z": _Parm("in2_vector3z", 0.0, typed),
        }
        self._tuples = {
            "in1_color3": _Tuple(
                [self._parms[n] for n in ("in1_color3r", "in1_color3g", "in1_color3b")]
            ),
            "in1_color3FA": _Tuple(
                [self._parms[n] for n in ("in1_color3FAr", "in1_color3FAg", "in1_color3FAb")]
            ),
            "in2_color3": _Tuple(
                [self._parms[n] for n in ("in2_color3r", "in2_color3g", "in2_color3b")]
            ),
            "in2_vector3": _Tuple(
                [self._parms[n] for n in ("in2_vector3x", "in2_vector3y", "in2_vector3z")]
            ),
        }
        for name, parm_tuple in self._tuples.items():
            parm_tuple._name = name
            for parm in parm_tuple:
                parm._tuple = parm_tuple

    def currentSignatureName(self):
        return self._signature

    def parm(self, name):
        return self._parms.get(name)

    def parmTuple(self, name):
        if name in self._tuples:
            return self._tuples[name]
        parm = self._parms.get(name)
        return _Tuple([parm]) if parm is not None else None

    def parms(self):
        return list(self._parms.values())

    def type(self):
        return _Type("mtlxmultiply")

    def path(self):
        return "/mat/mul"


class _SopNode:
    """No signature API at all: nothing must change."""

    def __init__(self):
        self._parms = {"tx": _Parm("tx", 1.0), "ty": _Parm("ty", 2.0)}

    def parm(self, name):
        return self._parms.get(name)

    def parmTuple(self, name):
        parm = self._parms.get(name)
        return _Tuple([parm]) if parm is not None else None

    def parms(self):
        return list(self._parms.values())

    def type(self):
        return _Type("xform")


@pytest.fixture(autouse=True)
def plain_values(monkeypatch):
    """The serialiser asks isinstance() against hou.Vector2 etc.; hou is a mock."""
    monkeypatch.setattr(parms, "_serialize_value", lambda value: value)


@pytest.fixture
def vop(monkeypatch):
    node = _VopNode()
    monkeypatch.setattr(parms.hou, "node", lambda path: node, raising=False)
    return node


@pytest.fixture
def sop(monkeypatch):
    node = _SopNode()
    monkeypatch.setattr(parms.hou, "node", lambda path: node, raising=False)
    return node


class TestGetParameter:
    def test_base_name_answers_with_the_live_tuple(self, vop):
        result = parms._get_parameter("/mat/mul", "in2")
        assert result["value"] == [0.2, 0.4, 0.6]
        assert result["parm_name"] == "in2_color3"
        assert result["requested_name"] == "in2"
        assert result["components"] == ["in2_color3r", "in2_color3g", "in2_color3b"]
        assert result["signature"] == "color3"
        assert "color3" in result["signature_substitution"]["short"]

    def test_a_components_expression_is_named(self, vop):
        vop.parm("in2_color3g").expression = lambda: "$F"
        result = parms._get_parameter("/mat/mul", "in2")
        assert result["expressions"] == {"in2_color3g": "$F"}

    def test_component_asked_for_directly_is_untouched(self, vop):
        result = parms._get_parameter("/mat/mul", "in2_color3r")
        assert result["value"] == 0.2
        assert "signature_substitution" not in result

    def test_default_signature_keeps_the_bare_name(self, vop):
        vop._signature = "default"
        result = parms._get_parameter("/mat/mul", "in2")
        assert result["value"] == 1.0
        assert "signature_substitution" not in result

    def test_a_node_without_signatures_is_untouched(self, sop):
        result = parms._get_parameter("/obj/geo/xform", "tx")
        assert result["value"] == 1.0
        assert "signature" not in result


class TestResolveAndSet:
    def test_resolve_parm_names_the_components_when_the_live_parm_is_a_tuple(self, vop):
        with pytest.raises(ValueError) as excinfo:
            parms._resolve_parm("/mat/mul", "in2")
        text = str(excinfo.value)
        assert "in2_color3" in text and "in2_color3r" in text and "color3" in text

    def test_list_value_lands_on_the_typed_tuple(self, vop):
        result = parms._set_parameter("/mat/mul", "in2", [0.9, 0.8, 0.7])
        assert result["parm_name"] == "in2_color3"
        assert result["requested_name"] == "in2"
        assert [p.eval() for p in vop.parmTuple("in2_color3")] == [0.9, 0.8, 0.7]
        assert vop.parm("in2").eval() == 1.0  # the phantom stays untouched

    def test_scalar_on_a_tuple_signature_is_refused(self, vop):
        with pytest.raises(ValueError, match="in2_color3"):
            parms._set_parameter("/mat/mul", "in2", 5.0)


class TestGetParameters:
    def test_only_the_live_signature_is_listed(self, vop):
        result = parms._get_parameters("/mat/mul", patterns=["in2"])
        assert sorted(result["parameters"]) == ["in2_color3b", "in2_color3g", "in2_color3r"]
        assert result["signature"] == "color3"
        assert result["skipped_other_signatures"] > 0
        assert result["truncated"] is False

    def test_all_signatures_restores_the_sweep(self, vop):
        result = parms._get_parameters("/mat/mul", patterns=["in2"], all_signatures=True)
        assert "in2" in result["parameters"] and "in2_vector3x" in result["parameters"]

    def test_bare_names_without_a_typed_sibling_stay(self, vop):
        result = parms._get_parameters("/mat/mul")
        assert "signature" in result["parameters"]
        assert "in1" not in result["parameters"]  # has an in1_color3 sibling

    def test_default_signature_lists_bare_names(self, vop):
        vop._signature = "default"
        result = parms._get_parameters("/mat/mul", patterns=["in2"])
        assert sorted(result["parameters"]) == ["in2"]

    def test_a_node_without_signatures_reports_everything(self, sop):
        result = parms._get_parameters("/obj/geo/xform")
        assert sorted(result["parameters"]) == ["tx", "ty"]
        assert "signature" not in result


def test_a_signature_whose_name_begins_the_same_is_not_live(vop):
    result = parms._get_parameters("/mat/mul", patterns=["in1"])
    assert sorted(result["parameters"]) == ["in1_color3b", "in1_color3g", "in1_color3r"]
