import sys
import time

import numpy as np

from capture_extra import ACTORS, BASE, DEST, POSE, VIDEO, digest, frames, inputs, save

sys.path.insert(0, str(POSE / 'rtm_lib'))
import cv2


JOINTS = np.array([7, 8, 9, 10, 13, 14, 15, 16])
OFFSETS = np.float32([(dx, dy) for dx in (-9, 0, 9) for dy in (-9, 0, 9)])
OPTIONS = dict(winSize=(21, 21), maxLevel=3,
               criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, .03))


def movement(before, after, anchors):
    seeds = (anchors[:, None, :] + OFFSETS).reshape(-1, 2)
    following, success, error = cv2.calcOpticalFlowPyrLK(before, after, seeds, None, **OPTIONS)
    returned, back, reverse_error = cv2.calcOpticalFlowPyrLK(after, before, following, None, **OPTIONS)
    distance = np.linalg.norm(returned-seeds, axis=-1)
    valid = ((success & back).ravel().astype(bool) & (distance <= 1.25)
             & (np.maximum(error, reverse_error).ravel() <= 22))
    valid = valid.reshape(len(anchors), -1)
    shifts = (following-seeds).reshape(len(anchors), -1, 2)
    initial = np.ma.median(np.ma.array(shifts, mask=np.repeat(~valid[:, :, None], 2, axis=2)), axis=1).filled(np.nan)
    inliers = valid & (np.linalg.norm(shifts-initial[:, None], axis=-1) < 3)
    count = inliers.sum(1)
    delta = np.where(inliers[:, :, None], shifts, 0).sum(1) / np.maximum(count, 1)[:, None]
    delta[count < 4] = np.nan
    return delta, count


def capture():
    cv2.setNumThreads(1)
    boxes, valid = inputs()
    reference = np.load(BASE / '第六版' / 'rtmpose60.npy')[:, :, JOINTS]
    shape = reference.shape[:-1]
    delta = np.full((*shape, 2), np.nan, 'f')
    support = np.zeros(shape, np.uint8)
    previous = None
    started = time.monotonic()
    for frame, image in frames(cv2, range(len(boxes))):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if previous is not None:
            selected = (valid[frame-1] & valid[frame])[:, None] & (reference[frame-1, :, :, 2] > .38)
            if selected.any():
                anchors = reference[frame-1, :, :, :2][selected]
                delta[frame, selected], support[frame, selected] = movement(previous, gray, anchors)
        previous = gray
        if (frame+1) % 1800 == 0:
            print('LK', frame+1, round(time.monotonic()-started, 1), flush=True)
    residual = np.full(shape, np.nan, 'f')
    residual[1:] = np.linalg.norm(delta[1:]-np.diff(reference[..., :2], axis=0), axis=-1)
    DEST.mkdir(exist_ok=True)
    save(DEST / 'flow60.npz', source=digest(VIDEO), actors=ACTORS, joints=JOINTS,
         anchor=reference, delta=delta, support=support, residual_px=residual)
    print('Tracked', np.isfinite(residual).sum(), 'of', residual[1:].size, flush=True)


if __name__ == '__main__':
    capture()
