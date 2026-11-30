"""Turn downloaded subtitles into a soft ASS track with a raised baseline.

Players honour the ASS style, so a bottom margin a little above the very edge
keeps the text clear of the player controls and the lower border of the picture
while the track stays a normal soft subtitle the viewer can switch off in VLC.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

# Share of the script height kept clear below the subtitle (about 9%), a touch
# above VLC's default so lines do not sit on the very bottom edge.
BOTTOM_MARGIN_FRACTION = 0.09
_DEFAULT_PLAY_RES_Y = 288  # libass assumes 384x288 when PlayRes is absent
_BOTTOM_ALIGNMENTS = {"1", "2", "3"}


def _decode(data):
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _play_res_y(text):
    match = re.search(r"(?im)^\s*PlayResY\s*:\s*(\d+)", text)
    return int(match.group(1)) if match else _DEFAULT_PLAY_RES_Y


def raise_subtitle_baseline(text, fraction=BOTTOM_MARGIN_FRACTION):
    """Lift bottom-anchored ASS styles so the text sits above the lower edge.

    Only styles that are already bottom-aligned are touched, so top-positioned
    signs and titles keep their place.
    """
    margin = max(0, round(_play_res_y(text) * fraction))

    def repl(match):
        fields = match.group("style").split(",")
        if len(fields) < 22 or fields[18].strip() not in _BOTTOM_ALIGNMENTS:
            return match.group(0)
        fields[21] = str(margin)
        return f"{match.group('prefix')}{','.join(fields)}"

    return re.sub(r"(?im)^(?P<prefix>\s*Style:\s*)(?P<style>.+)$", repl, text)


def _convert_to_ass_text(data, workdir, stem):
    from ...autodeps import DependencyManager

    raw = workdir / f".{stem}.subsrc"
    converted = workdir / f".{stem}.sub.ass"
    raw.write_bytes(data)
    try:
        binary = DependencyManager().fetch_binary("ffmpeg", prompt_user=False)
        subprocess.run(
            [str(binary), "-y", "-loglevel", "error", "-i", str(raw), str(converted)],
            check=True,
            capture_output=True,
        )
        return converted.read_text(encoding="utf-8", errors="replace")
    finally:
        raw.unlink(missing_ok=True)
        converted.unlink(missing_ok=True)


def prepare_soft_subtitle(data, workdir, stem):
    """Write ``data`` as an ASS file with a raised baseline and return its path."""
    workdir = Path(workdir)
    text = _decode(data)
    if "[Script Info]" not in text:
        text = _convert_to_ass_text(data, workdir, stem)
    path = workdir / f".{stem}.sub.ass"
    path.write_text(raise_subtitle_baseline(text), encoding="utf-8")
    return path
