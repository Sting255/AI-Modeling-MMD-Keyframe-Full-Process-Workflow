# 60 fps Skeletal Retargeting and Motion Acceptance

## 1. Inputs and Outputs

| Item | Location/Field |
|---|---|
| Input observations | `制作\动作\原片多源动捕\observations60.npz`, `dense70.npz`, `flow60.npz`, identity tracks |
| Target skeleton | `制作\动作\dance_rig.json`, three rest characters and standard bones in `制作\复梦天使_舞台.blend` |
| Timeline | Source indices 0–11445 → Blender frames 1–11446, all at 60 fps |
| Motion output | `制作\原生60帧\全曲\motion.npz` (test version at `试拍\motion.npz`) |
| Acceptance | `制作\原生60帧\全曲\骨骼验收.json` |
| Target project | `制作\原生60帧\全曲\stage.blend` |

`motion.npz` fields include `frame`, `valid`, per-character `<person>/root/p` and bone quaternions `<person>/<bone>/q`, plus `camera`, `tilt`, `scale`, and `focal`. Current motion has 56 bones per character plus root displacement; each of the three characters has its own rest-scale calibration.

## 2. Target Skeleton Calibration (Required When Changing Characters)

Character/camera calibration in `native_source.py` determines retargeting accuracy. Measure each character separately:

- rest pose, height proportions, pelvis/leg length/arm length, shoulder width, and toe-to-heel distance;
- parent-child bone axes, local rotation signs, quaternion convention; MMD half-angle coordinate system vs. Blender matrix conversion;
- whether auxiliary twist bones (wrist twist, hand twist, shoulder, etc.) duplicate driving with the standard arm bones;
- skirt/bust/hair-bundle bones and skinning weights; additional WebM physics must not overwrite the pose early;
- run unit test poses for knee bend, arm raise, wrist twist, head turn, and body turn to ensure no joint flips.

Do not reuse another character's scale/bone names directly. The three models differ in clothing, bust-bone weights, and facial shape keys.

## 3. Layered Motion Solving

### 3.1 Camera/Root and Torso

`native_source.py` reads source 2D points and 3D candidates to establish camera, pseudo-depth, and scale. Continuous pose constraints are applied to visible source points; missing sections transition from adjacent valid sections; root displacement and pelvis preserve a low center of mass and weight shifts. The all-black tail frames at the end of the song are extended from the last valid pose.

### 3.2 Feet and Pelvis: `native_legs.py`

1. Distinguish support from lift based on sole contour, heel/ball/full foot, inter-frame displacement, and `foot_rise_px`;
2. Build targets for weight-bearing feet and solve horizontal root displacement, hip, and knee; distribute the remainder between pelvis and knee rather than only sliding the foot;
3. Use knee bend direction and leg-length limits to prevent inversion or teleportation; a 5-frame rolling minimum envelope and low-pass transitions reduce a single frame where the foot gets "pinned elsewhere";
4. `_flight` lets both feet leave the ground during flight and return along the pelvis trajectory, instead of forcing every aerial pose onto a locked foot;
5. Restore support after landing and let knee flexion absorb the impact.

Foot jitter often comes from takeoff/landing detection flicker. Judge over a continuous window, not by single-frame foot height.

### 3.3 Arms and Hand Shapes: `native_hands.py`

- Solve elbows and wrists from 2D evidence, depth, joint range of motion, and local direction.
- When fingers are visible, fit them in the palm's local coordinate system; bridge/hold missing phalanges from adjacent frames rather than inventing finger motion behind the back or inside the palm.
- Enforce hand/finger-root contact in world space: hand-holding, finger-heart, arm embraces, and crossing use shared contact points, coordinating both upper arms/forearms while maintaining bone length and temporal continuity.
- When palm intersection is significant, corrections must not push the other hand or sleeve panels into the body.

### 3.4 Full-Song Continuity and Occlusion

Solve sequentially at 60 fps rather than stitching independently solved segments. Keep quaternions in the same hemisphere (avoiding sign flips between `q` and `-q`); output `valid` flags which frames have measurement support, and subsequent corrections stay within their corresponding layers.

## 4. Build Commands and Dependencies

In `D:\MMD` PowerShell:

```powershell
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$py = '.\.renderenv\Scripts\python.exe'
$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'

# 1) 全曲求解，默认移动到全曲目录并写 motion.npz
& $py -B 制作工具\native_motion.py --full

# 2) 全曲动作独立核验，写 全曲\骨骼验收.json
& $py -B 制作工具\native_metrics.py --full

# 3) 将 motion.npz 套到目标角色，写 stage.blend
& $bt -b --python-exit-code 1 -P 制作工具\native_stage.py -- --full

# 4) 烘焙三级物理，写 physics.blend 和 physics.json
& $bt -b --python-exit-code 1 -P 制作工具\native_physics.py
```

