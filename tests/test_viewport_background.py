"""A viewport capture is opaque: the background is the scheme's, not alpha 0.

The flipbook leaves the background of a PNG or TIFF transparent, so it showed
the reader's own page. Qt is mocked here; the pixels were checked on Houdini
22.0.508.
"""

from __future__ import annotations

# Built-in
import array
import os
import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest

sys.modules.setdefault("hou", MagicMock())
sys.modules.setdefault("hdefereval", MagicMock())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "houdini", "scripts", "python"))

# Internal
import fxhoudinimcp_server.handlers.rendering_handlers as rendering  # noqa: E402
import fxhoudinimcp_server.handlers.viewport_handlers as viewport  # noqa: E402
import fxhoudinimcp_server.viewport_background as background  # noqa: E402


@pytest.fixture
def opaque(monkeypatch):
    """Record which frame is written opaque where, and write the target."""
    calls = []

    def write_opaque(source, target):
        calls.append((source, target))
        with open(target, "w") as fh:
            fh.write("opaque")

    monkeypatch.setattr(background, "_write_opaque", write_opaque)
    for module in (rendering, viewport):
        monkeypatch.setattr(module.hou.text, "expandString", lambda s: s)
    return calls


def _viewer():
    """A Scene Viewer whose flipbook writes the file its settings name."""
    viewer = MagicMock()
    viewer.type.return_value = rendering.hou.paneTabType.SceneViewer
    settings = viewer.flipbookSettings.return_value.stash.return_value

    def flipbook(view, given):
        with open(settings.output.call_args.args[0], "w") as fh:
            fh.write("alpha 0")

    viewer.flipbook.side_effect = flipbook
    return viewer


class TestOpaqueCapture:
    @pytest.mark.parametrize("name", ["shot.png", "shot.TIF"])
    def test_the_frame_is_taken_as_exr_and_written_opaque(self, opaque, tmp_path, name):
        target = str(tmp_path / name)
        with background.opaque_capture(target) as written:
            assert written != target and written.endswith(".exr")
            open(written, "w").close()
        assert opaque == [(written, target)]
        assert not os.path.exists(os.path.dirname(written))

    @pytest.mark.parametrize("name", ["shot.exr", "shot.jpg", "shot.bmp"])
    def test_other_formats_keep_the_flipbooks_own_file(self, opaque, tmp_path, name):
        target = str(tmp_path / name)
        with background.opaque_capture(target) as written:
            assert written == target
        assert opaque == []

    def test_a_failed_flipbook_leaves_no_folder_behind(self, opaque, tmp_path):
        with (
            pytest.raises(RuntimeError),
            background.opaque_capture(str(tmp_path / "shot.png")) as written,
        ):
            raise RuntimeError("flipbook failed")
        assert opaque == []
        assert not os.path.exists(os.path.dirname(written))


def test_capture_screenshot(opaque, tmp_path):
    target = str(tmp_path / "shot.png")
    with (
        patch.object(viewport, "_find_scene_viewer", return_value=_viewer()),
        patch.object(viewport, "viewer_context", return_value={}),
    ):
        reply = viewport.capture_screenshot(target)
    assert [call[1] for call in opaque] == [target]
    assert reply["output_path"] == target and reply["file_exists"] is True


def test_render_viewport_and_the_quad_view(opaque, tmp_path):
    viewer = _viewer()
    views = [MagicMock(), MagicMock()]
    for view, name in zip(views, ("top1", "persp1"), strict=True):
        view.name.return_value = name
    viewer.viewports.return_value = views
    with (
        patch.object(rendering, "require_ui"),
        patch.object(rendering, "viewer_context", return_value={}),
        patch.object(rendering.hou.ui, "paneTabs", return_value=[viewer]),
    ):
        one = rendering.render_viewport(str(tmp_path / "one.png"))
        quad = rendering.render_quad_view(str(tmp_path / "quad.png"))
    assert [os.path.basename(call[1]) for call in opaque] == [
        "one.png",
        "quad_top1.png",
        "quad_persp1.png",
    ]
    assert one["file_exists"] is True and quad["success"] is True


def test_the_alpha_goes_and_the_rows_are_turned_over(monkeypatch, tmp_path):
    # Two rows of one pixel; Houdini hands over the bottom one first.
    frame = array.array("f", [0.1, 0.1, 0.1, 0.0, 0.9, 0.9, 0.9, 0.25])
    saved = {}
    monkeypatch.setattr(background.hou, "imageResolution", lambda path: (1, 2))
    monkeypatch.setattr(
        background.hou, "loadImageDataFromFile", lambda path, depth: frame.tobytes()
    )
    monkeypatch.setattr(
        background.hou,
        "saveImageDataToFile",
        lambda data, width, height, path: saved.update(data=list(data), size=(width, height)),
    )
    pyside = ModuleType("PySide6")
    pyside.QtGui = MagicMock()
    image = pyside.QtGui.QImage.return_value.convertToFormat.return_value
    image.isNull.return_value = False
    monkeypatch.setitem(sys.modules, "PySide6", pyside)

    background._write_opaque("frame.exr", str(tmp_path / "shot.png"))

    assert saved["data"] == pytest.approx([0.9, 0.9, 0.9, 1.0, 0.1, 0.1, 0.1, 1.0])
    assert saved["size"] == (1, 2)
    image.save.assert_called_once_with(str(tmp_path / "shot.png"))
