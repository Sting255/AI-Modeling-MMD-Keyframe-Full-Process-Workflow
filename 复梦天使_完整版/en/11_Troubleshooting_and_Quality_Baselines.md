# Troubleshooting and Quality Baselines

## 1. Incident and Feedback Log

| Symptom | Location | Root cause | Resolution/Validation | Residual |
|---|---|---|---|---|
| Rigid character that twitches when it stops | Old 30 fps curves, feet/pelvis, and occlusion | Source clip is actually 60 fps; old interpolation and occlusion patches were stacked | Rebuilt 60 fps solve; second-order differences, rotation angles, and normal-speed viewing | Automated metrics cannot assess all aspects of naturalness |
| Unnatural jump at 30 seconds | Video/skeleton | Foot-support and airborne curves; inspecting only the upper body misses them | `native_legs` support/airborne/landing, with segmented half-speed rewatch | Some individual errors remain in occluded foot inversion and gait |
| Mesh clipping | Per-layer mesh and clothing | Independent extrapolation of multiple layers caused self-intersections and sleeve-arm pinching | Three trial rounds: chest-shoulder inertia, shared front-waist displacement, circumferential coupling, and cuff refitting | Residual issues remain; zero clipping cannot be promised |
| Chest has no bones | Model bones/weights and motion | Chest bones/weights do exist, but the amplitude is low or the chest is treated as static | Added delayed and clamped inertia to the existing bone | Weight differences across models; not universal |
| At 1:53 the three performers stand apart | Spatial camera | Side viewing angle stretched their front-to-back blocking into large separations; screenshot close to 1:53.67 | Front-view lock from 1:49–2:01; grab frames from this segment | Front/back occlusion on stage must still be expected |
| Background screen flicker at 2:43 | Background/light points/layer overlap | Dense points/temporal flicker, coplanar stacked layers, or camera motion | Simplified background, material separation, dedicated layer staggering, `spatial_review` | 178 windows have no valid samples; not every pixel was checked exhaustively |
| Dark band/mirror streaks near the floor | Curtain vertices and reflections | Curtain extended below z<0 and overlapped the floor/reflections | Uniform clamping with `--trim-curtain`, re-grabbed points including 10,759/10,333 | Remeasure after any stage change |
| Cameras worse than no cameras, erratic cuts | Camera sequence | Old 28 segments forced cuts to the beat without effective motion | Rebuilt 17 spatial-camera segments from the reference VMD | License restrictions on camera data |
| Local machine too slow, CPU/GPU imbalance | Local resources/scheduling | Small GPU workload, plus synchronization/memory/process limits; adding threads alone does not saturate hardware | Server llvmpipe on 32 cores, pinned to physical cores | Server performance is not a substitute benchmark for the local GPU |
| HJT sample shows black blocks and a harsh face | Blender 5.3.1 + HJT 1.0.0 | Current model lacks HJT data/vertex colors/material JSON and cannot be applied automatically | Isolated test; final version uses custom cel-shaded partitions | HJT not integrated into the official pipeline |
| Audio correlation measured at 0.947 | Vertical trial | Resampling to 16 kHz reduced the frequency band/filtering and lowered correlation; it was not misalignment | 48k comparison at lag 0 gave 0.999969 | Validation must use consistent formats |
| PowerShell command errors/escaping | Command-line transfer | CRLF, quotes, Chinese text, and `$` expanded through multiple layers | heredoc + `tr -d '\r'`; complex scripts transferred as files/base64 | Do not mix unverified ad hoc string concatenation |
| .csv/time off by one frame | Documentation/model | Original clip is 0-based and Blender is 1-based, giving two numbering systems | Document the convention across the pipeline; zero-based reports and consistent frame numbers | Confirm the frame basis before reading reports |

## 2. Troubleshooting Principles: Attribution Instead of Blind Fixing

1. **Separate the layers first**: original clip/observation/head solution/target skinning/offline physics/render geometry correction/camera/material/muxing—confirm which layer contains the anomaly. Looking directly at clothing clipping in a bare `.blend` cannot determine what the final video with `concert.py --audit` enabled looks like.
2. **Keep variables fixed**: only comparisons using the same frame, same camera, same resolution, same frame rate, and same inspection code count as controlled comparisons.
3. **Inspect a time window**: do not look at only one frame for an anomaly; take the 5–15 frames before and after, at both normal and half speed. Sudden twitching often has a precursor or recovers one frame later.
4. **Find the source first**: check the evidence before assuming the chest has no bones and blindly adding bones; for background flicker, decompose light points/layer stacking/camera/reflection first, since adding blur or post-processing can smear and damage the picture.
5. **Test small before scaling up**: 4–20 frames → representative segments (at least several motion classes) → 480-frame short trial → full song; record elapsed time/memory/failures each time.
6. **Preserve evidence**: keep raw and low-/high-density versions separate; retain original tables and comparison images/failure reports, and state clearly in final documentation what was not validated.

