"""Soft subtitle baseline: ASS styles get a raised bottom margin."""

from pathlib import Path

from aniworld.models.common import subtitles

SAMPLE_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 384
PlayResY: 288

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,16,&Hffffff,&Hffffff,&H0,&H0,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,1
Style: Top,Arial,16,&Hffffff,&Hffffff,&H0,&H0,0,0,0,0,100,100,0,0,1,1,0,8,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,Hello
"""


def _style_margin_v(text, name):
    for line in text.splitlines():
        if line.startswith(f"Style: {name},"):
            return int(line.split(",")[21])
    raise AssertionError(f"style {name!r} missing")


def test_bottom_margin_scales_with_play_res_y():
    text = subtitles.raise_subtitle_baseline(SAMPLE_ASS)
    # 288 * 0.09 rounds to 26
    assert _style_margin_v(text, "Default") == 26


def test_margin_uses_1080_height_when_declared():
    text = subtitles.raise_subtitle_baseline(
        SAMPLE_ASS.replace("PlayResY: 288", "PlayResY: 1080")
    )
    assert _style_margin_v(text, "Default") == 97


def test_top_aligned_styles_are_left_alone():
    text = subtitles.raise_subtitle_baseline(SAMPLE_ASS)
    assert _style_margin_v(text, "Top") == 10


def test_missing_play_res_defaults_to_288():
    text = subtitles.raise_subtitle_baseline(
        SAMPLE_ASS.replace("PlayResY: 288\n", "")
    )
    assert _style_margin_v(text, "Default") == 26


def test_prepare_writes_ass_with_raised_margin(tmp_path):
    path = subtitles.prepare_soft_subtitle(SAMPLE_ASS.encode(), tmp_path, "ep")
    assert path == tmp_path / ".ep.sub.ass"
    assert _style_margin_v(path.read_text(encoding="utf-8"), "Default") == 26


def test_prepare_converts_non_ass_sources(tmp_path, monkeypatch):
    def fake_convert(data, workdir, stem):
        return SAMPLE_ASS

    monkeypatch.setattr(subtitles, "_convert_to_ass_text", fake_convert)
    srt = b"1\n00:00:01,000 --> 00:00:03,000\nHi\n"
    path = subtitles.prepare_soft_subtitle(srt, Path(tmp_path), "ep")
    assert "[Script Info]" in path.read_text(encoding="utf-8")


def test_decode_falls_back_to_cp1252():
    assert subtitles._decode(b"caf\xe9") == "café"
