"""FFprobe media stream validation and FFmpeg thumbnail/proxy generation."""

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, Optional

from app.core.config import get_settings


class MediaValidationError(ValueError):
    """Raised when a file is unreadable, has no video stream, or exceeds duration bounds."""


@dataclass
class ProbeMetadata:
    duration_ms: int
    width: int
    height: int
    fps: float
    video_codec: Optional[str]
    audio_codec: Optional[str]
    has_audio: bool
    rotation: int
    bitrate: int
    raw_json: Dict[str, Any]


def _parse_fps(rate_str: Optional[str]) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 3) if d > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return 0.0


def probe_media_file(file_path: Path) -> ProbeMetadata:
    """Run ffprobe safely with argument arrays and validate container + video stream."""
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe binary is not installed on PATH")
    if not file_path.is_file() or file_path.stat().st_size == 0:
        raise MediaValidationError("Uploaded media file is empty or missing")

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise MediaValidationError("File is not a valid readable video container")

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MediaValidationError("Invalid ffprobe output") from exc

    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not video_stream:
        raise MediaValidationError("No valid video stream detected in file")

    duration_sec = 0.0
    for candidate in (fmt.get("duration"), video_stream.get("duration")):
        if candidate is not None:
            try:
                duration_sec = float(candidate)
                if duration_sec > 0:
                    break
            except (TypeError, ValueError):
                continue

    if duration_sec <= 0.0:
        raise MediaValidationError("Video duration is zero or unreadable")

    settings = get_settings()
    if duration_sec > settings.MAX_DURATION_SECONDS:
        raise MediaValidationError(
            f"Video duration ({int(duration_sec)}s) exceeds limit ({settings.MAX_DURATION_SECONDS}s)"
        )

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    if width <= 0 or height <= 0:
        raise MediaValidationError("Invalid video frame dimensions")

    rotation = 0
    tags = video_stream.get("tags") or {}
    if "rotate" in tags:
        try:
            rotation = int(tags["rotate"])
        except ValueError:
            rotation = 0
    for sd in video_stream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rotation = int(sd["rotation"])
            except (TypeError, ValueError):
                pass

    bitrate = 0
    if fmt.get("bit_rate"):
        try:
            bitrate = int(fmt["bit_rate"])
        except ValueError:
            bitrate = 0

    return ProbeMetadata(
        duration_ms=int(round(duration_sec * 1000)),
        width=width,
        height=height,
        fps=_parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")),
        video_codec=video_stream.get("codec_name"),
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        has_audio=audio_stream is not None,
        rotation=rotation,
        bitrate=bitrate,
        raw_json=data,
    )


def generate_thumbnail(source_path: Path, dest_path: Path, seek_seconds: float = 0.5) -> bool:
    """Extract a JPEG thumbnail frame from the source video."""
    if not shutil.which("ffmpeg"):
        return False
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{max(0.0, seek_seconds):.2f}",
        "-i",
        str(source_path),
        "-frames:v",
        "1",
        "-vf",
        "scale='min(720,iw)':-2",
        "-q:v",
        "3",
        str(dest_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode == 0 and dest_path.is_file() and dest_path.stat().st_size > 0:
        return True
    # Fallback at timestamp 0.0 if seek exceeded short video bounds
    cmd[3] = "0.00"
    proc2 = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    return proc2.returncode == 0 and dest_path.is_file() and dest_path.stat().st_size > 0


def generate_preview_proxy(source_path: Path, dest_path: Path) -> bool:
    """Create a browser-playable faststart H.264 preview proxy when needed."""
    if not shutil.which("ffmpeg"):
        return False
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source_path),
        "-vf",
        "scale='min(1280,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(dest_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    return proc.returncode == 0 and dest_path.is_file() and dest_path.stat().st_size > 0
