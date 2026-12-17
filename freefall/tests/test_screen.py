from freefall.providers.anthropic_provider import _high_res
from freefall.screen import Screenshot, claude_resized_size, scale_to_fit


def shot():
    # model sees 1280x720 of a 2560x1440 monitor placed right of the primary one
    return Screenshot("", 1280, 720, 1920, 0, 2560, 1440)


def test_pixel_mapping_scales_and_offsets():
    assert shot().to_screen(640, 360, "pixel") == (1920 + 1280, 720)


def test_norm1000_mapping():
    assert shot().to_screen(500, 500, "norm1000") == (1920 + 1280, 720)


def test_mapping_clamps_out_of_range():
    sx, sy = shot().to_screen(5000, -10, "pixel")
    assert sx == 1920 + round(1279 * 2) and sy == 0


def test_scale_to_fit():
    assert scale_to_fit(2560, 1440, 1280) == (1280, 720)
    assert scale_to_fit(800, 600, 1280) == (800, 600)


def test_claude_resize_matches_documented_examples():
    assert claude_resized_size(1920, 1080, 1568, 1568) == (1456, 819)
    assert claude_resized_size(1075, 1520, 1568, 1568) == (924, 1307)
    assert claude_resized_size(1920, 1080, 2576, 4784) == (1920, 1080)


def test_high_res_tier_detection():
    assert _high_res("claude-opus-5-5")
    assert _high_res("claude-fable-5-2")
    assert _high_res("claude-opus-4-7")
    assert not _high_res("claude-sonnet-4-6")
    assert not _high_res("claude-sonnet-4-20250514")
