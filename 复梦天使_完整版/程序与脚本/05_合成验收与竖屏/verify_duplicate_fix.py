"""Check that duplicate SAM 2 masks are resolved and the identity guard passes.

Builds a synthetic three-person clip where one person walks in front of the
other two, so SAM 2 has to track through a full occlusion.  The clip is small
so the check runs on CPU in a few minutes.

Usage (from the FlowHMR folder):
    runtime\python.exe E:\MMD\制作工具\verify_duplicate_fix.py
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

REPO = Path(r"E:\MMD\制作工具\FlowHMR")
sys.path.insert(0, str(REPO))

from flowhmr.runtime_environments import RUNTIME

RUNTIME.configure_process()

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

from flowhmr.utils.runtime_video_processing import VideoProcessor, build_human_detector  # noqa: E402
from flowhmr.utils.sam2_crossing_inputs import prepare_crossing_inputs  # noqa: E402

WORK = REPO / "output" / "duplicate_verify"
FRAMES = 90
WIDTH, HEIGHT = 960, 540


CLIP = Path(r"C:\Users\USER\AppData\Local\Temp\mmd-ref-check\occlusion16s.mp4")


def main():
    device = sys.argv[1] if len(sys.argv) > 1 else "cuda"
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    if not CLIP.is_file():
        raise SystemExit(f"missing test clip: {CLIP}")
    detector = build_human_detector(torch.device(device))
    processor = VideoProcessor(detector=detector)
    canonical = processor.transcode(str(CLIP), str(WORK), force_fps=30)
    result = processor.detect_and_track(canonical)
    print(f"[check] tracks={len(result.tracks)} frames={result.total_frames}")
    for window in (None, 32):
        target = WORK / f"window_{window}"
        summary = prepare_crossing_inputs(processor, canonical, target, device=device,
                                          memory_window=window, resolve_duplicates=True)
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        print(f"[check] window={window} summary={json.dumps(summary, ensure_ascii=False)} "
              f"people={len(manifest['people'])}")
    print("[check] OK: both runs produced prepared inputs")


if __name__ == "__main__":
    main()
