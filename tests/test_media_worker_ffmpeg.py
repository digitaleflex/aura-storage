"""#500 - real ffmpeg checks for the poster picker.

Skipped only when ffmpeg is absent, never disabled: the pure selection logic is
already covered in tests/test_media_renditions_500.py, this proves it against a
synthetic source whose first seconds are black.
"""
import shutil
import subprocess

import pytest

from api.media_renditions import choose_poster_time, parse_black_intervals

ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")


@ffmpeg
def test_black_intro_is_never_the_poster(tmp_path):
    source = tmp_path / "black-intro.mp4"
    made = subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=black:s=320x180:d=4:r=10",
        "-f", "lavfi", "-i", "color=red:s=320x180:d=6:r=10",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0",
        "-pix_fmt", "yuv420p", "-c:v", "mpeg4", str(source),
    ], capture_output=True, timeout=60, check=False)
    if made.returncode != 0:
        pytest.skip(f"cannot synthesise source: {made.stderr[-200:]!r}")

    probe = subprocess.run([
        "ffmpeg", "-v", "info", "-i", str(source),
        "-vf", "blackdetect=d=0.1:pix_th=0.10", "-an", "-f", "null", "-",
    ], capture_output=True, timeout=60, check=False)
    black = parse_black_intervals(probe.stderr.decode("utf-8", "replace"))
    assert black and black[0][0] == 0.0 and black[0][1] >= 3.5

    # 10 % of 10 s is 1 s: squarely inside the black intro.
    target = choose_poster_time(10, black)
    assert target >= black[0][1]
