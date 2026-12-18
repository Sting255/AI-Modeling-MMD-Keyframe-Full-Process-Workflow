"""Detect people across the mirror-masked dance clip and report the counts.

Usage: python check_masked.py [stride_frames] [output_json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

VIDEO = Path(r"E:\MMD\制作\动作\复梦天使_遮镜.mp4")
MODEL = Path(r"E:\MMD\pose\yolov8n-pose.pt")


def main():
    stride = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(r"E:\MMD\pose\masked_scan.json")
    model = YOLO(str(MODEL))
    capture = cv2.VideoCapture(str(VIDEO))
    if not capture.isOpened():
        raise RuntimeError(f"cannot open {VIDEO}")
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    rows = []
    for frame_no in range(0, total, stride):
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_no)
        ok, frame = capture.read()
        if not ok:
            break
        result = model.predict(frame, verbose=False, imgsz=640, conf=0.25, device="cpu", max_det=12)[0]
        boxes = [[round(float(v), 1) for v in box] for box in result.boxes.xyxy.cpu().numpy()]
        rows.append({"frame": frame_no, "boxes": sorted(boxes)})
    capture.release()
    output.write_text(json.dumps({"video": str(VIDEO), "stride": stride, "rows": rows}, ensure_ascii=False), encoding="utf-8")

    counts = {}
    for row in rows:
        counts[len(row["boxes"])] = counts.get(len(row["boxes"]), 0) + 1
    print("sampled_frames", len(rows), "count_hist", dict(sorted(counts.items())))
    left = [row["boxes"][0][0] for row in rows if row["boxes"]]
    touching = [row["frame"] for row in rows if row["boxes"] and row["boxes"][0][0] < 2]
    print("leftmost_x1", {str(p): round(float(np.percentile(left, p)), 1) for p in (0, 1, 5, 25, 50)})
    print("frames_with_box_touching_left_edge", len(touching), touching[:20])
    over = [row["frame"] for row in rows if len(row["boxes"]) > 3]
    print("frames_with_more_than_3", len(over), over[:20])
    for row in rows[:6]:
        print(row["frame"], [b[0:1] + b[2:3] for b in row["boxes"]])


if __name__ == "__main__":
    main()
