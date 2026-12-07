#!/usr/bin/env python3
"""Astral Age Sprint — entry point.

Takes the approved keyframes sheet (keyframes.jpg, produced by
build_video.py from the eight stills) and places it in the output
directory as entry.png, after checking it against the competition
gate: a JPEG or PNG of at most 1024x1024 pixels and at most
1,048,576 bytes. The placed file is read back and compared
byte-for-byte with the source before its path is printed.

Standard library only. No network, no image libraries.
"""

import os
import shutil
import struct
import sys

MAX_BYTES = 1_048_576
MAX_SIDE = 1024
SOURCE_NAME = "keyframes.jpg"
TARGET_NAME = "entry.png"


def fail(message):
    print("error: " + message, file=sys.stderr)
    raise SystemExit(1)


def read_dimensions(blob):
    """Return (width, height) for a JPEG or PNG blob, else None."""
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", blob[16:24])
        return width, height
    if blob[:2] != b"\xff\xd8":
        return None
    pos = 2
    while pos + 4 <= len(blob):
        if blob[pos] != 0xFF:
            return None
        marker = blob[pos + 1]
        if marker in (0xC0, 0xC1, 0xC2):  # start-of-frame: has size
            height, width = struct.unpack(">HH", blob[pos + 5:pos + 9])
            return width, height
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            pos += 2  # standalone marker, no length field
            continue
        if marker == 0xDA:  # start of scan: image data follows
            return None
        seg_len = struct.unpack(">H", blob[pos + 2:pos + 4])[0]
        pos += 2 + seg_len
    return None


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, SOURCE_NAME)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"

    if not os.path.isfile(source):
        fail("missing source sheet: " + source
             + " — run build_video.py first to regenerate keyframes.jpg")
    size = os.path.getsize(source)
    if size == 0:
        fail("sheet is empty (0 bytes): " + source
             + " — delete it and run build_video.py to regenerate it")
    if size > MAX_BYTES:
        fail("sheet is %d bytes, over the %d byte limit" % (size, MAX_BYTES))

    with open(source, "rb") as handle:
        blob = handle.read()
    if len(blob) != size:
        fail("short read: got %d of %d bytes from %s"
             % (len(blob), size, source))
    dims = read_dimensions(blob)
    if dims is None:
        fail("sheet is neither a readable JPEG nor a PNG")
    width, height = dims
    if width <= 0 or height <= 0:
        fail("sheet header reports invalid dimensions %dx%d"
             % (width, height))
    if width > MAX_SIDE or height > MAX_SIDE:
        fail("sheet is %dx%d, over the %dx%d limit"
             % (width, height, MAX_SIDE, MAX_SIDE))

    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, TARGET_NAME)
    shutil.copyfile(source, target)

    with open(target, "rb") as handle:
        placed = handle.read()
    if placed != blob:
        fail("read-back mismatch: placed entry differs from the sheet")
    print(target)


if __name__ == "__main__":
    main()
