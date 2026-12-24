"""PNG and TIFF viewport captures with the viewport's background in them.

A Scene Viewer flipbook writes a PNG or TIFF with the background as alpha 0
(82% of the pixels of one box on 22.0.508), so what a reader sees behind the
geometry is its own page, white or black, not the viewport. The colours under
a partial alpha are lost as well: a grid line darker than the background is
stored as white, clipped, so no background laid behind the file gives the
viewport back. An EXR of the same frame holds the drawn colours whole, with
the alpha beside them; here the frame is taken as EXR and written without it.
"""

from __future__ import annotations

# Built-in
import contextlib
import os
import shutil
import tempfile
from collections.abc import Iterator

# Third-party
import hou

# JPEG and BMP have no alpha and come out with the background; an EXR keeps
# its alpha for whoever composites it.
_ALPHA_FORMATS = {".png", ".tif", ".tiff"}


def _write_opaque(source: str, target: str) -> None:
    """Write the EXR frame *source* as *target*: 8-bit sRGB, without alpha."""
    # numpy and not hou.saveImageDataToFile: 0.3 s against 1.05 s for a
    # 1920x1080 frame, and closer to Houdini's own JPEG (0.3 levels against 1.4).
    import numpy

    try:
        from PySide6 import QtGui
    except ImportError:
        from PySide2 import QtGui
    width, height = hou.imageResolution(source)
    data = hou.loadImageDataFromFile(source, hou.imageDepth.Float32)
    # Houdini hands over the bottom row first.
    linear = numpy.frombuffer(data, numpy.float32).reshape(height, width, 4)[::-1, :, :3]
    linear = numpy.clip(numpy.nan_to_num(linear), 0.0, 1.0)
    encoded = numpy.where(
        linear <= 0.0031308, 12.92 * linear, 1.055 * numpy.power(linear, 1 / 2.4) - 0.055
    )
    pixels = numpy.full((height, width, 4), 255, numpy.uint8)
    pixels[..., :3] = numpy.rint(encoded * 255)
    raw = pixels.tobytes()  # QImage does not copy it: keep it until saved.
    image = QtGui.QImage(raw, width, height, width * 4, QtGui.QImage.Format.Format_RGBX8888)
    # RGB32: Qt writes a PNG or TIFF of it with no alpha channel.
    if not image.convertToFormat(QtGui.QImage.Format.Format_RGB32).save(target):
        raise RuntimeError(f"Could not write {target}")


@contextlib.contextmanager
def opaque_capture(output_path: str) -> Iterator[str]:
    """Yield the path to flipbook to; on leaving, *output_path* is that frame, opaque.

    The path is *output_path* itself for a format that needs no rewriting.
    """
    if os.path.splitext(output_path)[1].lower() not in _ALPHA_FORMATS:
        yield output_path
        return
    folder = tempfile.mkdtemp(prefix="fxhoudinimcp_flipbook_")
    frame = os.path.join(folder, "frame.exr")
    try:
        yield frame
        if os.path.isfile(frame):
            _write_opaque(frame, output_path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
