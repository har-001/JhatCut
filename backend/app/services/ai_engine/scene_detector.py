"""OpenCV-based scene boundary detection and speaker/subject tracking."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np


@dataclass
class DetectedScene:
    idx: int
    start_ms: int
    end_ms: int
    score: float
    subject_track: Dict[str, Any]


def detect_scenes_and_subjects(
    video_path: Path,
    duration_ms: int,
    sample_fps: float = 2.0,
) -> List[DetectedScene]:
    """Detect shot boundaries via HSV histogram delta and track primary subject center via Haar face/motion."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return [
            DetectedScene(
                idx=0,
                start_ms=0,
                end_ms=max(1000, duration_ms),
                score=0.5,
                subject_track={"cx": 0.5, "cy": 0.45, "confidence": 0.0, "method": "center_fallback"},
            )
        ]

    native_fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    frame_stride = max(1, int(round(native_fps / max(0.5, sample_fps))))

    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(str(cascade_path)) if cascade_path.is_file() else None

    prev_hist = None
    cut_points_ms: List[tuple[int, float]] = [(0, 1.0)]
    frame_subjects: List[tuple[int, float, float, float, str]] = []

    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % frame_stride == 0:
            ts_ms = int((frame_idx / native_fps) * 1000)
            small = cv2.resize(frame, (320, 180))
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist)

            if prev_hist is not None:
                diff = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                if diff > 0.42 and (ts_ms - cut_points_ms[-1][0]) >= 2500:
                    cut_points_ms.append((ts_ms, round(min(1.0, diff), 3)))
            prev_hist = hist

            # Face / subject center detection
            detected = False
            if face_cascade is not None and not face_cascade.empty():
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(24, 24))
                if len(faces) > 0:
                    # Pick largest face as primary speaker/subject
                    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                    cx = round(float((x + w / 2.0) / small.shape[1]), 3)
                    cy = round(float((y + h / 2.0) / small.shape[0]), 3)
                    frame_subjects.append((ts_ms, cx, cy, 0.85, "face_haar"))
                    detected = True
            if not detected:
                # Edge-energy center of mass fallback (non-fabricated spatial estimate)
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                edges = cv2.Canny(gray, 80, 180)
                ys, xs = np.where(edges > 0)
                if len(xs) > 30:
                    cx = round(float(np.mean(xs) / small.shape[1]), 3)
                    cy = round(float(np.mean(ys) / small.shape[0]), 3)
                    frame_subjects.append((ts_ms, cx, cy, 0.35, "edge_saliency"))
                else:
                    frame_subjects.append((ts_ms, 0.5, 0.45, 0.1, "center_fallback"))
        frame_idx += 1

    cap.release()

    total_ms = max(duration_ms, 1000)
    scenes: List[DetectedScene] = []
    for idx, (start_ms, cut_score) in enumerate(cut_points_ms):
        end_ms = cut_points_ms[idx + 1][0] if idx + 1 < len(cut_points_ms) else total_ms
        if end_ms <= start_ms:
            continue
        samples = [s for s in frame_subjects if start_ms <= s[0] < end_ms]
        if samples:
            avg_cx = round(sum(s[1] for s in samples) / len(samples), 3)
            avg_cy = round(sum(s[2] for s in samples) / len(samples), 3)
            avg_conf = round(sum(s[3] for s in samples) / len(samples), 3)
            methods = {s[4] for s in samples}
            primary_method = "face_haar" if "face_haar" in methods else ("edge_saliency" if "edge_saliency" in methods else "center_fallback")
        else:
            avg_cx, avg_cy, avg_conf, primary_method = 0.5, 0.45, 0.1, "center_fallback"

        scenes.append(
            DetectedScene(
                idx=len(scenes),
                start_ms=start_ms,
                end_ms=end_ms,
                score=cut_score,
                subject_track={
                    "cx": max(0.15, min(0.85, avg_cx)),
                    "cy": max(0.15, min(0.85, avg_cy)),
                    "confidence": avg_conf,
                    "method": primary_method,
                },
            )
        )

    if not scenes:
        scenes.append(
            DetectedScene(
                idx=0,
                start_ms=0,
                end_ms=total_ms,
                score=0.5,
                subject_track={"cx": 0.5, "cy": 0.45, "confidence": 0.1, "method": "center_fallback"},
            )
        )
    return scenes
