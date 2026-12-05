"""Highlight candidate discovery and metadata ranking grounded in real timestamps."""

from dataclasses import dataclass
import json
import re
from typing import Dict, List, Optional, Tuple

from app.core.config import get_settings
from app.services.ai_engine.scene_detector import DetectedScene
from app.services.ai_engine.transcriber import TranscribedSegment


HOOK_KEYWORDS = {
    "why",
    "how",
    "secret",
    "mistake",
    "never",
    "always",
    "truth",
    "step",
    "framework",
    "kaise",
    "kyu",
    "kyun",
    "sabse",
    "galti",
    "important",
    "trick",
    "build",
    "learn",
    "stop",
}


@dataclass
class CandidateProposal:
    start_ms: int
    end_ms: int
    title: str
    hook_text: str
    transcript_excerpt: str
    language: str
    topic_tags: List[str]
    reason: str
    estimated_score: float
    score_explanation: str
    source_scene_ids: List[str]
    warnings: List[str]


def _extract_tags(text: str) -> List[str]:
    words = re.findall(r"[A-Za-z]{4,}", text.lower())
    stop = {"that", "this", "with", "from", "your", "have", "they", "will", "what", "about", "there", "acoustic", "speech", "segment", "edit", "caption"}
    freq: Dict[str, int] = {}
    for w in words:
        if w not in stop:
            freq[w] = freq.get(w, 0) + 1
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ranked[:4]] or ["short-clip"]


def _score_window(
    text: str,
    dur_ms: int,
    target_ms: int,
    rms_values: List[float],
    scene_count: int,
) -> Tuple[float, str]:
    tokens = set(re.findall(r"[A-Za-z]+", text.lower()))
    hook_hits = len(tokens & HOOK_KEYWORDS)
    has_question = "?" in text
    avg_rms = (sum(rms_values) / len(rms_values)) if rms_values else 0.4

    dur_ratio = min(1.0, dur_ms / max(1, target_ms)) if dur_ms <= target_ms else max(0.4, target_ms / max(1, dur_ms))
    score = 48.0
    score += min(18.0, hook_hits * 6.0)
    score += 8.0 if has_question else 0.0
    score += round(avg_rms * 14.0, 1)
    score += min(8.0, scene_count * 2.5)
    score += round(dur_ratio * 8.0, 1)
    score = round(min(96.0, max(25.0, score)), 1)

    parts = [
        f"Duration fit ({round(dur_ms / 1000, 1)}s vs target {round(target_ms / 1000, 1)}s)",
        f"acoustic energy avg={round(avg_rms, 2)}",
        f"{scene_count} scene beat(s)",
    ]
    if hook_hits:
        parts.append(f"{hook_hits} hook term(s)")
    if has_question:
        parts.append("question opener/payoff")
    explanation = "Heuristic estimate (not a virality guarantee): " + ", ".join(parts) + "."
    return score, explanation


