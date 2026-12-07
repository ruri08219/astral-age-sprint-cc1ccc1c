#!/usr/bin/env python3
"""Astral Age Sprint entry runner.

Copies the keyframes sheet (keyframes.jpg, built by build_video.py) into
the make.fun output directory as entry.png, after running the gate checks
the brief requires: the sheet must exist, be non-empty, fit under 1 MiB,
be a readable JPEG or PNG, and measure at most 1024x1024 px. The copy is
verified by reading it back and comparing it byte-for-byte with the sheet.

Stdlib only. Usage: python3 main.py
"""

import os
import struct
import sys

MAX_BYTES = 1_048_576
MAX_DIMENSION = 1024
SHEET_NAME = "keyframes.jpg"
OUTPUT_NAME = "entry.png"


def fail(message):
    print("error: " + message, file=sys.stderr)
    raise SystemExit(1)


def check_magic(data):
    """Reject files whose first bytes match neither JPEG nor PNG.

    Runs before dimension sniffing so a corrupt or wrong-format sheet
    fails with a clear message instead of the generic sniffing error.
    """
    if data[:2] == b"\xff\xd8":
        return
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return
    fail(SHEET_NAME + " is not a JPEG or PNG file (bad magic bytes) "
         "- run build_video.py to regenerate it")


def sniff_dimensions(data):
    """Return (width, height) for a JPEG or PNG byte string, else None.

    PNG: 8-byte signature, then the IHDR chunk carries width and height
    at offset 16. JPEG: scan segment markers for a Start Of Frame header
    (SOF0/SOF1/SOF2), which carries height then width.
    """
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return width, height
    if data[:2] == b"\xff\xd8":
        pos = 2
        while pos + 9 < len(data):
            if data[pos] != 0xFF:
                break
            marker = data[pos + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                return width, height
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                pos += 2
                continue
            length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
            pos += 2 + length
    return None


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    sheet = os.path.join(here, SHEET_NAME)

    if not os.path.isfile(sheet):
        fail(SHEET_NAME + " is missing - run build_video.py to regenerate it")

    size = os.path.getsize(sheet)
    if size == 0:
        fail(SHEET_NAME + " is empty (0 bytes) - run build_video.py "
             "to regenerate it")
    if size > MAX_BYTES:
        fail("%s is %d bytes, over the %d-byte gate limit"
             % (SHEET_NAME, size, MAX_BYTES))

    with open(sheet, "rb") as handle:
        data = handle.read()
    if len(data) != size:
        fail("short read on %s: read %d of %d bytes"
             % (SHEET_NAME, len(data), size))

    check_magic(data)
    dims = sniff_dimensions(data)
    if dims is None:
        fail(SHEET_NAME + " is neither a readable JPEG nor a PNG")
    width, height = dims
    if width == 0 or height == 0:
        fail("%s has a zero dimension (%dx%d)"
             % (SHEET_NAME, width, height))
    if width > MAX_DIMENSION or height > MAX_DIMENSION:
        fail("%s is %dx%d, over the %dx%d gate limit"
             % (SHEET_NAME, width, height, MAX_DIMENSION, MAX_DIMENSION))

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, OUTPUT_NAME)
    with open(out_path, "wb") as handle:
        handle.write(data)

    with open(out_path, "rb") as handle:
        copied = handle.read()
    if copied != data:
        fail("read-back check failed: %s differs from %s"
             % (out_path, SHEET_NAME))

    print(out_path)


if __name__ == "__main__":
    main()
