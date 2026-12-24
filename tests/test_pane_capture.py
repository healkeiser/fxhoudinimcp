"""A pane capture is the pane: not black, not stray memory, not another window.

Houdini 22.0.508 draws its main window through native OpenGL child windows, so
QWidget.grab() on it answers black with success: true. The pixels are read from
the X server instead, and what is no picture of the pane is an error.
"""

from __future__ import annotations

# Built-in
import os
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.modules.setdefault("hou", MagicMock())
sys.modules.setdefault("hdefereval", MagicMock())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "houdini", "scripts", "python"))

# Internal
import fxhoudinimcp_server.handlers.viewport_handlers as viewport  # noqa: E402


class _Image:
    def __init__(self, flat=False):
        self.flat = flat
        self.saved_to = None

    def width(self):
        return 20

    def height(self):
        return 20

    def pixel(self, x, y):
        return 0 if self.flat else x

    def save(self, path):
        self.saved_to = path
        return True


@pytest.fixture
def pane(monkeypatch):
    """A pane in front, in Houdini's main window; both grabs are recorded."""
    screen, window, tab = MagicMock(), MagicMock(), MagicMock()
    screen.grabWindow.return_value = _Image()
    window.grab.return_value = _Image()
    window.isMinimized.return_value = False
    # Houdini 21+ has no qtParentWidget.
    del tab.qtParentWidget
    tab.name.return_value = "panetab3"
    tab.isCurrentTab.return_value = True
    tab.qtParentWindow.return_value = window
    tab.pane.return_value.floatingPanel.return_value = None
    monkeypatch.setattr(viewport.hou.qt, "mainWindow", lambda: window)

    app = SimpleNamespace(screens=lambda: [screen], primaryScreen=lambda: screen)
    pyside = ModuleType("PySide6")
    pyside.QtCore = SimpleNamespace(QRect=lambda corner, size: "the pane's rectangle")
    pyside.QtGui = SimpleNamespace(QGuiApplication=app)
    monkeypatch.setitem(sys.modules, "PySide6", pyside)
    monkeypatch.setattr(viewport.sys, "platform", "linux")
    monkeypatch.setattr(viewport, "gl_widgets", lambda window: [object()])
    return SimpleNamespace(tab=tab, window=window, screen=screen)


def test_a_window_qt_draws_is_grabbed_from_qt(pane, monkeypatch, tmp_path):
    monkeypatch.setattr(viewport, "gl_widgets", lambda window: [])
    viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))
    pane.window.grab.assert_called_once_with("the pane's rectangle")


def test_a_gl_drawn_window_is_read_from_the_x_server(pane, monkeypatch, tmp_path):
    image = _Image()
    read = MagicMock(return_value=image)
    monkeypatch.setattr(viewport, "grab_gl_window", read)
    viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))
    read.assert_called_once_with(pane.window, "the pane's rectangle")
    assert image.saved_to == str(tmp_path / "p.png")
    pane.window.grab.assert_not_called()
    pane.screen.grabWindow.assert_not_called()


def test_a_refusal_is_not_replaced_by_a_picture_of_the_screen(pane, monkeypatch, tmp_path):
    read = MagicMock(side_effect=RuntimeError("the X server refused the window's image"))
    monkeypatch.setattr(viewport, "grab_gl_window", read)
    with pytest.raises(RuntimeError, match="panetab3.*refused"):
        viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))
    pane.screen.grabWindow.assert_not_called()


def test_without_a_compositor_the_screen_is_grabbed(pane, monkeypatch, tmp_path):
    monkeypatch.setattr(viewport, "grab_gl_window", lambda window, local: None)
    viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))
    pane.screen.grabWindow.assert_called_once()
    pane.window.grab.assert_not_called()


def test_one_flat_colour_is_an_error(pane, monkeypatch, tmp_path):
    image = _Image(flat=True)
    monkeypatch.setattr(viewport, "grab_gl_window", lambda window, local: image)
    with pytest.raises(RuntimeError, match="one flat colour"):
        viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))
    assert image.saved_to is None


def test_a_tab_behind_another_is_an_error(pane, tmp_path):
    pane.tab.isCurrentTab.return_value = False
    with pytest.raises(RuntimeError, match="behind another tab"):
        viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))


def test_a_minimised_window_is_an_error(pane, tmp_path):
    pane.window.isMinimized.return_value = True
    with pytest.raises(RuntimeError, match="minimised"):
        viewport._capture_pane_tab_qt(pane.tab, str(tmp_path / "p.png"))