def _try_llm_refinement(
    candidates: List[CandidateProposal],
    full_transcript: str,
    tone: str,
    topic_focus: Optional[str],
) -> List[CandidateProposal]:
    settings = get_settings()
    if not settings.GEMINI_API_KEY or settings.ENVIRONMENT == "test" or not candidates:
        return candidates
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        payload = [
            {
                "index": i,
                "start_ms": c.start_ms,
                "end_ms": c.end_ms,
                "excerpt": c.transcript_excerpt[:600],
            }
            for i, c in enumerate(candidates)
        ]
        prompt = (
            f"Given these candidate short-video windows (tone={tone}, topic={topic_focus or 'general'}), "
            "improve only title, hook_text, topic_tags, and reason without changing timestamps or inventing facts. "
            f"Transcript summary: {full_transcript[:2000]}\n"
            f"Windows: {json.dumps(payload)}\n"
            "Return strict JSON list of {index: int, title: str, hook_text: str, topic_tags: list[str], reason: str}."
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        updates = json.loads(resp.text)
        by_idx = {int(u["index"]): u for u in updates if isinstance(u, dict) and "index" in u}
        for i, c in enumerate(candidates):
            if i in by_idx:
                u = by_idx[i]
                if u.get("title"):
                    c.title = str(u["title"])[:180]
                if u.get("hook_text"):
                    c.hook_text = str(u["hook_text"])[:240]
                if u.get("reason"):
                    c.reason = str(u["reason"])[:600]
                if isinstance(u.get("topic_tags"), list) and u["topic_tags"]:
                    c.topic_tags = [str(t)[:32] for t in u["topic_tags"][:5]]
    except Exception:
        pass
    return candidates


def generate_highlight_candidates(
    *,
    duration_ms: int,
    segments: List[TranscribedSegment],
    scenes: List[Tuple[str, DetectedScene]],
    rms_timeline: List[Tuple[int, int, float]],
    language: str,
    target_duration_sec: int = 30,
    max_clips: int = 4,
    topic_focus: Optional[str] = None,
    tone: str = "informative",
) -> List[CandidateProposal]:
    """Build non-overlapping highlight candidate windows strictly bounded to source duration."""
    total_ms = max(1000, duration_ms)
    target_ms = max(5000, min(total_ms, target_duration_sec * 1000))
    min_clip_ms = min(total_ms, max(3000, int(target_ms * 0.4)))

    windows: List[Tuple[int, int, str, List[str]]] = []

    if segments:
        # Group contiguous transcript segments cleanly around target_ms without breaking mid-segment
        idx = 0
        while idx < len(segments) and len(windows) < max_clips * 2:
            win_start = segments[idx].start_ms
            win_end = segments[idx].end_ms
            texts = [segments[idx].text]
            j = idx + 1
            while j < len(segments):
                next_end = segments[j].end_ms
                if next_end - win_start <= target_ms or (win_end - win_start) < min_clip_ms:
                    win_end = next_end
                    texts.append(segments[j].text)
                    j += 1
                    if win_end - win_start >= target_ms:
                        break
                else:
                    break
            win_start = max(0, min(win_start, total_ms - 1000))
            win_end = min(total_ms, max(win_start + 1000, win_end))
            windows.append((win_start, win_end, " ".join(texts).strip(), []))
            idx = max(idx + 1, j)
    else:
        # Scene-based or uniform segmentation for visual/silent videos
        for scene_id, sc in scenes:
            s_ms = max(0, sc.start_ms)
            e_ms = min(total_ms, max(s_ms + 1000, min(sc.end_ms, s_ms + target_ms)))
            windows.append((s_ms, e_ms, "", [scene_id]))

        if len(windows) == 1 and total_ms > target_ms * 1.4:
            windows = []
            step = target_ms
            for start_ms in range(0, total_ms, step):
                end_ms = min(total_ms, start_ms + step)
                if end_ms - start_ms >= 2000 or not windows:
                    windows.append((start_ms, end_ms, "", []))

    proposals: List[CandidateProposal] = []
    for idx, (s_ms, e_ms, excerpt, explicit_scene_ids) in enumerate(windows[: max_clips * 2]):
        overlapping_scenes = [
            (sid, sc)
            for sid, sc in scenes
            if not (sc.end_ms <= s_ms or sc.start_ms >= e_ms)
        ]
        scene_ids = explicit_scene_ids or [sid for sid, _ in overlapping_scenes]
        rms_vals = [r[2] for r in rms_timeline if not (r[1] <= s_ms or r[0] >= e_ms)]

        score, score_exp = _score_window(
            excerpt,
            e_ms - s_ms,
            target_ms,
            rms_vals,
            len(scene_ids),
        )
        if topic_focus and topic_focus.lower() in excerpt.lower():
            score = min(98.0, round(score + 6.0, 1))

        first_clause = (excerpt.split(".")[0] if excerpt else "").strip()
        if first_clause and not first_clause.startswith("[Acoustic speech segment"):
            title = first_clause[:72] + ("..." if len(first_clause) > 72 else "")
            hook = first_clause[:120]
        else:
            title = f"Highlight Clip {idx + 1} ({round(s_ms / 1000, 1)}s – {round(e_ms / 1000, 1)}s)"
            hook = f"Visual & audio peak from {round(s_ms / 1000, 1)}s"

        warnings: List[str] = []
        if not excerpt:
            warnings.append("No speech transcript in window; visual-only highlight.")
        elif "[Acoustic speech segment" in excerpt:
            warnings.append("Generated from acoustic speech-activity intervals; refine caption copy.")
        if (e_ms - s_ms) < 5000:
            warnings.append("Short clip duration (< 5s).")

        proposals.append(
            CandidateProposal(
                start_ms=s_ms,
                end_ms=e_ms,
                title=title,
                hook_text=hook,
                transcript_excerpt=excerpt or "Visual highlight window (no spoken transcript).",
                language=language,
                topic_tags=_extract_tags(excerpt or (topic_focus or "")),
                reason=(
                    f"Aligned to {len(scene_ids) or 1} scene segment(s) with clean boundary at "
                    f"{round(s_ms / 1000, 1)}s–{round(e_ms / 1000, 1)}s ({tone} focus)."
                ),
                estimated_score=score,
                score_explanation=score_exp,
                source_scene_ids=scene_ids,
                warnings=warnings,
            )
        )

    proposals.sort(key=lambda c: -c.estimated_score)
    top = proposals[:max_clips]
    top.sort(key=lambda c: c.start_ms)
    return _try_llm_refinement(
        top,
        " ".join(s.text for s in segments),
        tone=tone,
        topic_focus=topic_focus,
    )


def generate_social_metadata(title: str, transcript_excerpt: str, platform: str) -> Dict[str, object]:
    """Generate clean platform-specific title, caption, and hashtags without inventing claims."""
    tags = _extract_tags(f"{title} {transcript_excerpt}")
    clean_tags = [re.sub(r"[^a-z0-9]", "", t.lower()) for t in tags if len(t) >= 3][:5]
    base_tags = {
        "youtube": ["shorts", "video"],
        "instagram": ["reels", "creator"],
        "tiktok": ["fyp", "shortform"],
        "linkedin": ["insights", "video"],
        "facebook": ["reels", "highlights"],
        "x": ["video"],
    }.get(platform, ["shorts"])
    hashtags = list(dict.fromkeys([f"#{t}" for t in clean_tags + base_tags]))[:6]
    snippet = transcript_excerpt.strip()
    if snippet.startswith("[Acoustic speech segment"):
        snippet = title
    caption = f"{title}\n\n{snippet[:180]}".strip()
    return {
        "title": title[:100],
        "caption": caption,
        "hashtags": hashtags,
    }