`native_motion.py --full` has no separate `--work-dir` argument; output location is defined in the input/output path conventions. Back up the old `全曲` `motion.npz` before running, or copy the entire environment for experiments. `native_metrics.py --full --work-dir <目录>` can write acceptance JSON to a new work directory without overwriting the source (that directory must contain `motion.npz`). `native_stage.py` supports `-- --full --work-dir ...`. `native_physics.py` supports `-- --work-dir ...` and reads `stage.blend` from that directory by default; it also requires local Visual Studio 2022 C++ build tools to compile `dance_physics.cpp`. Without the toolchain, copy the old `physics.blend`/JSON rather than pretending to rebake.

## 5. Metrics Reported by `native_metrics.py`

`骨骼验收.json` maps 0-based source frames to internal arrays; some diagnostic reports also use 0-based frames, while meshes/final videos use 1-based frames. Check the filename description when reading tables.

| Metric | What It Checks | How to Use It |
|---|---|---|
| Local rotation angle/angular acceleration | Whether adjacent frames reverse abruptly, whether wrists etc. flip suddenly | Check spike frames and ±5–15 frames of source footage/pose |
| Joint position second difference | Whether it twitches while standing still | Static segments such as the opening 3.4 s; displacement in mm, larger frame-to-frame difference is more sensitive |
| Foot contact | `foot rise`, sole height, ground foot locking | Check landings, toe pivots, and weight shifts; foot height alone cannot prove all sliding |
| Ground-contact sliding | Peak horizontal slip of the supporting foot in world/ground coordinates and number of adjacent pairs exceeding 3 mm | Examine both peak and hit count; return to the same criterion after changes |
| Reprojection error | Difference between 3D skeleton joints projected back to source pixels | Measures "consistency with the original image", not direct ground-truth accuracy; occlusion error can be large |
| Hand-holding/two-person relation | Middle-finger-root or agreed-point spacing, contact error | Evaluate at millimeter scale; shoulders on either side must not be pulled upward |
| Cross-character sampling-sphere overlap | Approximate volumetric collision candidate | Recheck when the threshold exceeds about 30 mm; simplified spheres are not actual mesh penetration |

The project's final review records can serve as scale references:

- Still segment: the opening 3.4 s second difference is around 0.12 mm magnitude, with no local angular spikes detected under the project's rules.
- The full-song foot-slip peak decreased from 12.97 to around 8.58 mm/frame; about 878 adjacent samples still exceed 3 mm in total, so do not claim there is no foot sliding.
- Finale hand-holding error peaks at about 5.87–5.97 mm; this is a constrained solution, not a physical handshake.
- Missing observations remain in the source occlusion around 115.9 s; for 4757 frames the left-ankle reprojection is near 178 px—this is a source-occlusion/inference limitation that the report must state.

## 6. Reusable Key-Motion Samples

Whenever body constraints change, sample at least the following continuous ranges with a fixed camera exposing the whole body, turning off hair, cloth hem, and camera cuts first:

| Source interval (approx.) | What to Watch |
|---|---|
| 0–5 s | From standing still to getting up: standing frames must not twitch |
| 32–37 s | Landing while holding hands: weight-bearing foot stays planted, shoulders are not pulled up, knee/hip absorb the impact |
| 87–90 s | Consecutive lateral jumps: two push-offs, flight, landing separation, and center of mass follows |
| 115–118 s | Recovery from two-person occlusion: identity and orientation, elbows and knees do not flip |
| 124–131 s | Turn and step change: order of pelvis/waist/chest/head/hands and heel lift |
| Around 174.5 s | Small jump, landing, and subsequent two-hand motion |

## 7. Modification Strategy and Rollback

- Fix source observations/weights before solving; do not flatten twitching with a broad full-song low-pass filter, which destroys accents, drum hits, and bounce.
- Limit and smooth only locally, recording the maximum correction; if a frame jumps violently, check for a single-frame model dropout, wrong identity, or sole-support error.
- Do not give strong weights to occluded parts; keeping the original animation is better than wrong correction.
- Attention when reviewing tracks: source footage and inputs validate realism, while model metrics locate anomalies; one cannot replace the other.
- Half-speed/frame-by-frame comparison against the source at matching positions detects sudden twitching better than isolated same-frame comparisons.

## 8. Quality Gates

A candidate motion should pass:

1. `native_metrics` is complete and readable, all outputs are finite, and coverage matches the correct 11,446 frames.
2. Frame-by-frame inspection of key frames shows no obvious head/shoulder/wrist/knee teleporting or flipping; identity is consistent during occlusion recovery.
3. Foot events are plausible: push-off, flight, and landing do not "teleport the feet into place"; foot sliding does not worsen; all changes have before/after comparisons.
4. Hand-holding, finger-heart, and other contacts do not stretch arms or suddenly clap hands around contact.
5. Fixed camera passes first, then move to physics and the new camera; recheck key moments after the new camera changes occlusion.
6. After changes, document metrics, source frames, model frames, and actual visual perception; do not end with "it looks okay".
