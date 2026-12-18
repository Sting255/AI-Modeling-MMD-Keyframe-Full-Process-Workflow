"""Check that pruning SAM 2 per-frame memory leaves the tracked masks unchanged.

Runs the crossing preparation twice on the same clip, once with the full
per-frame memory and once with pruning, and compares the packed masks and boxes
byte for byte.  Also reports peak host memory for each run.

Usage (from the FlowHMR folder):
    runtime\python.exe E:\MMD\制作工具\verify_memory_prune.py [device]
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import threading
import time
from pathlib import Path

REPO = Path(r"E:\MMD\制作工具\FlowHMR")
sys.path.insert(0, str(REPO))

from flowhmr.runtime_environments import RUNTIME

RUNTIME.configure_process()

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import psutil  # noqa: E402
import torch  # noqa: E402

from flowhmr.utils.runtime_video_processing import VideoProcessor, build_human_detector  # noqa: E402
from flowhmr.utils.sam2_crossing_inputs import prepare_crossing_inputs  # noqa: E402

CLIP = Path(r"C:\Users\USER\AppData\Local\Temp\mmd-ref-check\short20s.mp4")
WORK = REPO / "output" / "prune_verify"


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(device, memory_window):
    target = WORK / f"window_{memory_window}"
    if target.exists():
        shutil.rmtree(target)
    process = psutil.Process()
    peak = [0]
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            peak[0] = max(peak[0], process.memory_info().rss)
            time.sleep(0.2)

    watcher = threading.Thread(target=sample, daemon=True)
    watcher.start()
    started = time.time()
    detector = build_human_detector(torch.device(device))
    processor = VideoProcessor(detector=detector)
    summary = prepare_crossing_inputs(processor, str(CLIP), target, device=device,
                                      memory_window=memory_window)
    stop.set()
    watcher.join()
    files = sorted(target.glob("object_*_masks.npy"))
    digests = [file_digest(path) for path in files]
    boxes = [np.load(path)["body_boxes"] for path in sorted(target.glob("object_*_boxes.npz"))]
    result = dict(summary=summary, digests=digests, boxes=boxes,
                  peak_mb=round(peak[0] / 2 ** 20), seconds=round(time.time() - started, 1))
    del detector, processor
    if device == "cuda":
        torch.cuda.empty_cache()
    return result


def main():
    device = sys.argv[1] if len(sys.argv) > 1 else "cuda"
    if not CLIP.is_file():
        raise SystemExit(f"missing test clip: {CLIP}")
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    full = run(device, None)
    pruned = run(device, 32)
    print(f"[check] full   : peak_rss={full['peak_mb']} MB seconds={full['seconds']} people={full['summary']['people']}")
    print(f"[check] pruned : peak_rss={pruned['peak_mb']} MB seconds={pruned['seconds']} people={pruned['summary']['people']}")
    print("[check] mask_digests_equal", full["digests"] == pruned["digests"], len(full["digests"]))
    same_boxes = all(np.array_equal(a, b, equal_nan=True) for a, b in zip(full["boxes"], pruned["boxes"]))
    print("[check] body_boxes_equal", same_boxes)
    if full["digests"] != pruned["digests"] or not same_boxes:
        raise SystemExit("[check] FAILED: pruning changed the tracked result")
    print("[check] OK: pruning leaves the tracked masks and boxes identical")


if __name__ == "__main__":
    main()
