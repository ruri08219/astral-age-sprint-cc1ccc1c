#!/usr/bin/env python3
"""Build the Astral Age Sprint video and its keyframes sheet.

Variant A "Nebula Dawn": a 49-second vertical pilot (1080x1920) for an
80s New Age space magic fantasy series, built from the eight stills in
assets/still-0..7.webp, which this script does NOT regenerate. Each still
becomes one 7-second shot with a Ken Burns move, joined by 1-second
crossfades (8 x 7 s - 7 x 1 s = 49 s). The soundtrack is an original
synth pad: sine stacks over the Am - F - C - G progression plus a slow
shimmer, generated with aevalsrc - no samples, no borrowed music.

Outputs, at the repository root:
  video.mp4    - H.264 video + AAC audio, 1080x1920, 49 s, under 100 MiB
  keyframes.jpg - the judge's sheet, made with the brief's exact
                 ffmpeg/ffprobe/awk commands: 8 stills at even spacing,
                 4x2 tile, 1004x886, under 1 MiB

All intermediates live in a temporary directory; no still-*.png files
are left in the repository.

Requires ffmpeg/ffprobe/awk on PATH. Usage: python3 build_video.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

WIDTH = 1080
HEIGHT = 1920
FPS = 30
SHOT_SECONDS = 7.0
XFADE_SECONDS = 1.0
NUM_SHOTS = 8
TOTAL_SECONDS = NUM_SHOTS * SHOT_SECONDS - (NUM_SHOTS - 1) * XFADE_SECONDS
CHORD_SECONDS = TOTAL_SECONDS / 4.0

# Ken Burns cycle, one move per shot, repeating every four shots.
MOVES = ["zoom-in", "zoom-out-pan", "pan-right", "pan-left"]

# Am - F - C - G, one chord per quarter of the video. Each chord is a
# stack of sine partials: root, third, fifth, octave.
CHORDS = [
    [110.00, 130.81, 164.81, 220.00],  # Am
    [87.31, 110.00, 130.81, 174.61],   # F
    [130.81, 164.81, 196.00, 261.63],  # C
    [98.00, 123.47, 146.83, 196.00],   # G
]

MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_SHEET_BYTES = 1_048_576


def run(argv, **kwargs):
    print("+ " + " ".join(argv))
    subprocess.run(argv, check=True, **kwargs)


def ken_burns(move, frames):
    """Return the zoompan filter for one shot's Ken Burns move.

    The still is first scaled to 2x the output size so the zoom always
    samples real pixels. ``on`` counts output frames, 0 .. frames-1.
    """
    last = frames - 1
    if move == "zoom-in":
        zoom = "1+0.18*on/%d" % last
        x = "(iw-iw/zoom)/2"
        y = "(ih-ih/zoom)/2"
    elif move == "zoom-out-pan":
        zoom = "1.18-0.18*on/%d" % last
        x = "(iw-iw/zoom)*on/%d" % last
        y = "(ih-ih/zoom)/2"
    elif move == "pan-right":
        zoom = "1.18"
        x = "(iw-iw/zoom)*on/%d" % last
        y = "(ih-ih/zoom)/2"
    elif move == "pan-left":
        zoom = "1.18"
        x = "(iw-iw/zoom)*(1-on/%d)" % last
        y = "(ih-ih/zoom)/2"
    else:
        raise ValueError("unknown move: %r" % move)
    return (
        "scale=%d:%d,"
        "zoompan=z='%s':x='%s':y='%s':d=%d:s=%dx%d:fps=%d"
        % (WIDTH * 2, HEIGHT * 2, zoom, x, y, frames, WIDTH, HEIGHT, FPS)
    )


def render_shot(still, move, out_path):
    """Render one still into a 7-second segment with its Ken Burns move."""
    frames = int(SHOT_SECONDS * FPS)
    run([
        "ffmpeg", "-v", "error", "-y",
        "-i", still,
        "-vf", ken_burns(move, frames),
        "-frames:v", str(frames),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "18",
        out_path,
    ])


def render_pad(out_path):
    """Render the original synth pad: Am-F-C-G sine stacks + shimmer."""
    def channel(detune):
        parts = []
        for index, freqs in enumerate(CHORDS):
            start = index * CHORD_SECONDS
            end = (index + 1) * CHORD_SECONDS
            gate = "between(t,%.3f,%.3f)" % (start, end)
            stack = "+".join(
                "0.20*sin(2*PI*%.2f*t)" % (freq * detune)
                for freq in freqs
            )
            parts.append("%s*(%s)" % (gate, stack))
        shimmer = (
            "0.05*sin(2*PI*880*t)*(0.5+0.5*sin(2*PI*0.5*t))"
            "+0.03*sin(2*PI*1320*t)"
        )
        envelope = "min(t/2,1)*min((%.3f-t)/3,1)" % TOTAL_SECONDS
        return "%s*(%s+%s)" % (envelope, "+".join(parts), shimmer)

    exprs = channel(1.0) + "|" + channel(1.002)
    run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i",
        "aevalsrc='%s':s=44100:d=%.3f" % (exprs, TOTAL_SECONDS),
        "-ac", "2",
        out_path,
    ])


def crossfade_and_mux(segments, pad_wav, out_path):
    """Join the shots with 1 s crossfades and mux the pad as AAC audio."""
    argv = ["ffmpeg", "-v", "error", "-y"]
    for segment in segments:
        argv += ["-i", segment]
    argv += ["-i", pad_wav]

    graph = []
    label = "0:v"
    offset = 0.0
    for index in range(1, NUM_SHOTS):
        offset = index * (SHOT_SECONDS - XFADE_SECONDS)
        nxt = "x%d" % index if index < NUM_SHOTS - 1 else "vout"
        graph.append(
            "[%s][%d:v]xfade=transition=fade:duration=%.1f:offset=%.1f[%s]"
            % (label, index, XFADE_SECONDS, offset, nxt)
        )
        label = nxt
    argv += [
        "-filter_complex", ";".join(graph),
        "-map", "[vout]", "-map", "%d:a" % NUM_SHOTS,
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-t", "%.3f" % TOTAL_SECONDS,
        out_path,
    ]
    run(argv)


def make_sheet(video_path, workdir):
    """Make keyframes.jpg with the brief's exact ffmpeg/ffprobe/awk
    commands, run inside the temp dir so the still-*.png intermediates
    never touch the repository. Returns the sheet's path in workdir."""
    script = (
        'D=$(ffprobe -v error -show_entries format=duration '
        '-of csv=p=0 "%s")\n'
        'for i in 0 1 2 3 4 5 6 7; do\n'
        '  T=$(awk -v i=$i -v d="$D" '
        '\'BEGIN { printf "%%.3f", (i + 0.5) * d / 8 }\')\n'
        '  ffmpeg -v error -y -ss "$T" -i "%s" -frames:v 1 \\\n'
        '    -vf "scale=248:441:force_original_aspect_ratio=decrease,'
        'pad=248:441:(ow-iw)/2:(oh-ih)/2:black" still-$i.png\n'
        'done\n'
        'ffmpeg -v error -y -i still-%%d.png '
        '-vf "tile=4x2:padding=4:color=black" -frames:v 1 -q:v 3 '
        'keyframes.jpg\n'
    ) % (video_path, video_path)
    print("+ <brief sheet commands>")
    subprocess.run(["bash", "-c", script], check=True, cwd=workdir)
    sheet = os.path.join(workdir, "keyframes.jpg")
    if os.path.getsize(sheet) > MAX_SHEET_BYTES:
        # The brief's own fallback: rebuild the tile at lower quality.
        run([
            "ffmpeg", "-v", "error", "-y", "-i", "still-%d.png",
            "-vf", "tile=4x2:padding=4:color=black",
            "-frames:v", "1", "-q:v", "8", sheet,
        ], cwd=workdir)
    return sheet


