"""Read the pixels of Houdini's own window from the X server.

Houdini 22.0.508 draws its whole main window through native OpenGL child
windows (``RE_OpenGLDrawable``). Qt never sees those pixels: ``QWidget.grab()``
answers black or uninitialised memory, and once the window has been repainted
it can answer with whatever other application lies on top of Houdini, as
``QScreen.grabWindow(winId)`` does.

With a compositing manager running, the X server keeps every window's own
content, covered or not, so ``GetImage`` on the window returns Houdini and
nothing else. xcb rather than Xlib: a refused request comes back as a reply
here, where Xlib's default error handler ends the process.
"""

from __future__ import annotations

# Built-in
import ctypes

_Z_PIXMAP = 2
_ALL_PLANES = 0xFFFFFFFF
_GL_WIDGET = "RE_OpenGLDrawable"


class _Cookie(ctypes.Structure):
    _fields_ = [("sequence", ctypes.c_uint)]


class _Reply(ctypes.Structure):
    """The head shared by the replies read here; ``value`` is an atom, an owner or a visual."""

    _fields_ = [
        ("response_type", ctypes.c_uint8),
        ("depth", ctypes.c_uint8),
        ("sequence", ctypes.c_uint16),
        ("length", ctypes.c_uint32),
        ("value", ctypes.c_uint32),
    ]


def gl_widgets(window) -> list:
    """The visible widgets of *window* that Houdini draws with native OpenGL."""
    try:
        from PySide6 import QtWidgets
    except ImportError:
        from PySide2 import QtWidgets
    return [
        widget
        for widget in window.findChildren(QtWidgets.QWidget, _GL_WIDGET)
        if widget.isVisible()
    ]


def _load_xcb():
    xcb = ctypes.CDLL("libxcb.so.1")
    pointer, reply = ctypes.c_void_p, ctypes.POINTER(_Reply)
    signatures = {
        "xcb_connect": (pointer, [ctypes.c_char_p, pointer]),
        "xcb_connection_has_error": (ctypes.c_int, [pointer]),
        "xcb_disconnect": (None, [pointer]),
        "xcb_intern_atom": (
            _Cookie,
            [pointer, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_char_p],
        ),
        "xcb_intern_atom_reply": (reply, [pointer, _Cookie, pointer]),
        "xcb_get_selection_owner": (_Cookie, [pointer, ctypes.c_uint32]),
        "xcb_get_selection_owner_reply": (reply, [pointer, _Cookie, pointer]),
        "xcb_get_image": (
            _Cookie,
            [pointer, ctypes.c_uint8, ctypes.c_uint32]
            + [ctypes.c_int16] * 2
            + [ctypes.c_uint16] * 2
            + [ctypes.c_uint32],
        ),
        "xcb_get_image_reply": (reply, [pointer, _Cookie, ctypes.POINTER(pointer)]),
        "xcb_get_image_data": (pointer, [reply]),
        "xcb_get_image_data_length": (ctypes.c_int, [reply]),
    }
    for name, (result, arguments) in signatures.items():
        function = getattr(xcb, name)
        function.restype, function.argtypes = result, arguments
    return xcb


def _take(reply) -> int:
    """The value of a small reply, which is then freed; 0 when there is none."""
    if not reply:
        return 0
    value = reply.contents.value
    _free(reply)
    return value


def _free(pointer) -> None:
    free = ctypes.CDLL(None).free
    free.argtypes = [ctypes.c_void_p]
    free(ctypes.cast(pointer, ctypes.c_void_p))


def read_window(window_id: int, x: int, y: int, width: int, height: int):
    """``(bytes, bytes_per_line)`` of a window region, 32-bit BGRX.

    Returns None when no compositing manager runs: the server then holds only
    what is on screen, other applications' windows included.

    Raises:
        RuntimeError: the server refused, as it does for a minimised window.
    """
    xcb = _load_xcb()
    connection = xcb.xcb_connect(None, None)
    try:
        if xcb.xcb_connection_has_error(connection):
            raise RuntimeError("cannot connect to the X server")
        name = b"_NET_WM_CM_S0"
        atom = _take(
            xcb.xcb_intern_atom_reply(
                connection, xcb.xcb_intern_atom(connection, 0, len(name), name), None
            )
        )
        owner = _take(
            xcb.xcb_get_selection_owner_reply(
                connection, xcb.xcb_get_selection_owner(connection, atom), None
            )
        )
        if not owner:
            return None
        error = ctypes.c_void_p()
        reply = xcb.xcb_get_image_reply(
            connection,
            xcb.xcb_get_image(connection, _Z_PIXMAP, window_id, x, y, width, height, _ALL_PLANES),
            ctypes.byref(error),
        )
        if not reply:
            if error:
                _free(error)
            raise RuntimeError("the X server refused the window's image")
        try:
            size = xcb.xcb_get_image_data_length(reply)
            data = ctypes.string_at(xcb.xcb_get_image_data(reply), size)
        finally:
            _free(reply)
        if size < width * height * 4:
            raise RuntimeError(f"unexpected pixel format ({size} bytes for {width}x{height})")
        return data, size // height
    finally:
        xcb.xcb_disconnect(connection)


def grab_gl_window(window, local):
    """The region *local* of a GL-drawn *window* as a QImage, or None without a compositor.

    The GL widgets are repainted first: a view changed earlier in this same
    call is otherwise drawn one tick later, after the capture.
    """
    try:
        from PySide6 import QtGui
    except ImportError:
        from PySide2 import QtGui
    for widget in gl_widgets(window):
        widget.repaint()
    ratio = window.devicePixelRatioF()
    x, y, width, height = (
        round(v * ratio) for v in (local.x(), local.y(), local.width(), local.height())
    )
    pixels = read_window(int(window.winId()), x, y, width, height)
    if pixels is None:
        return None
    data, stride = pixels
    # copy(): QImage does not own the buffer it is given.
    return QtGui.QImage(data, width, height, stride, QtGui.QImage.Format_RGB32).copy()
