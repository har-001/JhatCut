"""Isolated FFmpeg clip rendering engine with ASS caption burn-in and post-render validation."""

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.config import get_settings
from app.services.media_probe import ProbeMetadata, generate_thumbnail, probe_media_file


PRESET_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
    "4:5": (1080, 1350),
}

FAST_PRESET_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "9:16": (720, 1280),
    "1:1": (720, 720),
    "16:9": (1280, 720),
    "4:5": (720, 900),
}


@dataclass
class RenderResult:
    output_path: Path
    thumbnail_path: Optional[Path]
    probe: ProbeMetadata
    width: int
    height: int


def _hex_to_ass_color(hex_color: str) -> str:
    """Convert #RRGGBB into ASS &H00BBGGRR format."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return "&H00FFFFFF"
    try:
        r = cleaned[0:2]
        g = cleaned[2:4]
        b = cleaned[4:6]
        return f"&H00{b.upper()}{g.upper()}{r.upper()}"
    except Exception:
        return "&H00FFFFFF"


def _ms_to_ass_time(ms: int) -> str:
    total_cs = max(0, int(round(ms / 10.0)))
    cs = total_cs % 100
    total_s = total_cs // 100
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass_subtitles(
    *,
    captions: List[Dict[str, Any]],
    style: Dict[str, Any],
    width: int,
    height: int,
    clip_duration_ms: int,
    dest_path: Path,
) -> bool:
    """Write a valid UTF-8 ASS subtitle file supporting English, Hindi (Devanagari), and Hinglish."""
    if not style.get("enabled", True) or not captions:
        return False

    font_name = str(style.get("font_family") or "Arial").replace(",", "")
    font_size = max(22, min(80, int(style.get("font_size") or 46)))
    primary_ass = _hex_to_ass_color(str(style.get("primary_color") or "#FFFFFF"))
    outline_ass = _hex_to_ass_color(str(style.get("outline_color") or "#090C15"))
    pos = str(style.get("position") or "bottom")
    uppercase = bool(style.get("uppercase", False))

    if pos == "top":
        alignment = 8
        margin_v = int(height * 0.12)
    elif pos == "middle":
        alignment = 5
        margin_v = 20
    else:
        alignment = 2
        margin_v = int(height * 0.14)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_name},{font_size},{primary_ass},&H000000FF,{outline_ass},&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,3,1,{alignment},60,60,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    lines: List[str] = [header]
    written_events = 0
    for item in captions:
        raw_text = str(item.get("text") or "").strip()
        if not raw_text:
            continue
        if uppercase:
            raw_text = raw_text.upper()
        # Escape ASS braces and preserve clean line breaks
        safe_text = raw_text.replace("{", "(").replace("}", ")").replace("\n", "\\N")
        s_ms = max(0, min(clip_duration_ms - 100, int(item.get("start_ms", 0))))
        e_ms = max(s_ms + 200, min(clip_duration_ms, int(item.get("end_ms", s_ms + 1000))))
        if e_ms <= s_ms:
            continue
        lines.append(f"Dialogue: 0,{_ms_to_ass_time(s_ms)},{_ms_to_ass_time(e_ms)},Default,,0,0,0,,{safe_text}\n")
        written_events += 1

    if written_events == 0:
        return False

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text("".join(lines), encoding="utf-8")
    return True


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape path safely for FFmpeg libass filter argument on Windows and POSIX."""
    posix = path.resolve().as_posix()
    # Escape colon after drive letter (C:/... -> C\:/...) and single quotes
    posix = posix.replace(":", "\\:").replace("'", "\\'")
    return posix


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def render_clip_with_ffmpeg(
    *,
    source_path: Path,
    source_probe: ProbeMetadata,
    output_path: Path,
    thumbnail_path: Path,
    start_ms: int,
    end_ms: int,
    aspect_ratio: str,
    crop_config: Dict[str, Any],
    captions: List[Dict[str, Any]],
    caption_style: Dict[str, Any],
    overlays: List[Dict[str, Any]],
    audio_config: Dict[str, Any],
    preset_name: str = "standard",
    progress_callback: Optional[Callable[[int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> RenderResult:
    """Render edited clip via FFmpeg argument array and validate resulting output streams."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg binary missing")

    settings = get_settings()
    dims_map = FAST_PRESET_DIMENSIONS if preset_name == "fast" else PRESET_DIMENSIONS
    target_w, target_h = dims_map.get(aspect_ratio, dims_map["9:16"])

    clip_dur_ms = max(1000, end_ms - start_ms)
    start_sec = max(0.0, start_ms / 1000.0)
    dur_sec = clip_dur_ms / 1000.0

    # Compute exact aspect-preserving scale-to-cover + subject-centered crop
    center_x = max(0.1, min(0.9, float(crop_config.get("center_x", 0.5))))
    center_y = max(0.1, min(0.9, float(crop_config.get("center_y", 0.45))))

    filters: List[str] = [
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase",
        f"crop={target_w}:{target_h}:max(0\\,min(iw-{target_w}\\,iw*{center_x:.3f}-{target_w}/2)):max(0\\,min(ih-{target_h}\\,ih*{center_y:.3f}-{target_h}/2))",
        "setsar=1",
    ]

    ass_path = output_path.parent / f"{output_path.stem}.ass"
    has_ass = build_ass_subtitles(
        captions=captions,
        style=caption_style,
        width=target_w,
        height=target_h,
        clip_duration_ms=clip_dur_ms,
        dest_path=ass_path,
    )
    if has_ass:
        filters.append(f"ass='{_escape_ffmpeg_filter_path(ass_path)}'")

    # Optional brand watermark overlay via drawtext
    for ov in overlays:
        if ov.get("type") == "watermark" and ov.get("text"):
            wm = _escape_drawtext(str(ov["text"])[:60])
            pos = ov.get("position", "top_right")
            x_expr = "w-tw-40" if "right" in str(pos) else "40"
            y_expr = "44" if "top" in str(pos) else "h-th-44"
            filters.append(
                f"drawtext=text='{wm}':fontcolor=white@0.8:fontsize=28:x={x_expr}:y={y_expr}:box=1:boxcolor=black@0.45:boxborderw=8"
            )

    vf_chain = ",".join(filters)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd: List[str] = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_sec:.3f}",
        "-i",
        str(source_path),
        "-t",
        f"{dur_sec:.3f}",
        "-vf",
        vf_chain,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]

    volume = max(0.0, min(2.0, float(audio_config.get("volume", 1.0))))
    if source_probe.has_audio and volume > 0.0:
        af = f"volume={volume:.2f}"
        cmd.extend(["-af", af, "-c:a", "aac", "-b:a", "128k"])
    else:
        cmd.append("-an")

    cmd.extend(["-loglevel", "warning", "-progress", "pipe:1", "-nostats", str(output_path)])

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stderr_chunks: List[str] = []

    def _drain_stderr() -> None:
        if proc.stderr:
            stderr_chunks.append(proc.stderr.read())

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    last_pct = 0
    try:
        total_us = max(1, clip_dur_ms * 1000)
        if proc.stdout:
            for line in proc.stdout:
                if cancel_check and cancel_check():
                    proc.terminate()
                    raise RuntimeError("Render cancelled by user")
                if line.startswith("out_time_us="):
                    try:
                        us = int(line.split("=", 1)[1].strip())
                        pct = min(94, max(5, int((us / total_us) * 90) + 5))
                        if progress_callback and (pct - last_pct >= 5 or pct >= 94):
                            last_pct = pct
                            progress_callback(pct)
                    except ValueError:
                        pass
        ret = proc.wait(timeout=settings.FFMPEG_TIMEOUT_SECONDS)
        stderr_thread.join(timeout=2)
        stderr_out = "".join(stderr_chunks)
    finally:
        if ass_path.exists():
            ass_path.unlink(missing_ok=True)

    if ret != 0:
        raise RuntimeError(f"FFmpeg render failed (code {ret}): {stderr_out[-350:]}")

    # Post-render validation using ffprobe (truthfulness & integrity gate)
    out_probe = probe_media_file(output_path)
    if out_probe.width != target_w or out_probe.height != target_h:
        raise RuntimeError(
            f"Rendered dimensions {out_probe.width}x{out_probe.height} do not match preset {target_w}x{target_h}"
        )

    thumb_ok = generate_thumbnail(output_path, thumbnail_path, seek_seconds=min(1.0, dur_sec * 0.25))
    return RenderResult(
        output_path=output_path,
        thumbnail_path=thumbnail_path if thumb_ok else None,
        probe=out_probe,
        width=out_probe.width,
        height=out_probe.height,
    )
