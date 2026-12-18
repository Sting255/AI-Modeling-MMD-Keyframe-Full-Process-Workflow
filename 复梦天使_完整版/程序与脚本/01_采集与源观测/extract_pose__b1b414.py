from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
from ultralytics import YOLO


VIDEO = Path(r"E:\MMD\动作参考\ReDreaming Angel 复梦天使丨兔宝的舞蹈学习计划_35683241822.mp4")
MODEL_PATH = Path(__file__).with_name("yolov8n-pose.pt")
POSE_NAMES = [
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
]
OUTFIT_TAGS = ("cream", "blue", "white")
MIRROR_CUTOFF = 460


def torso_color_scores(frame, box):
    x1, y1, x2, y2 = box
    body_w, body_h = max(x2 - x1, 1), max(y2 - y1, 1)
    xa = max(int(x1 + body_w * 0.3), 0)
    xb = min(int(x2 - body_w * 0.3), frame.shape[1])
    ya = max(int(y1 + body_h * 0.29), 0)
    yb = min(int(y1 + body_h * 0.43), frame.shape[0])
    patch = frame[ya:yb, xa:xb]
    if patch.size == 0:
        return {"cream": 0.0, "blue": 0.0, "white": 0.0}
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    total = max(patch.shape[0] * patch.shape[1], 1)
    cream = ((h >= 4) & (h <= 38) & (s >= 30) & (v >= 85)).sum() / total
    blue = ((h >= 85) & (h <= 140) & (s >= 25) & (v <= 230)).sum() / total
    white = ((s <= 62) & (v >= 125)).sum() / total
    return {"cream": float(cream), "blue": float(blue), "white": float(white)}


def export_pose(seconds: float | None, output_name: str, fps: float = 10.0):
    capture = cv2.VideoCapture(str(VIDEO))
    if not capture.isOpened():
        raise RuntimeError(f"Could not open {VIDEO}")

    src_fps = capture.get(cv2.CAP_PROP_FPS)
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    stop_at = min(count, int(seconds * src_fps)) if seconds else count
    stride = max(int(round(src_fps / fps)), 1)
    expected_samples = (stop_at + stride - 1) // stride
    model = YOLO(str(MODEL_PATH))
    frames = []

    for frame_no in range(stop_at):
        ok, frame = capture.read()
        if not ok:
            break
        if frame_no % stride:
            continue

        roi = frame[:, MIRROR_CUTOFF:]
        results = model.predict(roi, verbose=False, imgsz=640, conf=0.18, device="cpu", max_det=12)
        result = results[0]
        candidates = []
        if result.boxes is not None and result.keypoints is not None:
            boxes = result.boxes.xyxy.cpu().numpy()
            cls = result.boxes.cls.cpu().numpy()
            conf = result.boxes.conf.cpu().numpy()
            points = result.keypoints.data.cpu().numpy()
            for box, kind, score, keypoints in zip(boxes, cls, conf, points):
                if int(kind) != 0:
                    continue
                x1, y1, x2, y2 = box
                full_box = [float(x1 + MIRROR_CUTOFF), float(y1), float(x2 + MIRROR_CUTOFF), float(y2)]
                color_scores = torso_color_scores(frame, full_box)
                full_points = keypoints.copy()
                full_points[:, 0] += MIRROR_CUTOFF
                candidates.append({
                    "box": [round(float(x), 2) for x in full_box],
                    "det_conf": round(float(score), 4),
                    "scores": color_scores,
                    "keypoints": [[round(float(x), 2), round(float(y), 2), round(float(c), 4)]
                                  for x, y, c in full_points],
                })

        # The model occasionally reads a sharp shadow on the back wall as a
        # fourth person. The three actual dancers have substantially stronger
        # detections, so retain the three strongest person boxes for this shot.
        candidates = sorted(candidates, key=lambda item: item["det_conf"], reverse=True)[:3]

        selected = {tag: None for tag in OUTFIT_TAGS}
        for tag in OUTFIT_TAGS:
            tagged = [item for item in candidates if item["scores"][tag] >= 0.08]
            if tagged:
                selected[tag] = max(tagged, key=lambda item: item["scores"][tag])["keypoints"]
        frames.append({
            "t": round(frame_no / src_fps, 4),
            "people_detected": len(candidates),
            "people": [
                {"box": c["box"], "outfit_scores": c["scores"], "det_conf": c["det_conf"],
                 "keypoints": c["keypoints"]}
                for c in sorted(candidates, key=lambda c: c["box"][0])
            ],
            **selected,
        })

        if len(frames) % 100 == 0 or len(frames) == 1 or len(frames) == expected_samples:
            print(f"frame={frame_no}/{stop_at} t={frame_no/src_fps:.1f}s detected={len(candidates)}")
            if len(frames) == 1:
                print("initial people", json.dumps(frames[-1]["people"], ensure_ascii=False))

    capture.release()
    output = Path(__file__).with_name(output_name)
    data = {
        "source": str(VIDEO),
        "source_fps": src_fps,
        "sample_fps": fps,
        "width": width,
        "height": height,
        "frame_count_source": count,
        "model": MODEL_PATH.name,
        "mirror_crop_x": MIRROR_CUTOFF,
        "keypoint_format": "COCO-17, [pixel_x, pixel_y, confidence], source image pixels",
        "outfit_tags": OUTFIT_TAGS,
        "keypoint_names": POSE_NAMES,
        "frames": frames,
    }
    output.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"saved {output} with {len(frames)} samples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--fps", type=float, default=10.0)
    parser.add_argument("--output", default="opening.json")
    args = parser.parse_args()
    export_pose(args.seconds, args.output, args.fps)
