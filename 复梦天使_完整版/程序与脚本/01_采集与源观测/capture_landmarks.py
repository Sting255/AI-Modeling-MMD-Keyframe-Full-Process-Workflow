from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import sys
import time

import cv2
import mediapipe as mp
import numpy as np

from capture_extra import ACTORS, BASE, DEST, POSE, VIDEO, WINDOWS, crop, digest, frames, inputs, save


HAND_WINDOWS = [(19, 24), (34, 37), (62, 65), (71, 73), (136, 141), (148, 152), (183, 186)]
VISION = mp.tasks.vision


def landmarks(model, patch, scale, offset, hands):
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(patch, cv2.COLOR_BGR2RGB))
    response = model.detect(image)
    local = response.hand_landmarks if hands else response.pose_landmarks
    if not local:
        return None
    world = response.hand_world_landmarks if hands else response.pose_world_landmarks
    pixels = np.array([[point.x, point.y] for point in local[0]], 'f') * [patch.shape[1], patch.shape[0]]
    coords = np.array([[point.x, point.y, point.z] for point in world[0]], 'f')
    if hands:
        quality = float(response.handedness[0][0].score)
    else:
        quality = [[point.visibility, point.presence] for point in local[0]]
    return pixels * scale + offset, coords, quality


def capture(hands):
    cv2.setNumThreads(1)
    boxes, valid = inputs()
    reference = np.load(BASE / '第六版' / 'rtmpose60.npy')
    windows = HAND_WINDOWS if hands else WINDOWS
    indices = np.concatenate([np.arange(first*60, last*60) for first, last in windows])
    path = POSE / ('hand_landmarker.task' if hands else 'pose_landmarker_full.task')
    model = mp.tasks.BaseOptions(model_asset_buffer=path.read_bytes())
    if hands:
        config = VISION.HandLandmarkerOptions(base_options=model, min_hand_detection_confidence=.32,
                                              min_hand_presence_confidence=.36)
        create = VISION.HandLandmarker.create_from_options
        shape = (len(indices), 3, 2, 21)
    else:
        config = VISION.PoseLandmarkerOptions(base_options=model, min_pose_detection_confidence=.4,
                                              min_pose_presence_confidence=.42)
        create = VISION.PoseLandmarker.create_from_options
        shape = (len(indices), 3, 33)
    DEST.mkdir(exist_ok=True)
    target = DEST / ('mp_hands21.npz' if hands else 'mp_pose33.npz')
    pixels = np.full((*shape, 2), np.nan, 'f')
    world = np.full((*shape, 3), np.nan, 'f')
    quality = np.full(shape[:-1] if hands else (*shape, 2), np.nan, 'f')
    residual = np.full(shape[:-1], np.nan, 'f')
    accepted = np.zeros(shape[:-1], bool)
    started = time.monotonic()
    with ExitStack() as stack:
        models = [stack.enter_context(create(config)) for actor in ACTORS]
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=3))
        for row, (frame, image) in enumerate(frames(cv2, indices)):
            for side in range(2 if hands else 1):
                tasks = {}
                for actor in np.flatnonzero(valid[frame]):
                    box = boxes[frame, actor]
                    if hands:
                        wrist = reference[frame, actor, 9+side]
                        elbow = reference[frame, actor, 7+side]
                        if wrist[2] < .38:
                            continue
                        center = wrist[:2] + .24 * (wrist[:2] - elbow[:2])
                        radius = np.clip((box[3]-box[1])*.127, 54, 115)
                        box = np.r_[center-radius, center+radius]
                        patch = crop(cv2, image, box, (224, 224), 1.)
                    else:
                        patch = crop(cv2, image, box, (384, 512), 1.26)
                    tasks[actor] = pool.submit(landmarks, models[actor], *patch, hands)
                for actor, task in tasks.items():
                    result = task.result()
                    if result is None:
                        continue
                    key = (row, actor, side) if hands else (row, actor)
                    pixels[key], world[key], quality[key] = result
                    if hands:
                        residual[key] = np.linalg.norm(pixels[key][0] - reference[frame, actor, 9+side, :2])
                        accepted[key] = residual[key] <= 32
                    else:
                        torso = pixels[key][[11, 12, 23, 24]]
                        residual[key] = np.median(np.linalg.norm(torso-reference[frame, actor, [5, 6, 11, 12], :2], axis=1))
                        accepted[key] = residual[key] <= 48
                if hands:
                    for actor in np.flatnonzero(accepted[row].all(axis=1)):
                        if np.linalg.norm(pixels[row, actor, 0, 0]-pixels[row, actor, 1, 0]) < 14:
                            accepted[row, actor, residual[row, actor].argmax()] = False
            if row % 240 == 0 or row+1 == len(indices):
                print(target.name, row+1, len(indices), int(accepted.sum()), round(time.monotonic()-started, 1), flush=True)
    save(target, source=digest(VIDEO), model=digest(path), frame=indices, actors=ACTORS, pixels=pixels,
         world=world, quality=quality, accepted=accepted, residual_px=residual)


if __name__ == '__main__':
    capture('--hands' in sys.argv)
