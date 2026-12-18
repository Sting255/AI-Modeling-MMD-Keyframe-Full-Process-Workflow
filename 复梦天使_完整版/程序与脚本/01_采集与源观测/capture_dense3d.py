import time

from capture_extra import ACTORS, DEST, VIDEO, digest, frames, inputs, save
from capture_mhr import (cv2, np, torch, build_sam3d_extractor, prepare_gpu_batch,
                         _combine_batches)


SEGMENTS = [(27, 28.3, 'W'), (50.4, 52.3, 'B'), (62.7, 64.6, 'B'),
            (88, 89.5, 'CBW'), (93.3, 94.6, 'C'), (109.6, 110.9, 'W'),
            (149, 150.9, 'B'), (174.3, 175.8, 'CBW')]


@torch.inference_mode()
def capture():
    boxes, valid = inputs()
    selected = np.zeros_like(valid)
    for first, last, actors in SEGMENTS:
        selected[round(first*60):round(last*60)] = [label in actors for label in ACTORS]
    indices = np.flatnonzero(selected.any(1))
    requested = selected[indices] & valid[indices]
    source = digest(VIDEO)
    DEST.mkdir(exist_ok=True)
    result = DEST / 'dense70.npz'
    pending = DEST / 'dense70.partial.npz'
    camera_xyz = np.full((len(indices), 3, 70, 3), np.nan, 'f')
    start = 0
    if pending.exists():
        with np.load(pending) as cache:
            if (not np.array_equal(cache['frame'], indices) or cache['source'] != source
                    or not np.array_equal(cache['valid'], requested)
                    or not np.array_equal(cache['boxes'], boxes[indices])):
                raise ValueError('三维动捕的断点与输入不符')
            camera_xyz, start = cache['camera_xyz'], int(cache['done'])
    device = torch.device('cuda:0')
    estimator = build_sam3d_extractor(device, use_compile=False).estimator
    model = estimator.model
    focal = np.hypot(1920, 1080)
    camera = torch.tensor([[[focal, 0, 960], [0, focal, 540], [0, 0, 1]]],
                          device=device, dtype=torch.float32)
    batches, keys = [], []
    started = time.monotonic()
    for row, (frame, image) in enumerate(frames(cv2, indices[start:]), start):
        tensor = torch.as_tensor(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), device=device)
        actors = np.flatnonzero(requested[row])
        if len(actors):
            prepared = prepare_gpu_batch(tensor, boxes[frame, actors], camera, estimator.transform)
            batches.append({name: value.expand(len(actors), 3, 3) if name == 'cam_int'
                            else value.transpose(0, 1) for name, value in prepared.items()})
            keys.extend((row, actor) for actor in actors)
        done = row+1
        checkpoint = done % 90 == 0 or done == len(indices)
        if batches and (len(keys) >= 9 or checkpoint):
            batch = _combine_batches(batches, device)
            model._initialize_batch(batch)
            body = model.forward_step(batch, decoder_type='body')['mhr']
            points = (body['pred_keypoints_3d'] + body['pred_cam_t'][:, None]).float().cpu().numpy()
            if len(points) != len(keys) or not np.isfinite(points).all():
                raise ValueError(f'三维关键点无效 {frame}')
            for key, sample in zip(keys, points):
                camera_xyz[key] = sample[:70]
            keys.clear()
            batches.clear()
        if checkpoint:
            save(pending, frame=indices, source=source, actors=ACTORS, camera_xyz=camera_xyz,
                 valid=requested, boxes=boxes[indices], done=done, intrinsics=camera[0].cpu().numpy())
            print('SAM 3D', done, '/', len(indices), round(time.monotonic()-started, 1), flush=True)
    pending.replace(result)


if __name__ == '__main__':
    capture()