def probe(path):
    """Return (duration, width, height, video codec, audio codec)."""
    out = subprocess.run([
        "ffprobe", "-v", "error",
        "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height",
        "-of", "json", path,
    ], check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    return (
        float(info["format"]["duration"]),
        int(video["width"]), int(video["height"]),
        video["codec_name"], audio["codec_name"],
    )


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    assets = os.path.join(here, "assets")
    video_path = os.path.join(here, "video.mp4")
    sheet_path = os.path.join(here, "keyframes.jpg")

    stills = [os.path.join(assets, "still-%d.webp" % i)
              for i in range(NUM_SHOTS)]
    for still in stills:
        if not os.path.isfile(still):
            print("error: missing still %s" % still, file=sys.stderr)
            raise SystemExit(1)

    with tempfile.TemporaryDirectory(prefix="astral-age-") as workdir:
        segments = []
        for index, still in enumerate(stills):
            segment = os.path.join(workdir, "seg-%d.mp4" % index)
            render_shot(still, MOVES[index % len(MOVES)], segment)
            segments.append(segment)

        pad_wav = os.path.join(workdir, "pad.wav")
        render_pad(pad_wav)

        crossfade_and_mux(segments, pad_wav, video_path)

        # The sheet is built in the temp dir and moved (not renamed:
        # the temp dir may sit on another filesystem) to the repo root.
        sheet = make_sheet(video_path, workdir)
        shutil.move(sheet, sheet_path)

    duration, width, height, vcodec, acodec = probe(video_path)
    video_bytes = os.path.getsize(video_path)
    sheet_bytes = os.path.getsize(sheet_path)
    print("video.mp4: %.3f s, %dx%d, %s+%s, %d bytes"
          % (duration, width, height, vcodec, acodec, video_bytes))
    print("keyframes.jpg: %d bytes" % sheet_bytes)
    if video_bytes > MAX_VIDEO_BYTES:
        print("error: video.mp4 is over 100 MiB", file=sys.stderr)
        raise SystemExit(1)
    if sheet_bytes > MAX_SHEET_BYTES:
        print("error: keyframes.jpg is over 1 MiB", file=sys.stderr)
        raise SystemExit(1)
    print(video_path)
    print(sheet_path)


if __name__ == "__main__":
    main()
