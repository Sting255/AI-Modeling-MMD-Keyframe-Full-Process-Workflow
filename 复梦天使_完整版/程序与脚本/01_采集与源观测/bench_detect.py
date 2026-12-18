"""Measure person-detection speed on CPU and GPU for one short clip.

Usage (from the FlowHMR folder):
    runtime\python.exe E:\MMD\制作工具\bench_detect.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

REPO = Path(r"E:\MMD\制作工具\FlowHMR")
sys.path.insert(0, str(REPO))

from flowhmr.runtime_environments import RUNTIME

RUNTIME.configure_process()

import torch  # noqa: E402

from flowhmr.utils.runtime_video_processing import VideoProcessor, build_human_detector  # noqa: E402

CLIP = r"C:\Users\USER\AppData\Local\Temp\mmd-ref-check\short3s.mp4"


def run(device):
    detector = build_human_detector(torch.device(device))
    processor = VideoProcessor(detector=detector)
    started = time.time()
    result = processor.detect_and_track(CLIP)
    elapsed = time.time() - started
    print(f"[bench] {device}: frames={result.total_frames} tracks={len(result.tracks)} "
          f"seconds={elapsed:.1f} fps={result.total_frames / elapsed:.1f}", flush=True)
    del detector, processor
    if device == "cuda":
        torch.cuda.empty_cache()


if __name__ == "__main__":
    run("cpu")
    run("cuda")
