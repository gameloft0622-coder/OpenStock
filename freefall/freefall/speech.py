"""Microphone -> utterances -> streaming partial/final transcripts (faster-whisper)."""

from __future__ import annotations

import collections
import logging
import queue
import threading
import time
from typing import Callable

import numpy as np

from .config import SpeechConfig

log = logging.getLogger("freefall")

SAMPLE_RATE = 16000
FRAME_MS = 30
FRAME = SAMPLE_RATE * FRAME_MS // 1000


class EnergyVAD:
    """RMS voice-activity detector. With threshold 0 it calibrates on the first second."""

    def __init__(self, threshold: float = 0.0, calibrate_frames: int = 33):
        self.threshold = threshold
        self._calib: list[float] = [] if threshold <= 0 else None  # type: ignore[assignment]
        self._calib_frames = calibrate_frames

    @property
    def calibrating(self) -> bool:
        return self._calib is not None

    def is_speech(self, frame: np.ndarray) -> bool:
        rms = float(np.sqrt(np.mean(np.square(frame, dtype=np.float64))))
        if self._calib is not None:
            self._calib.append(rms)
            if len(self._calib) >= self._calib_frames:
                noise = float(np.percentile(self._calib, 90))
                self.threshold = max(noise * 3.0, 0.006)
                log.info("[mic] noise floor %.4f -> speech threshold %.4f", noise, self.threshold)
                self._calib = None
            return False
        return rms > self.threshold


class UtteranceSegmenter:
    """Pure state machine: feeds frames, says when to emit partial/final transcripts."""

    def __init__(self, cfg: SpeechConfig, vad: EnergyVAD):
        self.cfg = cfg
        self.vad = vad
        self.pre_roll: collections.deque = collections.deque(maxlen=10)  # 300 ms lead-in
        self.reset()

    def reset(self) -> None:
        self.in_speech = False
        self.frames: list[np.ndarray] = []
        self.speech_ms = 0
        self.silence_ms = 0
        self.since_partial_ms = 0

    def audio(self) -> np.ndarray:
        return np.concatenate(self.frames) if self.frames else np.zeros(0, np.float32)

    def feed(self, frame: np.ndarray) -> str | None:
        """Returns None, "partial" or "final"."""
        speech = self.vad.is_speech(frame)
        if not self.in_speech:
            self.pre_roll.append(frame)
            if speech:
                self.in_speech = True
                self.frames = list(self.pre_roll)
                self.pre_roll.clear()
                self.speech_ms = FRAME_MS
                self.silence_ms = 0
                self.since_partial_ms = 0
            return None
        self.frames.append(frame)
        self.since_partial_ms += FRAME_MS
        if speech:
            self.speech_ms += FRAME_MS
            self.silence_ms = 0
        else:
            self.silence_ms += FRAME_MS
        duration_s = len(self.frames) * FRAME_MS / 1000
        if self.silence_ms >= self.cfg.end_silence_ms or duration_s >= self.cfg.max_utterance_s:
            if self.speech_ms >= 250:
                return "final"  # caller reads audio(), then calls reset()
            self.reset()
            return "discard"
        if self.since_partial_ms >= self.cfg.partial_interval_ms and self.speech_ms >= 300:
            self.since_partial_ms = 0
            return "partial"
        return None


class StreamingTranscriber:
    def __init__(
        self,
        cfg: SpeechConfig,
        on_partial: Callable[[str], None],
        on_final: Callable[[str], None],
    ):
        self.cfg = cfg
        self.on_partial = on_partial
        self.on_final = on_final
        self.muted = False
        self._audio: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stream = None
        self.model = None

    def load(self) -> None:
        from faster_whisper import WhisperModel

        log.info("[mic] loading whisper '%s' (%s)...", self.cfg.whisper_model, self.cfg.device)
        t = time.time()
        self.model = WhisperModel(
            self.cfg.whisper_model, device=self.cfg.device, compute_type=self.cfg.compute_type
        )
        log.info("[mic] whisper ready in %.1fs", time.time() - t)

    def start(self) -> None:
        import sounddevice as sd

        if self.model is None:
            self.load()
        device = self.cfg.input_device
        if isinstance(device, str) and device.isdigit():
            device = int(device)
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=FRAME,
            device=device or None,
            callback=self._callback,
        )
        self._stream.start()
        self._thread = threading.Thread(target=self._loop, name="speech", daemon=True)
        self._thread.start()
        log.info("[mic] listening (stay quiet for a second while it calibrates)")

    def stop(self) -> None:
        self._stop.set()
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()

    def toggle_mute(self) -> None:
        self.muted = not self.muted
        log.info("[mic] %s", "muted" if self.muted else "listening")

    def _callback(self, indata, frames, time_info, status) -> None:
        self._audio.put(indata[:, 0].copy())

    def _transcribe(self, audio: np.ndarray, final: bool) -> str:
        segments, _info = self.model.transcribe(
            audio,
            language=self.cfg.language or None,
            beam_size=self.cfg.final_beam_size if final else 1,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=False,
        )
        parts = []
        for seg in segments:
            # Whisper invents text ("Thank you.") on noise; drop low-confidence non-speech.
            if seg.no_speech_prob > 0.6 and seg.avg_logprob < -0.8:
                continue
            parts.append(seg.text)
        return "".join(parts).strip()

    def _loop(self) -> None:
        seg = UtteranceSegmenter(self.cfg, EnergyVAD(self.cfg.vad_threshold))
        last_partial = ""
        while not self._stop.is_set():
            try:
                frame = self._audio.get(timeout=0.2)
            except queue.Empty:
                continue
            if self.muted:
                seg.reset()
                continue
            event = seg.feed(frame)
            if event is None:
                continue
            try:
                if event == "partial":
                    text = self._transcribe(seg.audio(), final=False)
                    if text and text != last_partial:
                        last_partial = text
                        self.on_partial(text)
                elif event == "final":
                    text = self._transcribe(seg.audio(), final=True)
                    if text:
                        self.on_final(text)
                    seg.reset()
                    last_partial = ""
            except Exception:
                log.exception("[mic] transcription failed")
                seg.reset()
