"""ffmpeg helpers."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

POSTPROCESS_FILTER = (
    "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,"
    "loudnorm=I=-16:TP=-1.5"
)


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found. Install it (brew install ffmpeg / apt install ffmpeg).")


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def to_reference_wav(src: Path, dst: Path) -> None:
    """Convert any audio file to mono 48 kHz WAV."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg("-i", str(src), "-ac", "1", "-ar", "48000", str(dst))


def to_mono_wav(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg("-i", str(src), "-ac", "1", str(dst))


def postprocess(src: Path, dst: Path) -> None:
    """Trim leading silence and normalise loudness to -16 LUFS (no hard limiting)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg("-i", str(src), "-af", POSTPROCESS_FILTER, "-ar", "48000", str(dst))


def read_mono(src: Path, rate: int):
    """Decode any audio file to a mono float32 numpy array at `rate` Hz."""
    import numpy as np

    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(rate),
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def write_wav(dst: Path, samples, rate: int) -> None:
    import soundfile as sf

    dst.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dst), samples, rate)
