"""End-to-end check of the crossing-optimisation frame export on CPU.

Builds a three-second 960x540 clip with three dancers, runs detection and
`prepare_crossing_inputs` with a CPU SAM 2.1 predictor and prints the summary.
The CPU device keeps the check off the GPU and only exercises the frame export,
mask propagation and identity merge.

Usage (from the FlowHMR folder):
    runtime\python.exe E:\MMD\制作工具\verify_crossing_fix.py
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(r"E:\MMD\制作工具\FlowHMR")
sys.path.insert(0, str(REPO))

from flowhmr.runtime_environments import RUNTIME

RUNTIME.configure_process()

import cv2  # noqa: E402
import torch  # noqa: E402

from flowhmr.pipeline.v2m_inference import V2MInferenceEngine  # noqa: E402
from flowhmr.utils.runtime_video_processing import VideoProcessor, build_human_detector  # noqa: E402
from flowhmr.utils.sam2_crossing_inputs import prepare_crossing_inputs  # noqa: E402

CLIP = Path(r"C:\Users\USER\AppData\Local\Temp\mmd-ref-check\short3s.mp4")
WORK = REPO / "output" / "crossing_verify"


def main():
    if not CLIP.is_file():
        raise SystemExit(f"missing test clip: {CLIP}")
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    started = time.time()

    detector = build_human_detector(torch.device("cpu"))
    processor = VideoProcessor(detector=detector)
    canonical = processor.transcode(str(CLIP), str(WORK), force_fps=30)
    result = processor.detect_and_track(canonical)
    print(f"[check] tracks={len(result.tracks)} frames={result.total_frames} "
          f"detect_seconds={time.time() - started:.1f}")
    for track in result.tracks:
        print(f"[check] track {track.track_id}: length={track.length} "
              f"range=[{int(track.frames.min())},{int(track.frames.max())}]")

    messages = []
    summary = prepare_crossing_inputs(
        processor, canonical, WORK / "sam2_inputs", device="cpu",
        progress=lambda fraction, message: messages.append((round(fraction, 2), message)))
    print("[check] summary", json.dumps(summary, ensure_ascii=False))
    print("[check] last_progress", messages[-1] if messages else None)
    manifest = json.loads((WORK / "sam2_inputs" / "manifest.json").read_text(encoding="utf-8"))
    print("[check] manifest people", len(manifest["people"]),
          "merges", len(manifest["merges"]), "precision", manifest["precision"])
    print(f"[check] total_seconds={time.time() - started:.1f}")


if __name__ == "__main__":
    main()