## 3. Quantitative Acceptance Baselines

### 3.1 Motion

| Check item | Value/rule | Source/notes |
|---|---|---|
| Frame rate/length | 60 fps, 11,446 frames; trial render of 5 segments totaling 1,380 frames | Native pipeline |
| Second-order difference of stationary motion | Peak magnitude on the order of approximately 0.116–0.128 mm; this criterion passes | Only measured on a representative 3.4 s segment at the start |
| Local rotation-angle spikes | Frames detected after correction under the project rules: none | Not an overall naturalness score |
| Ground-contact sliding | Initially 78.87 → approximately 8.58 mm/frame peak after the fix; approximately 878 cumulative adjacent cases exceed 3 mm | “Completely no foot sliding” does not hold |
| Hand-holding distance | Middle-finger root peak approximately 5.87–5.97 mm in the curtain call | Inference/constraint error, not a real physical measurement |
| Reprojection occlusion | Special case: left ankle at frame 4757 of the original is approximately 178 px | Caused by occlusion; recorded faithfully |

### 3.2 Cloth/Physics

| Criterion | Input/output |
|---|---|
| Trial baseline | Same 480 frames across four fixed segments; data for all three passes are in `网格对比.json`/`两轮试算.json` |
| Final full song | `全曲网格.csv`, 34,338 records; self-intersections 306,735→34,325, leg 140→53, inner 48,088→5,703, sleeve-arm 793,865→161,872 |
| Newly introduced categories | Paired palms 0→14 pairs, concentrated at frame 8,761; acceptable in local close-ups, but not equal to 0 |
| Validity checks | New fixes must not increase preset old categories, keep stretch exceedances ≤ baseline, produce no NaN/Inf, and include continuous clamping |
| Pass threshold | Numerical results, same-frame images, and normal-speed visual impression all pass; record residual issues in the final-video notes |

### 3.3 Image Quality

- Final output is 1920×1080/60, BT709/yuv420p; server internal sampling is 2880×1620 with 4×MSAA. Vertical 1080×1920/60 must be validated separately.
- Whole-frame flicker from `inspect_video` is empty; first and last frames of each segment are normal.
- Local background `spatial_review` must locate peaks, inspect frames, and check cuts/character exclusions; do not report only “no flicker in the full video.”
- Final manual labels: `主片抽帧.jpg`, `局部抽查.jpg`, `验收抽帧.jpg`, `竖屏抽帧.jpg`.

### 3.4 Audio

- The three versions have the same decoded PCM SHA;
- Minimum correlation with the master is 0.99695 (across 19 segments);
- Separate vertical check: 48 kHz first 6 s correlation 0.999969 at lag 0;
- Note AAC delay padding (the main video has approximately 832 samples of tail padding; use the actual decoded report), and samples and mono/stereo formats cannot be compared interchangeably.

### 3.5 Delivery

- No truncation; per-segment and all three full-video ffmpeg complete decodes exit with status 0;
- Check file sizes and hashes, delivery notes, and attachments;
- Output uses `.mp4 +faststart`, with filenames matching this final document;
- Before releasing publicly, recheck release materials against attribution and non-commercial terms.

## 4. Interpreting Local Boundaries

- **A low intersection-pair count means very few visible cases**: that definitely does not mean no clipping, especially on headwear, the back, internal clothing layers, and extremely brief flicker frames. A report may state a “percentage reduction” but cannot claim “completely no clipping.”
- **Static maximum frame**: tuning parameters only on the worst frame easily overfits; inspect periodic swings and frame-to-frame changes in the corrections as well.
- **Accurate projection does not mean true 3D**: in a fixed-camera scene, front/back depth ambiguity, left/right leg occlusion, and finger bending can all appear “approximately correct in projection.”
- **High overall correlation does not mean accurate lip-sync**: audio-track correlation measures signal alignment; vowels and mouth shapes are a separate layer of automated fitting.
- **More rendered versions does not mean higher quality**: frequent camera cuts ≠ visual rhythm; more expressions ≠ appropriate emotion.
- **Server speed does not replace human review**: full CPU utilization and high frame output are only performance metrics; the actual frame, background, and motion must be inspected in the final output.
