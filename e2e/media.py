"""Deterministic media fixtures for browser-level watch-player tests."""

from __future__ import annotations

import subprocess
from pathlib import Path

TITLE = "ASS Test (2026)"
DUPLICATE_TITLE = "ASS Test (2026) [imdbid-tt0000001]"
SEASON = "1"
ASS_EPISODE = 1
VTT_EPISODE = 2
MERGED_EPISODE = 3

ASS_TEXT = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 640
PlayResY: 360
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Liberation Sans,44,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.50,0:00:02.50,Default,,0,0,0,,{\pos(320,300)}JASSUB default
Dialogue: 0,0:00:02.50,0:00:04.50,Default,,0,0,0,,{\pos(320,300)\c&H00FFFF&}JASSUB inline
Dialogue: 0,0:00:04.50,0:00:06.50,Default,,0,0,0,,{\pos(320,300)}JASSUB third
Dialogue: 0,0:00:06.50,0:00:08.50,Default,,0,0,0,,{\pos(320,300)}JASSUB fourth
"""

SRT_TEXT = """1
00:00:00,500 --> 00:00:02,500
Native caption one

2
00:00:02,500 --> 00:00:04,500
Native caption two

3
00:00:04,500 --> 00:00:06,500
Native caption three

4
00:00:06,500 --> 00:00:08,500
Native caption four
"""


def _run(ffmpeg: str, args: list[str]) -> None:
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "ffmpeg fixture generation failed:\n"
            + (result.stderr or result.stdout or "no output")
        )


def _make_episode(
    ffmpeg: str,
    source: Path,
    output: Path,
    subtitle_codec: str,
    language: str,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    _run(
        ffmpeg,
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x101010:s=640x360:r=24:d=8.5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=8.5",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map",
            "2:s:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-profile:v",
            "baseline",
            "-level",
            "3.0",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "48",
            "-sc_threshold",
            "0",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-ac",
            "2",
            "-c:s",
            subtitle_codec,
            "-metadata:s:s:0",
            f"language={language}",
            "-shortest",
            str(output),
        ],
    )


def build_library(root: Path, ffmpeg: str) -> None:
    title = root / TITLE
    season = title / f"Season {SEASON}"
    ass_source = root / ".fixture.ass"
    srt_source = root / ".fixture.srt"
    ass_source.write_text(ASS_TEXT, encoding="utf-8")
    srt_source.write_text(SRT_TEXT, encoding="utf-8")
    try:
        _make_episode(
            ffmpeg,
            ass_source,
            season / f"ASS Test S{int(SEASON):02d}E{ASS_EPISODE:03d}.mkv",
            "ass",
            "eng",
        )
        _make_episode(
            ffmpeg,
            srt_source,
            season / f"ASS Test S{int(SEASON):02d}E{VTT_EPISODE:03d}.mkv",
            "srt",
            "eng",
        )
        duplicate = root / DUPLICATE_TITLE / f"Season {SEASON}"
        duplicate.mkdir(parents=True, exist_ok=True)
        (
            duplicate / f"ASS Test S{int(SEASON):02d}E{MERGED_EPISODE:03d}.mkv"
        ).write_bytes(
            (season / f"ASS Test S{int(SEASON):02d}E{ASS_EPISODE:03d}.mkv").read_bytes()
        )
    finally:
        ass_source.unlink(missing_ok=True)
        srt_source.unlink(missing_ok=True)
