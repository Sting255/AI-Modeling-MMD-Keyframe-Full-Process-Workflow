from pathlib import Path
import json
import os
import sys
import time

root = Path(__file__).resolve().parents[1]
runtime = root / '制作工具' / 'FlowHMR'
sys.path.insert(0, str(runtime))
os.chdir(runtime)
from flowhmr.runtime_environments import RUNTIME
RUNTIME.configure_process()
import cv2
import torch
import numpy as np
from flowhmr.utils.runtime_sam_features import build_sam3d_extractor
from flowhmr.utils.lite_sam_infer import _combine_batches
from flowhmr.utils.sam_gpu_preprocess import prepare_gpu_batch
from flowhmr.utils.sam2_crossing_inputs import _resolve_duplicate_masks, _prune_frame_memory, _extract_frames
from flowhmr.utils.sam2_identity_guard import IdentityGuardSettings


def check_runtime(video):
    _extract_frames(video, runtime / 'output' / '迁移验证', 3, None)
    for duration in (7, 11):
        packed = {1: np.full((20, 1), 15, np.uint8), 2: np.full((20, 1), 240, np.uint8)}
        boxes = np.tile(np.float32([[0, 0, 4, 1], [4, 0, 8, 1]])[:, None], (1, 20, 1))
        packed[2][2:2+duration] = 15
        boxes[1, 2:2+duration] = boxes[0, 0]
        count = _resolve_duplicate_masks(packed, boxes, np.full((2, 20), 4), 20, IdentityGuardSettings())
        assert count == (7 if duration == 7 else 0) and packed[1].all()
    memory = dict.fromkeys(range(200))
    _prune_frame_memory({'output_dict_per_obj': {0: {'non_cond_frame_outputs': memory}}}, 199, 20, 32)
    assert 20 in memory and 167 in memory and 100 not in memory
    print('中文路径、遮挡、内存窗口验证通过', torch.cuda.get_device_name(0), flush=True)


@torch.inference_mode()
def capture():
    source = str(next((root / '制作' / '动作').glob('*遮镜.mp4')))
    check_runtime(source)
    data = json.loads((root / 'pose' / 'raw_all.json').read_text(encoding='utf8'))
    frames = data['frames']
    target = root / 'pose' / 'mhr70.npy'
    progress = root / 'pose' / 'mhr70.partial.npy'
    result = np.load(progress) if progress.exists() else np.full((len(frames), 3, 70, 3), np.nan, 'f')
    valid = np.isfinite(result[:, 0, 0, 0])
    first = np.count_nonzero(valid)
    device = torch.device('cuda:0')
    extractor = build_sam3d_extractor(device, use_compile=False)
    estimator = extractor.estimator
    model = estimator.model
    video = cv2.VideoCapture(source)
    assert video.isOpened()
    stride = round(video.get(cv2.CAP_PROP_FPS) / data['sample_fps'])
    video.set(cv2.CAP_PROP_POS_FRAMES, first * stride)
    width, height = data['width'], data['height']
    focal = np.hypot(width, height)
    intrinsics = torch.tensor([[[focal, 0, width/2], [0, focal, height/2], [0, 0, 1]]], dtype=torch.float32, device=device)
    started = time.time()
    for start in range(first, len(frames), 4):
        batch, indices = [], []
        stop = min(start + 4, len(frames))
        for index in range(start, stop):
            ok, image = video.read()
            assert ok, index
            pixels = torch.as_tensor(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), device=device)
            for person, entry in enumerate(frames[index]['people']):
                box = np.array([entry['box']], dtype=np.float32)
                batch.append(prepare_gpu_batch(pixels, box, intrinsics, estimator.transform))
                indices.append((index, person))
            for skip in range(stride - 1):
                video.grab()
        inputs = _combine_batches(batch, device)
        model._initialize_batch(inputs)
        pose = model.forward_step(inputs, decoder_type='body')['mhr']
        points = (pose['pred_keypoints_3d'] + pose['pred_cam_t'][:, None]).float().cpu().numpy()
        assert np.isfinite(points).all()
        for key, coordinates in zip(indices, points):
            result[key] = coordinates[:70]
        if start == first:
            print('sample nose, ankle', result[start, :, [0, 13]], flush=True)
        if stop % 40 == 0 or start == first or stop == len(frames):
            np.save(progress.with_suffix('.tmp.npy'), result)
            progress.with_suffix('.tmp.npy').replace(progress)
            print(stop, '/', len(frames), 'seconds', round(time.time() - started, 1), 'peak GB',
                  round(torch.cuda.max_memory_allocated() / 1e9, 2), flush=True)
    video.release()
    progress.replace(target)


if __name__ == '__main__':
    capture()
