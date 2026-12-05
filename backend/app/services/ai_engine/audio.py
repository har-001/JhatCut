"""Audio extraction and acoustic energy analysis using FFmpeg and NumPy."""

from pathlib import Path
import shutil
import subprocess
from typing import List, Tuple
import wave

import numpy as np


def extract_mono_wav(source_video: Path, dest_wav: Path, timeout: int = 120) -> bool:
    """Extract 16kHz mono PCM WAV from video; returns False if no audio or extraction fails."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg binary missing")
    dest_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source_video),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(dest_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    return proc.returncode == 0 and dest_wav.is_file() and dest_wav.stat().st_size > 44


def compute_rms_timeline(wav_path: Path, window_ms: int = 500) -> List[Tuple[int, int, float]]:
    """Compute normalized RMS energy (0.0 - 1.0) across fixed time windows."""
    if not wav_path.is_file():
        return []
    with wave.open(str(wav_path), "rb") as wf:
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if not raw or sample_rate <= 0:
        return []

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    step = max(1, int(sample_rate * (window_ms / 1000.0)))
    windows: List[Tuple[int, int, float]] = []

    raw_rms: List[Tuple[int, int, float]] = []
    max_rms = 1e-6
    for idx in range(0, len(samples), step):
        chunk = samples[idx : idx + step]
        if len(chunk) == 0:
            continue
        rms = float(np.sqrt(np.mean(chunk * chunk)))
        start_ms = int((idx / sample_rate) * 1000)
        end_ms = int(((idx + len(chunk)) / sample_rate) * 1000)
        raw_rms.append((start_ms, end_ms, rms))
        if rms > max_rms:
            max_rms = rms

    for start_ms, end_ms, rms in raw_rms:
        windows.append((start_ms, end_ms, round(min(1.0, rms / max_rms), 4)))
    return windows
