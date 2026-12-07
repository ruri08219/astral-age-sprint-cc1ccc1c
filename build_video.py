#!/usr/bin/env python3
"""Build the Astral Age Sprint entry video (variant: Nebula Dawn).

Assembles the eight stills in repo/assets/still-0..7.webp into a
49-second vertical video (1080x1920, H.264 + AAC) and the keyframes
sheet the judge reads.

Structure of the 49 seconds: eight 7-second shots joined by 1-second
crossfades (8*7 - 7*1 = 49). Each shot drifts slowly over its still
(Ken Burns): the four motions cycle zoom-in, zoom-out with a pan,
pan-right, pan-left.

The soundtrack is an original synth pad, synthesised from sine waves
with ffmpeg aevalsrc — no samples. Four chords, Am-F-C-G, one per
quarter of the video, each a three-note stack with a slow shimmer
riding above it.

The sheet is made with the brief's exact commands (ffprobe for the
duration, awk for the sample times, ffmpeg to grab eight frames and
tile them 4x2), run in a scratch directory so the still-*.png files
never land in the repository.

Outputs, next to this script: video.mp4, keyframes.jpg.
Requires: ffmpeg, ffprobe, awk.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")

WIDTH, HEIGHT = 1080, 1920
FPS = 30
SHOT_SECONDS = 7.0
FADE_SECONDS = 1.0
SHOT_COUNT = 8
TOTAL_SECONDS = SHOT_COUNT * SHOT_SECONDS - (SHOT_COUNT - 1) * FADE_SECONDS

# Am - F - C - G, one chord per quarter of the video (Hz).
CHORDS = [
    (110.00, 130.81, 164.81),   # A minor: A2 C3 E3
    (87.31, 110.00, 130.81),    # F major:  F2 A2 C3
    (130.81, 164.81, 196.00),   # C major:  C3 E3 G3
    (98.00, 123.47, 146.83),    # G major:  G2 B2 D3
]
CHORD_SECONDS = TOTAL_SECONDS / len(CHORDS)

# The sheet commands, exactly as the brief writes them.
SHEET_SCRIPT = """\
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 video.mp4)
for i in 0 1 2 3 4 5 6 7; do
  T=$(awk -v i=$i -v d="$D" 'BEGIN { printf "%.3f", (i + 0.5) * d / 8 }')
  ffmpeg -v error -y -ss "$T" -i video.mp4 -frames:v 1 \\
    -vf "scale=248:441:force_original_aspect_ratio=decrease,pad=248:441:(ow-iw)/2:(oh-ih)/2:black" still-$i.png
