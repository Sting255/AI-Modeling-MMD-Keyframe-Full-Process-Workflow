# Source Video, Multi-Source Mocap, and Observation Data

## 1. Source Footage and Time Baseline

- Source file: the 《复梦天使》 (ReDreaming Angel) dance reference under `动作参考`, 1920×1080, **60 fps**, 11,446 frames, total duration about 190.77 seconds.
- The source starts at 0 and ends at maximum frame index 11,445; Blender, mesh CSVs, and final videos are 1-based. `Blender = 原片索引 + 1`, and time in seconds `= 原片索引 / 60`.
- The last two source frames are black. When solving the full song, 0-based indices 11,444 and 11,445 are extended from the last evaluated pose at 11,443 so black-frame data does not contaminate the solve.
- The music master `制作\动作\第十版\复梦天使_中文版.wav` is 48 kHz stereo. The full-song final takes `11446×800 = 9,156,800` samples (800 samples per frame). The vertical version uses 3,043 frames starting at frame 8,073, corresponding to the master audio beginning at 134.533333 seconds.

## 2. Fixed Three-Person Identity Axis

The character order is C, B, W: cream-colored outfit, blue outfit, and white outfit, respectively. The three characters swap positions in the source video, so **do not index arrays by screen left/center/right**; always use the identity axis C→B→W. Old model object names differ across exports due to de-identification; scripts follow the order in `dance_rig.json`, `dance_tracks.npz`, and `observations60.npz`.

Three methods for checking identity:

1. Compare clothing color, hair, and tail ornaments from the previous frame to the next rather than relying on single-frame screen position;
2. Across occlusions, continuously track the torso center of the body's dominant color region, hips, and optical flow;
3. When crossings or occlusions occur, first check the depth order between the visible other person and the occluder, then generalize again; do not force curves onto the wrong person.

## 3. Tools and Raw Artifacts

Data root: `D:\MMD\制作\动作\原片多源动捕`. Existing data can be used directly; rerunning capture may overwrite original files, so back them up first.

| File | Contents | Coordinates/Markers |
|---|---|---|
| `observations60.npz` | `xy[11446,3,12,2]`, `sources`, `foot_xy`, foot flags, `flow_ok`, etc. | 12 joints are left/right shoulder, elbow, wrist, hip, knee, ankle; pixel coordinates have origin at upper-left; `sources`: 1=RTMPose, 2=RTMW, 4=MediaPipe Pose, 8=SAM 3D |
| `rtmw133.npz` | `points[帧,人,133,3]` x, y, SimCC scores | 0–16 body, 17–22 feet, 23–90 face, 91–111/112–132 left/right hands |
| `mp_pose33.npz` | 33-point pixel and local 3D estimates for a selected 49-second clip | `quality` visibility/presence; cannot be used directly as world coordinates |
| `mp_hands21.npz` | 25-second gesture clip, 21 points per left/right hand | includes wrist point, local 3D, and handedness scores |
| `dense70.npz` | FlowHMR/SAM 3D Body MHR70 for 8 clips | `camera_xyz` includes camera translation; 13–14 ankles; 15–20 left/right toes/heels |
| `flow60.npz` | Full-song sparse bidirectional optical flow `delta`, `support`, `residual_px` | describes adjacent-frame displacement; cannot be integrated over time as positions |

The `pose` directory retains the RTM/RTMW and MediaPipe weights `rtmw-l-384.zip`, `rtmpose-m.zip`, `pose_landmarker_full.task`, `hand_landmarker.task`, `yolov8n-pose.pt`, `beats.npy`, `onset.npy`, `raw_all.json`, and historical shape data.

## 4. Multi-Source Fusion Rules

`prepare_motion_sources.py` turns multi-network results into consistent 2D observations. The following thresholds are project operating parameters, not universal standards:

- RTMPose score >0.55; RTMW score ≥2.8.
- MediaPipe Pose first requires torso keypoint deviation ≤48 px from RTMPose, then requires visibility and presence ≥0.6.
- SAM 3D uses points projected to the camera for selection; do not mix its own local coordinate system with MediaPipe `world`.
- Around each joint, take a neighborhood of 4.2% of the body bounding-box height, clamped to 16–36 px; count support from other sources in the neighborhood and choose the neighboring point with the most support.
- Write a value only when at least two sources agree; fusion weights for RTMPose, RTMW, MediaPipe, and SAM3D are 1, 1, 0.65, and 0.8.
- Keep unconfirmed points missing; downstream must not zero-fill. Missing measurements and low confidence do not mean "standing still with hands still".

Example of reading the data:

```python
import numpy as np
with np.load(r"D:\MMD\制作\动作\原片多源动捕\observations60.npz") as obs:
    xy = obs["xy"]               # [帧, 人, 12 关节, 2]
    src = obs["sources"]         # 位掩码，0 表示没有一致观测
    frame_t = 5292               # 原片 0 起，约 88.2 秒
    ankle = xy[frame_t, 2, 10]   # 人物 W 的一个踝关节示例；按实际关节顺序确认
    rise = obs["foot_rise_px"][frame_t, 2]
```

