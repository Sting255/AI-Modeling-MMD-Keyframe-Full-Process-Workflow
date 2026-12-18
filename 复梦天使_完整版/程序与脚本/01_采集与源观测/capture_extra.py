import hashlib
import json
import sys
import time
from pathlib import Path
from zipfile import ZipFile

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
POSE = ROOT / 'pose'
BASE = ROOT / '制作' / '动作'
DEST = BASE / '原片多源动捕'
VIDEO = next((ROOT / '动作参考').glob('*35683241822.mp4'))
ACTORS = np.array(['C', 'B', 'W'])
WINDOWS = [(26, 29), (30, 33), (49, 53), (58, 60), (62, 65), (71, 73),
           (87, 95), (109, 112), (115, 118), (136, 141), (148, 152),
           (157, 159), (163, 167), (174, 177)]
MIRROR = np.arange(6954, 7026)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def inputs():
    meta = json.loads((POSE / 'raw_all.json').read_text('utf8'))
    with np.load(BASE / 'dance_tracks.npz') as tracks:
        lookup = tracks['lookup']
        valid = (lookup >= 0) & ~tracks['interpolated'].T
    count = meta['frame_count_source']
    stride = round(meta['source_fps'] / meta['sample_fps'])
    if stride != 6 or count != 11446 or len(meta['frames']) != len(lookup):
        raise ValueError('视频和身份表不匹配')
    times = np.arange(len(lookup)) * stride
    boxes = np.empty((count, 3, 4), np.float32)
    for actor in range(3):
        found = np.flatnonzero(valid[:, actor])
        raw = np.array([meta['frames'][frame]['people'][lookup[frame, actor]]['box'] for frame in found])
        for axis in range(4):
            boxes[:, actor, axis] = np.interp(np.arange(count), times[found], raw[:, axis])
    return boxes, np.repeat(valid, stride, axis=0)[:count]


def frames(cv2, indices):
    reader = cv2.VideoCapture(str(VIDEO))
    try:
        if not reader.isOpened() or round(reader.get(cv2.CAP_PROP_FRAME_COUNT)) != 11446:
            raise RuntimeError(VIDEO)
        previous = -1
        for frame in indices:
            if frame != previous + 1:
                if not reader.set(cv2.CAP_PROP_POS_FRAMES, int(frame)):
                    raise RuntimeError(f'原片定位失败 {frame}')
            success, picture = reader.read()
            if not success or picture.shape[:2] != (1080, 1920):
                raise RuntimeError(f'原片读取失败 {frame}')
            yield frame, picture
            previous = frame
    finally:
        reader.release()


def save(path, **items):
    temporary = path.with_suffix('.writing.npz')
    np.savez(temporary, **items)
    temporary.replace(path)


def crop(cv2, picture, box, size, padding):
    scale = max((box[2]-box[0])/size[0], (box[3]-box[1])/size[1]) * padding
    offset = (box[:2]+box[2:])*.5 - np.asarray(size)*scale*.5
    matrix = np.float32([[scale, 0, offset[0]], [0, scale, offset[1]]])
    patch = cv2.warpAffine(picture, matrix, size, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
    return patch, scale, offset


def wholebody():
    sys.path.insert(0, str(POSE / 'rtm_lib'))
    import cv2
    import onnxruntime as ort

    cv2.setNumThreads(2)
    boxes, valid = inputs()
    DEST.mkdir(exist_ok=True)
    model = POSE / 'rtmw-l-384.zip'
    signature = digest(model)
    if signature != 'a87e1af41a0a067776dba7d46e1c21c8f6e9f18e247e0e606718dd1f31e96ffd':
        raise ValueError('RTMW 模型不匹配')
    source = digest(VIDEO)
    target = DEST / 'rtmw133.npz'
    progress = DEST / 'rtmw133.partial.npz'
    start = 0
    points = np.full((len(boxes), 3, 133, 3), np.nan, 'f')
    reflected = np.full((len(MIRROR), 133, 3), np.nan, 'f')
    if progress.exists():
        with np.load(progress) as cached:
            if (cached['source'] != source or cached['model'] != signature
                    or not np.array_equal(cached['valid'], valid) or not np.array_equal(cached['boxes'], boxes)):
                raise ValueError('旧进度与当前输入不符')
            start = int(cached['done'])
            points, reflected = cached['points'], cached['mirror']
    ort.set_default_logger_severity(3)
    with ZipFile(model) as archive:
        session = ort.InferenceSession(archive.read('end2end.onnx'),
                                       providers=['DmlExecutionProvider', 'CPUExecutionProvider'])
    print(session.get_providers(), start, flush=True)
    mean = np.float32([123.675, 116.28, 103.53])
    std = np.float32([58.395, 57.12, 57.375])
    patches, entries = [], []
    started = time.monotonic()
    for frame, image in frames(cv2, range(start, len(boxes))):
        for actor in np.flatnonzero(valid[frame]):
            patch, scale, offset = crop(cv2, image, boxes[frame, actor], (288, 384), 1.25)
            patches.append(patch)
            entries.append((points[frame, actor], scale, offset, False))
        if MIRROR[0] <= frame <= MIRROR[-1]:
            mirror = cv2.flip(image[:, :400], 1)
            patch, scale, offset = crop(cv2, mirror, np.float32([190, 378, 420, 890]), (288, 384), 1.15)
            patches.append(patch)
            entries.append((reflected[frame-MIRROR[0]], scale, offset, True))
        done = frame + 1
        checkpoint = done % 600 == 0 or done == len(boxes)
        if patches and (len(patches) >= 12 or checkpoint):
            batch = (np.asarray(patches, 'f')[:, :, :, ::-1] - mean) / std
            across, down = session.run(None, {'input': np.ascontiguousarray(batch.transpose(0, 3, 1, 2))})
            coords = np.stack([across.argmax(-1), down.argmax(-1)], -1) * .5
            scores = np.minimum(across.max(-1), down.max(-1))
            for index, (output, scale, offset, reflection) in enumerate(entries):
                output[:, :2] = coords[index] * scale + offset
                output[:, 2] = scores[index]
                if reflection:
                    output[:, 0] = 399 - output[:, 0]
                outside = ((output[:, 0] < 0) | (output[:, 0] >= (400 if reflection else 1920))
                           | (output[:, 1] < 0) | (output[:, 1] >= 1080))
                output[outside] = np.nan
            patches.clear()
            entries.clear()
        if checkpoint:
            save(progress, source=source, model=signature, done=done, actors=ACTORS, boxes=boxes,
                 valid=valid, points=points, mirror_frame=MIRROR, mirror=reflected)
            print('RTMW', done, '/', len(boxes), round(time.monotonic()-started, 1), flush=True)
    progress.replace(target)


if __name__ == '__main__':
    wholebody()