done
ffmpeg -v error -y -i still-%d.png -vf "tile=4x2:padding=4:color=black" -frames:v 1 -q:v 3 keyframes.jpg
"""


def run(argv, **kwargs):
    subprocess.run(argv, check=True, **kwargs)


def motion_for(shot):
    """A zoompan filter for one shot; the four motions cycle."""
    frames = int(SHOT_SECONDS * FPS)
    centre = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    kind = shot % 4
    if kind == 0:  # slow zoom in, centred
        zoom, x, y = "min(1+0.00085*on,1.18)", centre[0], centre[1]
    elif kind == 1:  # slow zoom out while drifting left to right
        zoom = "max(1.18-0.00085*on,1.0)"
        x, y = "(iw-iw/zoom)*on/%d" % (frames - 1), centre[1]
    elif kind == 2:  # pan right at a fixed gentle zoom
        zoom, x, y = "1.15", "(iw-iw/zoom)*on/%d" % (frames - 1), centre[1]
    else:  # pan left at a fixed gentle zoom
        zoom = "1.15"
        x, y = "(iw-iw/zoom)*(1-on/%d)" % (frames - 1), centre[1]
    return (
        "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
        "crop=%d:%d,"
        "zoompan=z='%s':x='%s':y='%s':d=%d:s=%dx%d:fps=%d,"
        "format=yuv420p"
        % (WIDTH * 2, HEIGHT * 2, WIDTH * 2, HEIGHT * 2,
           zoom, x, y, frames, WIDTH, HEIGHT, FPS)
    )


def render_shots(scratch):
    """One 7-second clip per still; returns the clip paths."""
    clips = []
    for i in range(SHOT_COUNT):
        still = os.path.join(ASSETS, "still-%d.webp" % i)
        clip = os.path.join(scratch, "shot-%d.mp4" % i)
        run(["ffmpeg", "-v", "error", "-y",
             "-i", still,
             "-vf", motion_for(i),
             "-frames:v", str(int(SHOT_SECONDS * FPS)),
             "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             clip])
        clips.append(clip)
    return clips


def join_shots(clips, out_path):
    """Crossfade the eight clips: 1-second fades, 49 seconds total."""
    inputs = []
    for clip in clips:
        inputs += ["-i", clip]
    graph = []
    label = "0"
    for step in range(1, SHOT_COUNT):
        offset = step * (SHOT_SECONDS - FADE_SECONDS)
        nxt = "x%d" % step
        graph.append("[%s][%d]xfade=transition=fade:duration=%g:offset=%g[%s]"
                     % (label, step, FADE_SECONDS, offset, nxt))
        label = nxt
    run(["ffmpeg", "-v", "error", "-y"] + inputs +
        ["-filter_complex", ";".join(graph),
         "-map", "[%s]" % label,
         "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-an", out_path])


def chord_tone(freqs):
    """One chord as a sum of three soft sines."""
    parts = ["sin(2*PI*%.2f*t)" % f for f in freqs]
    return "0.10*(%s)" % "+".join(parts)


def pad_expression():
    """Am-F-C-G across the video, with a slow shimmer above."""
    tones = [chord_tone(freqs) for freqs in CHORDS]
    expr = tones[-1]
    for idx in range(len(CHORDS) - 2, -1, -1):
        edge = (idx + 1) * CHORD_SECONDS
        expr = "if(lt(t,%.2f),%s,%s)" % (edge, tones[idx], expr)
    shimmer = "0.03*sin(2*PI*880*t)*(0.5+0.5*sin(2*PI*0.3*t))"
    swell = "(0.85+0.15*sin(2*PI*0.05*t))"
    return "(%s+%s)*%s" % (expr, shimmer, swell)


def render_pad(out_path):
    """Synthesise the 49-second pad to an AAC file."""
    source = "aevalsrc='%s':s=44100:d=%.3f" % (pad_expression(), TOTAL_SECONDS)
    run(["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", source,
         "-af", "afade=t=in:st=0:d=2,afade=t=out:st=%.3f:d=2" % (TOTAL_SECONDS - 2),
         "-c:a", "aac", "-b:a", "128k", out_path])


def make_sheet(video_path, scratch):
    """Run the brief's sheet commands; return the sheet path."""
    os.symlink(video_path, os.path.join(scratch, "video.mp4"))
    run(["bash", "-c", SHEET_SCRIPT], cwd=scratch)
    return os.path.join(scratch, "keyframes.jpg")


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration,size:stream=width,height,codec_name,codec_type",
         "-of", "json", path],
        check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def main():
    video_path = os.path.join(HERE, "video.mp4")
    sheet_path = os.path.join(HERE, "keyframes.jpg")
    with tempfile.TemporaryDirectory(prefix="astral-build-") as scratch:
        clips = render_shots(scratch)
        silent = os.path.join(scratch, "silent.mp4")
        join_shots(clips, silent)
        pad = os.path.join(scratch, "pad.m4a")
        render_pad(pad)
        run(["ffmpeg", "-v", "error", "-y",
             "-i", silent, "-i", pad,
             "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
             "-shortest", video_path])
        sheet = make_sheet(video_path, scratch)
        if os.path.getsize(sheet) > 1_048_576:
            print("sheet over 1 MiB; the gate would refuse it", file=sys.stderr)
            raise SystemExit(1)
        # shutil.move, not os.replace: the scratch dir may live on
        # another filesystem than the repository (e.g. /tmp vs /home).
        shutil.move(sheet, sheet_path)

    info = probe(video_path)
    duration = float(info["format"]["duration"])
    streams = {s.get("codec_type", "?"): s for s in info["streams"]}
    print("video: %s %.3fs %dx%d %s+%s %d bytes"
          % (video_path, duration,
             streams["video"]["width"], streams["video"]["height"],
             streams["video"]["codec_name"], streams["audio"]["codec_name"],
             int(info["format"]["size"])))
    sheet_info = probe(sheet_path)
    stream = sheet_info["streams"][0]
    print("sheet: %s %dx%d %d bytes"
          % (sheet_path, stream["width"], stream["height"],
             int(sheet_info["format"]["size"])))


if __name__ == "__main__":
    main()
