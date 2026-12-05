"""Natural-language video editing engine translating user commands into structured EDL mutations."""

from copy import deepcopy
from dataclasses import dataclass
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import get_settings


@dataclass
class NLEditOutcome:
    applied: bool
    summary: str
    operations: List[str]
    updated_edl: Dict[str, Any]
    message: str


def _parse_seconds_value(text: str, default: float = 1.0) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:s|sec|secs|second|seconds)\b", text, re.IGNORECASE)
    if m:
        return float(m.group(1))
    m2 = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(m2.group(1)) if m2 else default


def _try_llm_edl_patch(
    command: str,
    edl: Dict[str, Any],
    max_duration_ms: int,
) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    if not settings.GEMINI_API_KEY or settings.ENVIRONMENT == "test":
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        prompt = (
            "You are a structured video EDL patch generator. Translate the user command into a JSON patch. "
            f"Clip max source duration is {max_duration_ms} ms. Current EDL summary: "
            f"start_ms={edl['start_ms']}, end_ms={edl['end_ms']}, aspect_ratio={edl['aspect_ratio']}, "
            f"caption_style={json.dumps(edl['caption_style_json'])}, audio={json.dumps(edl['audio_config_json'])}.\n"
            f"User command: {command}\n"
            "Return strict JSON with optional keys: start_ms (int), end_ms (int), aspect_ratio ('9:16'|'1:1'|'16:9'|'4:5'), "
            "title (str), crop_center_x (float 0.1..0.9), caption_enabled (bool), caption_position ('top'|'middle'|'bottom'), "
            "caption_font_size (int 24..76), caption_primary_color (hex), caption_uppercase (bool), "
            "watermark_text (str|null), volume (float 0.0..2.0), summary (str). "
            "Return {\"unsupported\": true, \"reason\": \"...\"} if the command cannot be executed."
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        data = json.loads(resp.text)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def apply_nl_command_to_edl(
    command: str,
    current_edl: Dict[str, Any],
    max_duration_ms: int,
) -> NLEditOutcome:
    """Parse and apply natural-language editing instructions deterministically to a clip EDL."""
    cmd = command.strip()
    low = cmd.lower()
    edl = deepcopy(current_edl)
    ops: List[str] = []

    if not cmd:
        return NLEditOutcome(
            applied=False,
            summary="No instruction provided",
            operations=[],
            updated_edl=current_edl,
            message="Enter an editing instruction such as 'change aspect ratio to 9:16' or 'trim start by 2 seconds'.",
        )

    # 1. Aspect ratio conversion
    if any(k in low for k in ("9:16", "vertical", "shorts", "reels", "tiktok")):
        edl["aspect_ratio"] = "9:16"
        ops.append("Set aspect_ratio=9:16")
    elif any(k in low for k in ("1:1", "square")):
        edl["aspect_ratio"] = "1:1"
        ops.append("Set aspect_ratio=1:1")
    elif any(k in low for k in ("16:9", "landscape", "widescreen", "youtube horizontal")):
        edl["aspect_ratio"] = "16:9"
        ops.append("Set aspect_ratio=16:9")
    elif "4:5" in low:
        edl["aspect_ratio"] = "4:5"
        ops.append("Set aspect_ratio=4:5")

    # 2. Trim start / end / explicit bounds
    explicit_range = re.search(
        r"from\s+(\d+(?:\.\d+)?)\s*s?\s*(?:to|-)\s*(\d+(?:\.\d+)?)\s*s?",
        low,
    )
    if explicit_range:
        s_ms = int(float(explicit_range.group(1)) * 1000)
        e_ms = int(float(explicit_range.group(2)) * 1000)
        s_ms = max(0, min(s_ms, max_duration_ms - 1000))
        e_ms = max(s_ms + 1000, min(e_ms, max_duration_ms))
        edl["start_ms"] = s_ms
        edl["end_ms"] = e_ms
        ops.append(f"Set clip range {s_ms}ms..{e_ms}ms")
    else:
        if any(p in low for p in ("trim start", "cut start", "skip first", "remove first", "start later", "shuru")):
            delta_ms = int(_parse_seconds_value(low, 1.0) * 1000)
            new_start = min(edl["end_ms"] - 1000, edl["start_ms"] + delta_ms)
            if new_start > edl["start_ms"]:
                shift = new_start - edl["start_ms"]
                edl["start_ms"] = new_start
                # Shift relative captions backward inside new trimmed window
                shifted_caps = []
                for c in edl.get("captions_json", []):
                    ns = max(0, int(c["start_ms"]) - shift)
                    ne = min(edl["end_ms"] - new_start, int(c["end_ms"]) - shift)
                    if ne > ns:
                        shifted_caps.append({**c, "start_ms": ns, "end_ms": ne})
                edl["captions_json"] = shifted_caps
                ops.append(f"Trimmed start +{delta_ms}ms")

        if any(p in low for p in ("trim end", "cut end", "cut last", "remove last", "shorter", "end earlier")):
            delta_ms = int(_parse_seconds_value(low, 1.0) * 1000)
            new_end = max(edl["start_ms"] + 1000, edl["end_ms"] - delta_ms)
            if new_end < edl["end_ms"]:
                edl["end_ms"] = new_end
                clip_dur = new_end - edl["start_ms"]
                edl["captions_json"] = [
                    {**c, "end_ms": min(clip_dur, int(c["end_ms"]))}
                    for c in edl.get("captions_json", [])
                    if int(c["start_ms"]) < clip_dur
                ]
                ops.append(f"Trimmed end -{delta_ms}ms")

    # 3. Framing / crop focus
    crop = dict(edl.get("crop_config") or {"mode": "manual", "center_x": 0.5, "center_y": 0.45})
    if any(p in low for p in ("shift left", "crop left", "focus left", "pan left")):
        crop["mode"] = "manual"
        crop["center_x"] = round(max(0.15, float(crop.get("center_x", 0.5)) - 0.15), 2)
        edl["crop_config"] = crop
        ops.append(f"Panned crop left (center_x={crop['center_x']})")
    elif any(p in low for p in ("shift right", "crop right", "focus right", "pan right")):
        crop["mode"] = "manual"
        crop["center_x"] = round(min(0.85, float(crop.get("center_x", 0.5)) + 0.15), 2)
        edl["crop_config"] = crop
        ops.append(f"Panned crop right (center_x={crop['center_x']})")
    elif any(p in low for p in ("center crop", "focus center", "center frame", "reset crop")):
        crop["center_x"] = 0.5
        crop["center_y"] = 0.45
        edl["crop_config"] = crop
        ops.append("Centered frame crop (0.5, 0.45)")

    # 4. Captions & typography
    style = dict(edl.get("caption_style_json") or {})
    if any(p in low for p in ("hide caption", "remove caption", "disable caption", "no subtitle", "turn off caption")):
        style["enabled"] = False
        ops.append("Disabled captions")
    elif any(p in low for p in ("show caption", "enable caption", "turn on caption", "add subtitle")):
        style["enabled"] = True
        ops.append("Enabled captions")

    if "caption" in low or "subtitle" in low or "text" in low:
        if "top" in low:
            style["position"] = "top"
            ops.append("Moved captions to top")
        elif "middle" in low or "center" in low:
            style["position"] = "middle"
            ops.append("Moved captions to middle")
        elif "bottom" in low:
            style["position"] = "bottom"
            ops.append("Moved captions to bottom")

        if any(w in low for w in ("bigger", "larger", "increase font", "bold", "bada")):
            style["font_size"] = min(74, int(style.get("font_size", 46)) + 8)
            ops.append(f"Increased caption font size to {style['font_size']}")
        elif any(w in low for w in ("smaller", "decrease font", "chota")):
            style["font_size"] = max(24, int(style.get("font_size", 46)) - 8)
            ops.append(f"Decreased caption font size to {style['font_size']}")

        if "uppercase" in low or "all caps" in low:
            style["uppercase"] = True
            ops.append("Set captions to UPPERCASE")
        elif "lowercase" in low or "normal case" in low:
            style["uppercase"] = False
            ops.append("Disabled uppercase captions")

        for color_name, hex_val in (
            ("yellow", "#FACC15"),
            ("cyan", "#38BDF8"),
            ("blue", "#38BDF8"),
            ("white", "#FFFFFF"),
            ("indigo", "#818CF8"),
            ("green", "#34D399"),
        ):
            if color_name in low:
                style["primary_color"] = hex_val
                ops.append(f"Set caption color to {color_name} ({hex_val})")
                break
    edl["caption_style_json"] = style

    # 5. Watermark / Title overlays
    overlays = list(edl.get("overlays_json") or [])
    wm_match = re.search(r"(?:add|set)\s+watermark\s+(?:to\s+)?[\"']?([^\"']+)[\"']?", cmd, re.IGNORECASE)
    if wm_match:
        wm_text = wm_match.group(1).strip()[:80]
        overlays = [o for o in overlays if o.get("type") != "watermark"]
        overlays.append({"type": "watermark", "text": wm_text, "position": "top_right", "opacity": 0.85})
        edl["overlays_json"] = overlays
        ops.append(f"Set watermark overlay '{wm_text}'")
    elif "remove watermark" in low:
        edl["overlays_json"] = [o for o in overlays if o.get("type") != "watermark"]
        ops.append("Removed watermark overlay")

    # 6. Audio adjustments
    audio = dict(edl.get("audio_config_json") or {"volume": 1.0, "normalize": True})
    if "mute" in low:
        audio["volume"] = 0.0
        ops.append("Muted clip audio")
    elif any(p in low for p in ("boost audio", "louder", "increase volume")):
        audio["volume"] = round(min(2.0, float(audio.get("volume", 1.0)) + 0.35), 2)
        ops.append(f"Boosted volume to {audio['volume']}x")
    elif any(p in low for p in ("lower volume", "quieter", "decrease volume")):
        audio["volume"] = round(max(0.2, float(audio.get("volume", 1.0)) - 0.3), 2)
        ops.append(f"Lowered volume to {audio['volume']}x")
    edl["audio_config_json"] = audio

    # 7. Rename clip
    ren_match = re.search(r"(?:rename|set title(?:\s+to)?)\s+[\"']?([^\"']+)[\"']?", cmd, re.IGNORECASE)
    if ren_match:
        edl["title"] = ren_match.group(1).strip()[:180]
        ops.append(f"Renamed clip to '{edl['title']}'")

    # Optional Gemini fallback if deterministic parser matched zero rules
    if not ops:
        patch = _try_llm_edl_patch(cmd, edl, max_duration_ms)
        if patch and not patch.get("unsupported"):
            if patch.get("aspect_ratio") in ("9:16", "1:1", "16:9", "4:5"):
                edl["aspect_ratio"] = patch["aspect_ratio"]
                ops.append(f"Set aspect_ratio={patch['aspect_ratio']}")
            if isinstance(patch.get("start_ms"), int) and isinstance(patch.get("end_ms"), int):
                s_ms = max(0, min(patch["start_ms"], max_duration_ms - 1000))
                e_ms = max(s_ms + 1000, min(patch["end_ms"], max_duration_ms))
                edl["start_ms"] = s_ms
                edl["end_ms"] = e_ms
                ops.append(f"Trimmed range {s_ms}ms..{e_ms}ms")
            if isinstance(patch.get("caption_enabled"), bool):
                edl["caption_style_json"]["enabled"] = patch["caption_enabled"]
                ops.append(f"Set captions enabled={patch['caption_enabled']}")
            if patch.get("caption_position") in ("top", "middle", "bottom"):
                edl["caption_style_json"]["position"] = patch["caption_position"]
                ops.append(f"Set caption position={patch['caption_position']}")
            if isinstance(patch.get("volume"), (int, float)):
                edl["audio_config_json"]["volume"] = max(0.0, min(2.0, float(patch["volume"])))
                ops.append(f"Set volume={edl['audio_config_json']['volume']}")

    if not ops:
        return NLEditOutcome(
            applied=False,
            summary="Command not recognized as a supported EDL edit",
            operations=[],
            updated_edl=current_edl,
            message=(
                "Unsupported instruction. Try concrete operations such as: "
                "'change aspect ratio to 9:16', 'trim start by 2 seconds', 'move captions to top', "
                "'set caption color to yellow', 'shift left', 'add watermark @Studio', or 'mute audio'."
            ),
        )

    summary = "; ".join(ops)
    return NLEditOutcome(
        applied=True,
        summary=summary,
        operations=ops,
        updated_edl=edl,
        message=f"Applied to timeline: {summary}",
    )
