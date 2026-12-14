"""Speech-to-text transcription supporting English, Hindi, and Hinglish with honest fallback."""

from dataclasses import dataclass, field
import json
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.services.ai_engine.audio import compute_rms_timeline


@dataclass
class TranscribedSegment:
    idx: int
    start_ms: int
    end_ms: int
    text: str
    confidence: float
    speaker_label: Optional[str] = None
    words: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class TranscriptionResult:
    provider: str
    model_name: str
    language: str
    detected_language: Optional[str]
    confidence_avg: float
    full_text: str
    segments: List[TranscribedSegment]
    warnings: List[str] = field(default_factory=list)


_whisper_lock = threading.Lock()
_whisper_models: Dict[str, Any] = {}


def _get_whisper_model(model_size: str):
    from faster_whisper import WhisperModel

    with _whisper_lock:
        if model_size not in _whisper_models:
            _whisper_models[model_size] = WhisperModel(
                model_size,
                device="cpu",
                compute_type="int8",
            )
        return _whisper_models[model_size]


def _transcribe_with_faster_whisper(
    wav_path: Path,
    language_hint: str,
    model_size: str,
) -> TranscriptionResult:
    model = _get_whisper_model(model_size)
    # "hi-en" (Hinglish) transcribes cleanly with Whisper auto/Hindi context
    whisper_lang = None if language_hint in ("auto", "hi-en") else language_hint
    prompt = (
        "Transcribe accurately in natural Hindi, English, or Hinglish code-mixed speech."
        if language_hint in ("hi", "hi-en", "auto")
        else None
    )

    segments_iter, info = model.transcribe(
        str(wav_path),
        language=whisper_lang,
        word_timestamps=True,
        vad_filter=True,
        initial_prompt=prompt,
    )

    segments: List[TranscribedSegment] = []
    confidences: List[float] = []
    warnings: List[str] = []

    for idx, seg in enumerate(segments_iter):
        start_ms = max(0, int(round(seg.start * 1000)))
        end_ms = max(start_ms + 200, int(round(seg.end * 1000)))
        avg_logprob = float(getattr(seg, "avg_logprob", -0.4))
        conf = round(max(0.05, min(0.99, 1.0 + avg_logprob / 2.5)), 3)
        confidences.append(conf)

        words = []
        for w in getattr(seg, "words", None) or []:
            words.append(
                {
                    "word": w.word.strip(),
                    "start_ms": max(0, int(round(w.start * 1000))),
                    "end_ms": max(0, int(round(w.end * 1000))),
                    "probability": round(float(getattr(w, "probability", conf)), 3),
                }
            )

        text = (seg.text or "").strip()
        if text:
            segments.append(
                TranscribedSegment(
                    idx=len(segments),
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                    confidence=conf,
                    words=words,
                )
            )

    avg_conf = round(sum(confidences) / len(confidences), 3) if confidences else 0.0
    if avg_conf and avg_conf < 0.55:
        warnings.append("Low average ASR confidence; review transcript before burning captions.")
    if not segments:
        warnings.append("No clear speech detected in audio track.")

    detected_lang = getattr(info, "language", None) or language_hint
    return TranscriptionResult(
        provider="faster_whisper",
        model_name=f"whisper-{model_size}",
        language=language_hint if language_hint != "auto" else detected_lang,
        detected_language=detected_lang,
        confidence_avg=avg_conf,
        full_text=" ".join(s.text for s in segments).strip(),
        segments=segments,
        warnings=warnings,
    )


def _transcribe_with_gemini(wav_path: Path, language_hint: str, api_key: str) -> TranscriptionResult:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    audio_bytes = wav_path.read_bytes()
    prompt = (
        "Transcribe this audio accurately with millisecond timestamps. "
        f"Language preference: {language_hint} (preserve Hindi, English, or Hinglish accurately). "
        "Return strict JSON with keys: detected_language (string), segments (list of {start_ms: int, end_ms: int, text: string, confidence: float}). "
        "Do not invent words if audio is silent or unintelligible."
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
            prompt,
        ],
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    data = json.loads(response.text)
    raw_segs = data.get("segments") or []
    segments: List[TranscribedSegment] = []
    for idx, s in enumerate(raw_segs):
        txt = str(s.get("text") or "").strip()
        if not txt:
            continue
        start_ms = max(0, int(s.get("start_ms", 0)))
        end_ms = max(start_ms + 200, int(s.get("end_ms", start_ms + 1000)))
        conf = float(s.get("confidence", 0.85))
        segments.append(
            TranscribedSegment(
                idx=idx,
                start_ms=start_ms,
                end_ms=end_ms,
                text=txt,
                confidence=round(max(0.0, min(1.0, conf)), 3),
            )
        )
    avg_conf = round(sum(s.confidence for s in segments) / len(segments), 3) if segments else 0.0
    detected = str(data.get("detected_language") or language_hint)
    return TranscriptionResult(
        provider="gemini",
        model_name="gemini-2.5-flash",
        language=language_hint if language_hint != "auto" else detected,
        detected_language=detected,
        confidence_avg=avg_conf,
        full_text=" ".join(s.text for s in segments).strip(),
        segments=segments,
        warnings=[] if segments else ["Gemini transcription returned no speech segments."],
    )


