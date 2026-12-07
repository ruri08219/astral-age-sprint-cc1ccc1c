#!/usr/bin/env python3
"""Astral Age Sprint: One Minute of Star Magic — make.fun entry.

Copies keyframes.jpg (the sheet of 8 stills taken from video.mp4 with the
brief's exact ffmpeg/ffprobe/awk commands) to /output/entry.png and prints
that path.

The gate takes /output/entry.png as a JPEG (or a PNG) of at most 1024 by
1024 pixels and 1,048,576 bytes (1 MiB), so the sheet is validated (exists,
under the byte cap, and starts with a JPEG or PNG magic) before anything is
written, and read back after writing to prove the file holds exactly the
sheet. Only the standard library is used.
"""
import os
import shutil
import sys

MAX_BYTES = 1_048_576
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def fail(message):
    sys.exit("entry.png gate: " + message)


def validate_sheet(path):
    if not os.path.isfile(path):
        fail("keyframes.jpg missing next to main.py")
    size = os.path.getsize(path)
    if size == 0:
        fail("keyframes.jpg is empty")
    if size > MAX_BYTES:
        fail("keyframes.jpg is %d bytes, over the 1 MiB gate" % size)
    with open(path, "rb") as f:
        head = f.read(8)
    if not (head.startswith(JPEG_MAGIC) or head.startswith(PNG_MAGIC)):
        fail("keyframes.jpg is neither JPEG nor PNG")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    sheet = os.path.join(here, "keyframes.jpg")
    validate_sheet(sheet)

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "entry.png")
    tmp = out + ".tmp"
    shutil.copyfile(sheet, tmp)
    os.chmod(tmp, 0o644)
    os.replace(tmp, out)

    with open(sheet, "rb") as f:
        want = f.read()
    with open(out, "rb") as f:
        got = f.read()
    if got != want:
        fail("read-back mismatch: entry.png does not hold keyframes.jpg")
    print(out)


if __name__ == "__main__":
    main()