Do not copy incomplete slices blindly; compute from `frame/60` according to the actual array shapes and task. NaN values in the data must be handled explicitly.

## 5. Why This Is Not "Depth-Camera-Style" Ground Truth

Fixed-camera monocular video provides only a 2D projection and cannot uniquely determine front-back depth, occluded knees/hands, fingers behind the back, or rolling of the soles. This project combines:

- the known stage floor and reference-skeleton physical range for the costume/scene;
- approximately constant human bone lengths and joint range of motion;
- frame-to-frame motion continuity and optical flow;
- model evidence that is more reliable when visible, switching supporting evidence during occlusion.

The output is therefore "reproducible constrained 3D animation", not precision metrology-grade volumetric capture.

### Occlusion and Mirror-Image Cases

- At about 46 seconds, turning; at 47 seconds, people separate front-to-back; reconstruct with reference front/back poses.
- At 115.9–117.1 seconds, two people in the back row are occluded; retain missing observations for the main view. For the mirror-flipped blue dancer, the right ankle had 72 frames of agreement while the left ankle had only 7; the mirror is used only to check direction and rhythm, its coordinates are uncalibrated, and it does not replace the main view.
- In the 136–141 second hands special, the three characters' right hands retain a total of 812 usable hand frames; the left hands lack sufficient cross-confirmation, and hand gestures behind the back remain unknown inference.
- Small jumps around 88.2 seconds and 174.5 seconds are jointly checked for takeoff and landing using both ankles rising, lateral movement, pelvis, and local upward candidates; `foot_rise_px` is affected by distance and toe lifting and is not an altimeter.
- The final two black frames of the source must be excluded; do not let dark-frame average color or pose corrupt the ending.

## 6. Capture Programs and Environment

This stage is the project's historical/reusable capture pipeline. Artifacts already exist, so normal production does not require rerunning it every time. Programs are under `制作工具`, with corresponding weights under `pose` and `制作工具\FlowHMR`.

```powershell
cd D:\MMD
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
& .\.renderenv\Scripts\python.exe -B 制作工具\capture_extra.py
& .\pose\.motionenv\Scripts\python.exe -B 制作工具\capture_landmarks.py
& .\pose\.motionenv\Scripts\python.exe -B 制作工具\capture_landmarks.py --hands
& .\制作工具\FlowHMR\runtime\python.exe -B 制作工具\capture_dense3d.py
& .\.renderenv\Scripts\python.exe -B 制作工具\capture_flow.py
& .\.renderenv\Scripts\python.exe -B 制作工具\prepare_motion_sources.py
```

| Step | Program | Purpose |
|---|---|---|
| Pose supplementation | `capture_extra.py` | Prepare/supplement RTMPose and RTMW observations |
| Body and hand keypoints | `capture_landmarks.py [--hands]` | Run Pose/HandLandmarker in the MediaPipe environment; clip ranges and frame numbers are in the script |
| 3D candidates | `capture_dense3d.py` | FlowHMR SAM 3D Body MHR70 per frame over eight clips |
| Optical flow | `capture_flow.py` | Bidirectional optical flow on joint candidates and residual checks |
| Fusion | `prepare_motion_sources.py` | Filter, perform neighborhood voting, generate observations, and write capture statistics |

Environment notes:

- `.renderenv` uses Python 3.12.8, NumPy 2.5.5.
- `pose\.motionenv` uses Python 3.12.8, MediaPipe 1.4.0, NumPy 2.3.5, Pillow 13.0.0; the `pip` module may not be installed, so do not rely on it for runtime diagnosis.
- FlowHMR `runtime\python.exe` is Python 3.10.11, currently showing NumPy 1.26.4; complete versions/models are provided by `FlowHMR-Windows-v0.4.3.zip`. Do not mix the GPU capture environment with the final CPU rendering environment.

## 7. Data Quality Check Order

1. Confirm source fingerprint/frame count first, and align duration and musical beats.
2. View the per-joint distribution of frames with `sources==0` in `observations60.npz`; do not look only at coverage percentage.
3. Sample frames separately for soles, lateral jumps, hand-holding, and audience occlusion; inspect the original image, 2D plotted points, and overlaid 3D projection.
4. Check handedness against body left/right; do not use the mirror as the primary view.
5. Preserve identity C/B/W and frame numbers when merging; do not let `np.nan_to_num` silently turn NaN into zero.
6. For any threshold change, produce before/after coverage differences and key-frame reviews in a new output directory; keep original observations.

## 8. Common Failure Modes

- Treating 30 fps as 60 fps: all frame time differences are wrong, second differences are too large, and retargeting twitches.
- Ordering people by screen left/right: identities jump during crossing or position swaps.
- Applying strong constraints to fingers behind the back or occluded knees: the model flips unpredictably, worse than retaining uncertainty.
- Looking only at 2D-projection proximity: depth can be reversed while the projection still looks close; combine bone lengths, continuous orientation, and source footage.
- Writing source frame 0 as Blender frame 1: every later graybox and final video is off by one; always validate against a unified timeline.
