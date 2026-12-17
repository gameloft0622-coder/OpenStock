import numpy as np

from freefall.config import SpeechConfig
from freefall.speech import FRAME, EnergyVAD, UtteranceSegmenter

QUIET = np.zeros(FRAME, np.float32)
LOUD = np.full(FRAME, 0.2, np.float32)


def run(seg, frames):
    return [e for e in (seg.feed(f) for f in frames) if e]


def test_partials_then_final_after_silence():
    seg = UtteranceSegmenter(SpeechConfig(end_silence_ms=300, partial_interval_ms=300), EnergyVAD(0.05))
    events = run(seg, [QUIET] * 5 + [LOUD] * 40 + [QUIET] * 10)
    assert "partial" in events and events[-1] == "final"
    assert len(seg.audio()) >= 40 * FRAME


def test_short_blip_is_discarded():
    seg = UtteranceSegmenter(SpeechConfig(end_silence_ms=300), EnergyVAD(0.05))
    assert run(seg, [LOUD] * 3 + [QUIET] * 12) == ["discard"]


def test_vad_autocalibrates():
    vad = EnergyVAD(0.0, calibrate_frames=5)
    noise = np.full(FRAME, 0.01, np.float32)
    assert not any(vad.is_speech(noise) for _ in range(5))
    assert not vad.calibrating
    assert vad.threshold >= 0.03 - 1e-9
    assert vad.is_speech(LOUD) and not vad.is_speech(noise)
