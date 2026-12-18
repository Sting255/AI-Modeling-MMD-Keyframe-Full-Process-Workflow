"""Sample the reference dance, detect people on the full frame and report
where the mirror reflection ends and the nearest real dancer begins.

Usage: python check_mirror.py [stride_frames] [output_json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

VIDEO = Path(r"E:\MMD\动作参考\ReDreaming Angel 复梦天使丨兔宝的舞蹈学习计划_35683241822.mp4")
MODEL = Path(r"E:\MMD\pose\yolov8n-pose.pt")


def main():
    stride = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(r"E:\MMD\pose\mirror_scan.json")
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
    leftmost_right_edge = []
    second_left_x1 = []
    for row in rows:
        counts[len(row["boxes"])] = counts.get(len(row["boxes"]), 0) + 1
        if len(row["boxes"]) >= 2:
            leftmost_right_edge.append(row["boxes"][0][2])
            second_left_x1.append(row["boxes"][1][0])
    leftmost_right_edge = np.array(leftmost_right_edge)
    second_left_x1 = np.array(second_left_x1)
    print("sampled_frames", len(rows), "count_hist", dict(sorted(counts.items())))
    for label, values in (("reflection_right_edge", leftmost_right_edge), ("next_box_x1", second_left_x1)):
        print(label, {str(p): round(float(np.percentile(values, p)), 1)
                      for p in (0, 1, 5, 25, 50, 75, 95, 99, 100)})
    for cutoff in (300, 350, 400, 450):
        keep = [row for row in rows if all(box[2] > cutoff for box in row["boxes"])]
        over = [row["frame"] for row in rows if any(box[0] < cutoff < box[2] for box in row["boxes"])]
        print("cutoff", cutoff, "frames_with_3_or_fewer_after_crop",
              sum(1 for row in rows if sum(1 for box in row["boxes"] if box[2] > cutoff) <= 3),
              "boxes_straddling", len(over), over[:12])


if __name__ == "__main__":
    main()
