# Cloth Physics and Three Rounds of Enhancement

## 1. Do Not Confuse the Physics Layer with the Geometry-Correction Layer

Two related but independent mechanisms exist in the project:

1. **Secondary dynamics baked onto bones**: `native_physics.py` writes optional keyframes for hair, skirt hem, tails, and ornament chains in `stage.blend`, and saves `physics.blend`. Parameters and result units are in `physics.json`. Offline solving happens after the motion; once written into bones, any tool that correctly loads that `.blend` can see them.
2. **Render-time geometry post-processing**: `native_cloth.py` acts as the `Corrector` customized in `concert.py`, locking each frame's actual evaluated mesh before BVH penetration correction and self-collision cleanup. It does not change the project file and only takes effect in the `concert.py` render path. Opening the Blender viewport, using default Eevee/Cycles, or omitting flags will not show this layer.

Therefore, to judge "whether physics exists" or "whether it is fixed", first ask which project, renderer, flags, and `.csv` you are looking at.

## 2. Programs Used by the Baking Layer

- `native_physics.py`: reads 60 fps `stage.blend`, verifies three animated armatures containing `頭` bones, preheats 60 frames and extends by a 12-frame tail buffer, then crops back to the original FPS and frame range and writes `physics.blend` and a report.
- `dance_physics.py` / `dance_physics.cpp`: classifies hair bundles, ornament chains, skirt hem, tails, etc.; solves by bone-chain length, stiffness, damping, wind/gravity, collision capsules, or constraints. The C++ shared library/executable is compiled with MSVC in a temporary directory and the intermediate directory is removed after running. `dance_physics._kind` distinguishes soft, trim, fringe, pendant, tail, skirt, and other categories.
- `cloth_v3.py`, `cloth_v10.py`, `cloth_v11.py`, `cloth_v15.py`, `cloth_v16.py`, `cloth_v17.py`: progressively add skirt-hem constraints, cuffs, hair bundles/tail ornaments, static side collisions, and contact candidates; they form the historical foundation of native cloth correction. At runtime, `native_cloth.py` imports the corresponding versions, so copying `native_cloth.py` alone is insufficient.
- `native_cloth.py`: defines the final `Corrector`, inheriting `cloth_v17.Corrector`, including adult-shape/clothing material groups, body protection, cuff contact with hand/forearm/other sleeve, skirt stability, and inner-layer non-penetration logic.
- `native_cloth_check.py`: independent verification program. It constructs a `Probe` covering `Corrector` stages such as `finish_hem`, captures the actually submitted vertices and normals, and outputs per-character, per-frame intersecting-pair counts; it is used for before/after comparison rather than to generate images.

### Meaning of Geometry Groups

`frame, actor, leg, lower, inner, self_pairs, palms, L_hand, L_arm, L_cross, R_hand, R_arm, R_cross, sleeves, hem_peak_excess, left_peak_excess, right_peak_excess`

- `leg`: intersecting triangle-pair count between skirt hem and the full lower-body region; `lower` is the subset in the lower area;
- `inner`: intersection between skirt hem and inner clothing;
- `self_pairs`: self-intersections between non-adjacent skirt panels;
- `palms`: intersection between left and right palms;
- `L_arm`/`R_arm`: intersection between the same-side cuff/sleeve panel and forearm; `L_hand`/`R_hand`: intersection with the same-side palm; `L_cross`/`R_cross`: intersection with the opposite hand; `sleeves`: mutual sleeve intersection;
- `*_peak_excess`: stretch excess beyond the allowed edge length; a smaller value means a tighter constraint.

Intersecting triangle-pair counts are not "visible penetration pixels" or "affected frames". One sandwiched region with BVH can produce many triangle pairs, and internal faces may be hidden by clothing.

## 3. Round 1: Inertia of Chest, Shoulders, and Pelvis

`soft_trial.py` and later `drape_trial.py` layer adjustable secondary effects onto `Corrector`:

### 3.1 Secondary Motion of Chest and Pelvis