def _acoustic_interval_fallback(
    wav_path: Path,
    language_hint: str,
    reason: str,
) -> TranscriptionResult:
    """When offline or without ASR weights, extract real active audio windows honestly without faking speech."""
    timeline = compute_rms_timeline(wav_path, window_ms=500)
    active_windows = [w for w in timeline if w[2] >= 0.22]
    merged: List[tuple[int, int]] = []
    for s_ms, e_ms, _energy in active_windows:
        if merged and s_ms - merged[-1][1] <= 750:
            merged[-1] = (merged[-1][0], e_ms)
        else:
            merged.append((s_ms, e_ms))

    segments = [
        TranscribedSegment(
            idx=idx,
            start_ms=s_ms,
            end_ms=max(s_ms + 500, e_ms),
            text=f"[Acoustic speech segment {idx + 1} — edit caption]",
            confidence=0.25,
        )
        for idx, (s_ms, e_ms) in enumerate(merged)
    ]
    return TranscriptionResult(
        provider="acoustic_vad_fallback",
        model_name="rms-energy-vad",
        language=language_hint if language_hint != "auto" else "en",
        detected_language=None,
        confidence_avg=0.25 if segments else 0.0,
        full_text=" ".join(s.text for s in segments),
        segments=segments,
        warnings=[
            f"ASR model unavailable ({reason}). Extracted real active audio intervals; edit caption text directly before final export."
        ],
    )


def transcribe_audio_file(
    wav_path: Optional[Path],
    *,
    has_audio: bool,
    language_hint: str = "auto",
) -> TranscriptionResult:
    """Transcribe extracted WAV audio cleanly using configured provider with truthful fallback."""
    settings = get_settings()
    if not has_audio or not wav_path or not wav_path.is_file():
        return TranscriptionResult(
            provider="none",
            model_name="none",
            language=language_hint if language_hint != "auto" else "en",
            detected_language=None,
            confidence_avg=0.0,
            full_text="",
            segments=[],
            warnings=["Source video has no audio stream; speech transcription skipped."],
        )

    provider = settings.TRANSCRIPTION_PROVIDER.lower()
    if provider == "gemini" and settings.GEMINI_API_KEY:
        try:
            return _transcribe_with_gemini(wav_path, language_hint, settings.GEMINI_API_KEY)
        except Exception as exc:
            return _acoustic_interval_fallback(wav_path, language_hint, str(exc)[:160])

    # In auto mode, prefer lightweight cloud Gemini when key is configured to save RAM on free hosts
    if provider == "auto" and settings.GEMINI_API_KEY and settings.ENVIRONMENT != "test":
        try:
            return _transcribe_with_gemini(wav_path, language_hint, settings.GEMINI_API_KEY)
        except Exception:
            pass

    if provider in ("auto", "faster_whisper"):
        try:
            if settings.ENVIRONMENT == "test":
                # In isolated tests, avoid multi-hundred-MB network model downloads unless already cached
                return _acoustic_interval_fallback(
                    wav_path, language_hint, "test environment uses fast deterministic acoustic VAD"
                )
            return _transcribe_with_faster_whisper(wav_path, language_hint, settings.WHISPER_MODEL_SIZE)
        except Exception as exc:
            if settings.GEMINI_API_KEY:
                try:
                    return _transcribe_with_gemini(wav_path, language_hint, settings.GEMINI_API_KEY)
                except Exception as g_exc:
                    return _acoustic_interval_fallback(wav_path, language_hint, str(g_exc)[:160])
            return _acoustic_interval_fallback(wav_path, language_hint, str(exc)[:160])

    return _acoustic_interval_fallback(wav_path, language_hint, f"provider={provider}")
