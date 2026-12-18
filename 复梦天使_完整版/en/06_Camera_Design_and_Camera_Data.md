# Camera Design and Camera Data

## 1. Choosing the Camera Approach

### 1.1 Fixed-Camera Baseline

`native_stage.py` places a fixed camera at ground level and generates `stage.blend` from the calibrated eye point, orientation, and focal length in `motion.npz`. A fixed camera is best for validating motion; before producing the final film, it is often used to watch five key motion sections or the full song from a fixed viewpoint.

### 1.2 Historical 28-Segment Plan

`final_camera.py` builds 28 storyboard segments on the musical beats, including eight large close-ups of about 1.6 seconds each. It provided a way to inspect the eyes, expressions, and clothing, but the mechanical switching was criticized as "better not to cut at all; it is just random cutting." It is still stored in `制作\原生60帧\最终交付`. It is retained for comparison and is not the current official camera plan.

### 1.3 Current 17-Segment Spatial Plan

This plan is based on the reference video supplied by the user, [BV1pyPfzwESS](https://www.bilibili.com/video/BV1pyPfzwESS/), Bilibili information, and `D:\MMD\ReDreaming Angel camera.zip` (which contains Qian Yue Qi Yi's camera VMD for three characters). The goal is to include lateral tracking, dolly moves, roll, follow shots, and subtle breathing motion in close-ups, without turning the original front-back blocking into three people standing apart, and without letting showy moves interfere with the actual dance steps.

## 2. Reference Data Source and Licensing

- File: `ReDreaming Angel camera.zip`; the script extracts/parses only the VMD file whose title contains "三人".
- The VMD contains 739 sorted keyframes. `final_camera.read_vmd()` parses formats such as `<I7f24BIB`, checks that frame numbers are increasing, and extracts camera/view, translation, rotation, and focal-length curves.
- `spatial_camera.interpolate()` solves Bezier timing segment by segment across the keyframes of the compressed view curve, extracts lateral/vertical position, distance, view angle, radius, and related quantities, and reconstructs the per-frame camera matrix, eye point, and focal length.
- The reference camera represents the cinematography of a similar work based on the original choreography; it is used only locally for private, non-commercial purposes. **Do not redistribute the zip containing raw camera data, `camera.npz`, `blend`, or publicly reconstructable data.** Publishing the film requires the credit "Original camera author: Qian Yue Qi Yi (adapted)" (原始署名“镜头原作者：千月其一（改编）”). Before publicly releasing comparison versions, also verify authorization for the original video, characters, and music.
- A reference camera cannot replace pose solving. Establish reliable 60 fps motion first, then adapt it to the animation skeleton.

## 3. Generation and Storage

Key files:

| File | Contents |
|---|---|
| `制作\原生60帧\空间运镜版\空间运镜.blend` | Final editable camera project; cut points specify a camera through timeline markers or camera animation |
| `...\空间运镜版\camera.npz` | `eye`, `rotation` (quaternion x,y,z,w), `lens`, `cuts`, `focus` |
| `...\空间运镜版\镜头表.csv` | First frame, start time in seconds, end time in seconds, name; human-readable verification |
| `制作\原生60帧\运镜版\全曲\motion.npz` | Motion from the older local camera plan, used by the old `final_camera`/review |

Design steps in `spatial_camera.py`:

- Use the 60 fps full-body solve `geometry()` to obtain head/hand/foot positions; for each of the three characters, take projections of `頭`, upper hand points, shoulder, elbow, etc. as framing constraints.
- Ensemble-dance shots track the group center; lateral movement, dolly, and roll amplitudes are derived by smoothing the reference curves and grouping them. Avoid cropping heads, cutting feet out of frame, or cutting into a character's body.
- Lead-dancer reveal/left-right beat pickups: choose the designated character's head for close-up tracking, move the eye point back by roughly an appropriate distance, bias it slightly toward the corresponding side, and lower the camera height a little, keeping the lens from getting too close to skin and hair.
- Continuous follow shots smoothly shift the lead/group weighting; wide shots pull back to show the stage while keeping the characters recognizable.
- Cut points are fixed near beats; the 0.67-second short close-ups of the cinematic performance are intentionally brief holds, not missing data in adjacent frames.

## 4. Current 17-Segment Camera Table

Use `镜头表.csv` as the authority. Different places use 0-based or 1-based frame numbers, so time in seconds is the most reliable reference:

| First frame of final film (1-based) | Start (s) | End (s, approx.) | Name / purpose |
|---:|---:|---:|---|
| 1 | 0.000 | 48.383 | Opening and verse; establish the three-person stage and performance |
| 2904 | 48.383 | 49.083 | Lead-dancer reveal close-up |
| 2946 | 49.083 | 61.583 | Three-person dolly (push/pull) |
| 3696 | 61.583 | 64.617 | Lateral arc move |
| 3878 | 64.617 | 65.283 | Left beat pickup |
| 3918 | 65.283 | 65.950 | Right beat pickup |
| 3958 | 65.950 | 85.550 | Continuous three-person follow shot |
| 5134 | 85.550 | 92.117 | Stage wide shot |
| 5528 | 92.117 | 134.533 | Return to the three characters |
| 8073 | 134.533 | 135.233 | Second lead-dancer reveal |
| 8115 | 135.233 | 147.733 | Three-person dolly (push/pull) |
| 8865 | 147.733 | 150.767 | Lateral arc move |
| 9047 | 150.767 | 151.433 | Left beat pickup |
| 9087 | 151.433 | 152.100 | Right beat pickup |
| 9127 | 152.100 | 171.700 | Continuous three-person follow shot |
| 10303 | 171.700 | 178.267 | Wide shot |
| 10697 | 178.267 | 190.767 | Return to the three characters and curtain call |

Note: the `cuts` array may store 0-based sample positions (for example, 2903 corresponds to displayed frame 2904), while `镜头表.csv` records Blender 1-based first frames. When writing extraction scripts, use the `camera.npz` index and the actual final-film frame as the authority, and first extract test frames before and after each cut point.

## 5. Front-Facing Lock for Key Positions

Around 1:53 (about 110–113 seconds in the video), the three characters overlap in blocking before and after the chorus. A laterally shifted camera is deflected by about 6.5° at 1:53 and about 24.7° at 1:56; two bodies that originally differ only by one person's front-back depth separate in side view, breaking the original staging relationships.

`spatial_camera.py` blends the original curve toward a front-facing camera pose in the interval from about 1:49 to 2:01:

- Compute the eye point and frontal direction, then blend in the frontal eye point/orientation/focal length;
- Begin the transition at about 109 seconds, hold the front-facing pose from about 111–119 seconds, and cut back at 121 seconds;
- The result keeps the normal camera rhythm, but this section does not manufacture false wide separation through lateral movement; allow the front row to occlude the back row when necessary.

After modifying the lock interval, also check the human bounding-volume projection and occlusion exclusion in `spatial_review.py` (they stay in sync with the camera); otherwise old rules will misclassify newly exposed front-row clothing or background.

## 6. Background and Stage Constraints in Camera Work

- `--trim-curtain` clamps curtain vertices to z ≥ 0 when they are finally read; otherwise the floor mirror shows coplanar strips/dark bands.
- `final_look.stabilize` offsets duplicate-name materials on `阶台/徽章/灯具` by layer (y offset about 0.0001–0.00085); see manual 07 for details.
- The camera must not fill the frame with a distant background that does not exist; when changing aspect ratio/orientation to vertical, new framing must capture the new top and bottom edges.
- For frames with large camera changes, close-ups, or wide shots, the three-dimensional characters' front boundaries must lie within the z clipping range; ambient glow sticks "too close to the camera" are hidden by rule (within about 1.15).
- The camera cut points in `camera.npz` and `concert.blend` must match; replacing only the npz without updating the camera animation causes motion and eye-point desynchronization.

## 7. Previews, Sampling, and Acceptance Conditions

```powershell
$env:PYTHONUTF8 = '1'
& .\.renderenv\Scripts\python.exe -B 制作工具\spatial_camera.py
```

This script rewrites `空间运镜版\camera.npz` and `镜头表.csv`; back up the old files first. Then use `concert.py --camera-preview` (requires `--final`; do not add `--audit/--ss`) to generate keyframes, or extract renders directly:

```powershell
$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'
& $bt -b '制作\原生60帧\空间运镜版\空间运镜.blend' --python-exit-code 1 `
  -P 制作工具\concert.py -- --toon --final --trim-curtain `
  --camera-preview --clip-dir '你的新预览目录'
```

Do not run the full song every time. Camera review should at least check:

- The first and last frames of every segment and 2–4 frames before and after each transition, confirming that no head is cropped and the camera never enters a character;
- Front-facing views of the formation from 1:53 to the end, confirming that the three are no longer "standing apart";
- The opening, the 30-second jump, ensemble-dance follow shots, stage wide shots, the two lead-dancer close-ups, and the curtain call;
- Reproject camera bounds onto the skeleton (`boxes` in `spatial_review.py`) to verify that non-ensemble shots do not crop key joints, but ultimately give priority to whether the shot looks more like a choreographed performance at normal speed;
- 15 fps or 30 fps previews are for composition only and do not replace continuous review at 60 fps.

## 8. Vertical Camera

9:16 does not directly crop the composition of the 17-segment plan. Building on the main camera's eye point and direction, `portrait_camera.py` constrains either the three-person group or a solo subject within a safe frame, recomputes the 1080×1920 projection matrix, and writes `portrait.npz`. Its cut points are arranged separately for the second chorus, covering 8,073–11,115; see manual 10 for details.