`soft_trial.response(points, frequency, damping, bound)` applies delay, acceleration drive, double integration, and `tanh` limiting to existing motion trajectories:

- Chest `胸.L`, `胸.R`: about 4.1 Hz, damping 0.57, world displacement bound about 0.012 (project units/scale), multiplied by the project's axis weights and transformed back to parent/local bone.
- The pelvis drives the skirt center of mass with lower frequency and slower response: about 3.2 Hz, damping 0.62, bound 0.017.
- The key is not "adding another layer of shaking", but letting the chest, shoulders, and skirt hem have slight lag and rebound when direction changes, stepping stops, or jumps occur; it must not overpower the source accents and center of mass.

### 3.2 Limited Upper-Body Blending

`drape_trial.damp_upper` performs layered delayed blending on the quaternion curves of `上半身1`, `上半身2`, `肩.L`, `肩.R` (about 5 layers with weights 0.38/0.29/0.19/0.10/0.04), with angular limiting to prevent facial features/head and shoulders from being pulled together askew. Shoulders about 7 mrad, upper-body trunk about 3.5 mrad; curves remain unit quaternions and are written back to the original motion.

### 3.3 Base Render-Time Correction

`native_cloth.py` first chooses the more inward stable solution for the skirt hem to avoid pushing inner and outer panels outward together; performs local radial correction at the waist and skirt-to-leg contacts; checks cuffs against hands, same-side, and opposite-side; accepts only when the peak does not worsen or improves. Round 1's 480-frame result was effective for these "single-layer push/pull" cases, but insufficient for overall folds.

## 4. Round 2: From Per-Panel Extrapolation to Shared Front-Waist Displacement

### 4.1 Why Round 1 Self-Intersections Increased Instead of Decreasing

One key counterexample: at frame 1800, skirt self-intersections were 0 before applying the process and became about 59 intersecting pairs after per-layer outward correction. Reasons include:

- At the front waist there are sash/inner skirt/outer-layer materials that push outward separately and press into one another inside fold crevices;
- The correction only checked body penetration and did not preserve relative positions between layers;
- When local stiffness of wrinkles was insufficient, over-pushing and pulling occurred.

### 4.2 New Approach

`drape_trial.Drape(Trial)` adds the following on top of `native_cloth`:

- Definition of a front-waist fixed region: front-waist outer-layer points of interest use flexible weights;
- Bin samples at about 0.012 spacing and build smooth-kernel/scattering and aggregation matrices so multiple layers in the same region share a displacement field instead of moving independently;
- Try different lift/gap steps (about 0.002–0.016); accept only if skirt self-intersection decreases, other intersections do not increase, and stretch does not exceed the threshold;
- A circumferential discrete elastic ring with 16 control points: neighbor-point tension and damping limit the skirt from being pushed into sharp corners while retaining circumferential swing;
- Short-term lag on the upper body and shoulder-back buffering; state protection for cloth-contact candidates.

Round 2 also on 480 frames:

| Metric | Original | Round 1 | Round 2 |
|---|---:|---:|---:|
| `leg` | 70 | 26 | 25 |
| `inner` | 2,087 | 52 | 52 |
| `self_pairs` | 11,857 | 11,825 | 706 |
| `L_arm` | 30,278 | 28,288 | 28,256 |
| `R_arm` | 5,649 | 3,186 | 3,203 |
| `palms` | 0 | 0 | 0 |

The biggest gain was about a 94% reduction in skirt self-intersections, showing that finding the root cause of "inter-layer crowding" is more important than continuing to add outward force.

## 5. Round 3: Local Left-Sleeve Refit

The left sleeve has a baseline geometric conflict that cannot be solved by simple outward pushing. Round 3 adds `--refit-cuff`:

- In `Corrector.apply` of `drape_trial`, after the pelvis/shoulder/skirt and cuff steps, shorten the fitted-skirt character's left sleeve along the forearm axis by about 0.036 project units (~3.6 cm); longitudinal weights blend smoothly from shoulder side to wrist side;
- Accept only when limb boundaries, stretch peak, and hand/other-sleeve intersections do not increase, avoiding gaps or holes;
- Weights and objects are fixed via `self.cuffs[0]` and `self.cuff_rest[0]`, targeting the current model; not guaranteed to work directly after changing costumes;
- The effect targets only the left sleeve; the right sleeve and forearm remain a residual noted later.

## 6. Three-Round Results and Final Full Song

All rounds sampled the same frames (around 17, 29, 64, and 79 seconds, 120 frames per segment, 480 frames total). The final full song additionally uses 34,338 per-character-frame mesh records (11,446 frames × 3):

| Full-song metric | Original deliverable | Round 3 final | Change |
|---|---:|---:|---:|
| Skirt self-intersections | 306,735 | 34,325 | −88.8% |
| Skirt vs. legs | 140 | 53 | −62.1% |
| Cloth vs. inner layer | 48,088 | 5,703 | −88.1% |
| Cuff vs. forearm total | 793,865 | 161,872 | −79.6% |
| Between palms | 0 | 14 | +14 pairs |

`lower` remains 0 in this final batch of metrics; full-song `L_arm` is about 90,202 and `R_arm` about 71,670, so right-sleeve improvement is limited. The 14 new pairs at frame 8,761 when fingertips close were enlarged and checked across 5 frames before and after; no obvious penetration was visible, so they were retained and disclosed in the report. High local self-intersection values are still concentrated around frame 7,581.

## 7. How to Reproduce Experiments

### 7.1 Enable Final Physics Flags

`concert.py` and these dependencies must be included together:

```text
native_cloth.py  cloth_v3.py  cloth_v10.py  cloth_v11.py
cloth_v15.py  cloth_v16.py  cloth_v17.py
soft_trial.py  drape_trial.py  final_look.py  dance_physics.py
```

Final server `launch` arguments:

```bash
--egl --cpu-encode --toon --final --trim-curtain \
--drape-trial --refit-cuff --ss --audit --movie "$2" "$3" --clip-dir "$PWD/render"
```

`--drape-trial` makes `concert.py` import `drape_trial`; `--refit-cuff` triggers the left-sleeve refit; `--audit` writes CSV. Opening `physics.blend` in ordinary Blender alone will not show these effects.

### 7.2 Four Trial Segments

Recommended fixed representative windows (1-based final-video frames): four 120-frame groups such as 1021–1040, 1041–1060..., or reuse the manifests of `angel_soft1217`, `angel_drape1217`, and `angel_cuff1217`. They cover:

- close-up chest/shoulders and hand-holding;
- 30 s takeoff and landing;
- around 1:04 close-up turn/skirt hem;
- around 1:19 skirt-hem motion and legs.

Run the same 480 frames in every round; do not switch samples to hide the original problems. Output checks:

1. per-segment frame-by-frame decoded count and CSV three-character records for every frame;
2. compare with the original version at the same frames for each total count, affected frame count, and maximum;
3. view all three side-by-side at normal speed and enlarged at half speed;
4. crop worst frames at cuffs, front-waist skirt panels, and palms; confirm and record whether there are internal-mesh false positives;
5. keep failed-round JSON/images, not only the winning round.

## 8. Limitations and Extension Suggestions

- This is a hybrid of "secondary bone dynamics + continuous geometry/collision constraints", not full per-vertex continuum cloth, and contains no real fabric bending parameters, wind field, anisotropy, etc.
- Elongation/contraction has bounds, and `hem_peak_excess` retains small residuals; fixed step size and minimum gap reduce but do not completely eliminate internal face contact.
- Checks cover only specified clothing combinations, body, and built-in regions; there is no exhaustive all-triangle coverage across arbitrary characters' clothing, hair strands, and tail ornaments.
- Future more-realistic cloth should use an independent experimental area with PBD/XPBD/physics engines, etc., keeping the current round 3 as the baseline; acceptance should use the same frames, peaks, continuous-frame correction changes, stretch, and normal-speed perception. Do not edit `native_cloth.py` directly in an official job.
