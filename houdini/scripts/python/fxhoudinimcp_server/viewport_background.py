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
import array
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
    """Write the EXR frame *source* as *target*, 8 bits a channel, without alpha."""
    try:
        from PySide6 import QtGui
    except ImportError:
        from PySide2 import QtGui
    width, height = hou.imageResolution(source)
    pixels = array.array("f")
    pixels.frombytes(hou.loadImageDataFromFile(source, hou.imageDepth.Float32))
    pixels[3::4] = array.array("f", [1.0]) * (width * height)
    # Houdini reads the bottom row first and writes the top row first.
    row = width * 4
    flipped = array.array("f")
    for start in range((height - 1) * row, -1, -row):
        flipped.extend(pixels[start : start + row])
    whole = source + ".png"
    # Encodes the linear colours for display, as the flipbook does for a JPEG.
    hou.saveImageDataToFile(flipped, width, height, whole)
    image = QtGui.QImage(whole).convertToFormat(QtGui.QImage.Format.Format_RGB32)
    if image.isNull() or not image.save(target):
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
