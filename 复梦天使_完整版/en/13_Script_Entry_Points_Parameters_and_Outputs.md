# Script Entry Points, Parameters, and Outputs

The **original locations** of all self-developed scripts remain under `D:\MMD\制作工具` (plus a small number of auxiliary files from `pose\` and production subdirectories). Filename capitalization and spelling follow what is actually on disk. **Workflow archive copies** are under `程序与脚本\`:

| Archive directory | Contents | Relevant section/workflow |
|---|---|---|
| `程序与脚本\01_采集与源观测` | 18 collection, beat, and observation-fusion scripts | Section 1 / G0 |
| `程序与脚本\02_动作重定向` | 37 scripts for 60 fps solving, limbs, metrics, and jump checks | Section 2 / G1 |
| `程序与脚本\03_物理布料与衣物` | 23 scripts for physics baking, cloth inheritance chains, enhancements, and comparisons | Section 3 / G2/G6 |
| `程序与脚本\04_镜头表情与渲染` | 27 scripts for camera movement, facial expression, lip sync, shading, server export, and background review | Section 4 / G3/G8 |
| `程序与脚本\05_合成验收与竖屏` | 18 scripts for compositing the three versions, video checks, and portrait delivery | Section 5 / G7/G9 |
| `程序与脚本\06_历史试验与诊断` | 46 files, including `diag*`, temporal checks, and old launcher copies | Section 6 / traceability |
| `程序与脚本\07_服务器脚本` | The **actual final server versions**: two snapshots, each containing `launch` and 15 `tools` files, plus `mmd-render` | Sections 4/5 and `08_服务器计算与运维.md` |
| `程序与脚本\08_环境版本与重建说明` | Software environment version pinning and rebuild steps (names/versions only, no software binaries) | `12_工具软件程序全清单.md` |

Per-file origin, purpose, archive path, byte count, and SHA-256 are recorded in `程序与脚本\02_分类索引\脚本与阶段对应表.csv`; the complete navigation is in [Program and Script Master Index](../程序与脚本/00_必读_程序脚本对应总索引.md). Script names in this document are written using the original `制作工具` filenames by default. Files that collide by name in the archive are distinguished by hash suffixes (for example, two `check.py` files become `check__b613a3.py` and `check__5a72ef.py`), without changing the contents. The workflow package contains **only self-developed scripts and explanatory documents**. Blender, FFmpeg, Python environments, plugin installers, and model weights are not packaged; names and versions are in `12_工具软件程序全清单.md`.

Treat the current official pipeline and historical experiments separately.

## 1. Data Collection and Source Observations

| Script | Inputs | Outputs | Notes |
|---|---|---|---|
| `prepare_motion_sources.py` | `pose`, `制作\动作\dance_tracks.npz`, historical rtmpose, etc. | `原片多源动捕\observations60.npz`, etc. | Integrates multiple sources, filters, and writes statistics; rerunning overwrites |
| `capture_extra.py` | Source video, existing pose/tracking | Supplement RTMPose, RTMW, and other observations | Historical collection with local `.renderenv` |
| `capture_landmarks.py [--hands]` | Source-video clips | Local MediaPipe Pose/Hand data | `pose\.motionenv` |
| `capture_dense3d.py` | Source-video clips, FlowHMR | SAM3D Body/MHR70 candidates | FlowHMR GPU runtime; SEGMENTS is defined in the script |
| `capture_flow.py` | Source video and joint candidates | Sparse bidirectional optical flow | `.renderenv` |
| `capture_hands.py`, `capture_mhr.py`, `capture_rtm.py`, `extract_flowhmr.py`, `download_flowhmr.py`, `fetch_runtime.py` | Corresponding sources/downloads/existing weights | Historical collection, extraction, and reconstruction tools | Read the source code when rebuilding the environment; do not run these mixed with final retargeting |

## 2. Native 60 fps Motion Project

| Script | Parameters/defaults | Key input → output |
|---|---|---|
| `native_motion.py` | No arguments = five-segment trial; `--full` = full song | Multi-source observations, camera/bone lengths, beats → `试拍/全曲 motion.npz` (fields `/root/p`, `/q`, `valid`); the full song writes 11,446 frames |
| `native_source.py` | Imported module, not a CLI | Reads observations, calibrates camera and scale, reconstructs points/geometry |
| `native_legs.py` | Imported module | Follows the pelvis, weight-bearing foot, flight, and knee-flexion trajectories |
| `native_hands.py` | Imported module | Visual hand-shape evidence under occlusion and local direction fitting |
| `native_metrics.py` | `--full` for the full song; trial clips by default; `--work-dir` specifies the directory | `motion.npz` → `骨骼验收.json`; standalone acceptance check, no rendering |
| `native_stage.py` | Blender background `... -P ... -- --full [--work-dir]` | `motion.npz` → `stage.blend`, including character scale/root/curves/camera |
| `native_physics.py` | Blender background `-P`; `--work-dir` can be supplied | `stage.blend` → `physics.blend`, `physics.json`; C++ compilation requires VS C++ Build Tools |
| `native_camera.py` | Original motion path / generates old fixed previews | Prototype and fixed-camera design | Historical, not the current spatial camera |
| `native_delivery.py` | `--workers` defaults to 2; `--work-dir`, `--scene`, `--render-only`, `--final`, `--trim-curtain` | Early final delivery: local Blender rendering → mux master → checks | Retains the fixed-camera native baseline; does not recognize the third-round `--drape-trial/--refit-cuff` |
| `native_review.py` | `--full` checks only the full-song final video; `--input` specifies a trial clip | Video thumbnail contact sheets, flash-frame checks, timestamps, and trial stitching/inspection | Generic video QC functions are used by `final_mux` |

## 3. Baked, Render-Time Cloth/Physics, and Trials

| Script | Purpose |
|---|---|
| `dance_physics.py` / `dance_physics.cpp` | C++ bone-chain dynamics solver: reads bone chains, classifies them, applies springs/constraints/collisions, and writes results back; compiled and invoked by `native_physics`; functions include `_selection/_rig/_simulate/_write`, etc. |
| `cloth_v3.py` | Earliest foundation for cloth geometry correction: selects garment panels/body subsets, panel edge lengths, cuff/hem relaxation, and normal output; the root of the inheritance chain |
| `cloth_v10.py` | Later extension for hems, hair bundles, tail-piece articulation, wind feel, etc. (historical dependency) |
| `cloth_v11.py` | `groups()` separates left/right sleeves/hands by material slot; foundation for panel edges and wrist fitting |
| `cloth_v15.py` | Iterations on hem direction, cuffs, etc.; `native_cloth`'s inheritance path passes through it |
| `cloth_v16.py` | Intermediate version with `SelfContact` and other self-collision handling |
| `cloth_v17.py` | More complete self-collision, cuff/forearm/hand, and hem stacking handling; the direct parent class inherited by `native_cloth` |
| `native_cloth.py` | `Corrector` for post-processing during main rendering; provides `peak_excess`, cuff/torso/overlap corrections; loaded while rendering |
| `native_cloth_check.py` | `Probe`, a per-frame mesh-audit tool; supports `--merge`, default key frames, or a command-line frame list; outputs CSV and a summary without writing to the project |
| `soft_trial.py` | First-round chest/pelvis inertia formulas and base correction subclasses; still inherited by `drape_trial` |
| `drape_trial.py` | Subsequent official enhancement subclass: shoulder/back falloff blend, shared front-waist cloth layer, 16-point circumferential coupling, optional `--refit-cuff`; `install(concert)` calls `native_cloth` and bakes drift/band |
| `soft_compare.py` | First-round physics trial compared side by side with the old delivery, mesh summary table, and fast preview encoding | Used for same-frame comparison over 480 frames; hard-coded original directory paths must be changed for a new task |
| `drape_review.py` | Data comparison for rounds 2/3 trials, seam residuals, half-speed review, and cuff heatmaps | Uses fixed directories such as `previous=angel_soft1217`; change paths for a new experiment |
| `cuff_trial.py` | Cuff-related script bundled in the final server main/portrait `tools` (1,592 B) | This file is not in the local 169-file list; exact copies exist only under `程序与脚本\07_服务器脚本\tools\...` |

### Key Flags

| Flag | Owner | Meaning |
|---|---|---|
| `--drape-trial` | `concert.py` | Enables the latter two rounds of physics/cloth enhancement (the model is freely named) |
| `--refit-cuff` | Install marker for `drape_trial.py` | Shortens the fitted-dress character's left cuff by about 3.6 cm along the forearm; requires `--drape-trial` |
| `--trim-curtain` | `concert.py` | Clamps curtain material vertices to z≥0; prevents floor dark bands/mirror overlap |
| `--portrait` | `concert.py` | Reads `portrait.npz` in the task root, 1080×1920; drives projection/eye point |
| `--audit` | `concert.py` | Writes three per-character mesh CSVs with the same prefix; costly, though formal acceptance relies on it |

## 4. Shading, Camera, Face, and Image Quality

| Script | Input → output/role | Status |
|---|---|---|
| `concert.py` | `.blend`, assets/`materials.json` → single frames, segmented MP4, CSV; final mode uses the self-developed GL renderer | Current official main-render entry point |
| `final_look.py` | `material` categories, `stabilize` layered micro-offsets, `update_head` bone direction, `GAME` shading string, `DEFOCUS`, etc. | Current official materials/facial lighting |
| `server_bundle.py` | `.blend` and MMD materials/textures → standalone `concert.blend`, `assets/` (named by SHA), `materials.json` | Current official server export |
| `final_camera.py` | Reference animation, music beats → old `最终交付\镜头\camera.npz`, `镜头.blend` | Old 28 segments; historical only |
| `spatial_camera.py` | `camera.zip` VMD, `motion.npz`, beats → `空间运镜版\camera.npz`, `镜头表.csv` | Current 17 segments |
| `spatial_review.py` | Current camera, motion, main video → CSV of three-frame background-luminance rebounds; `review(source, output, stride)` | Current local flash check for the main video |
| `final_flicker.py` | Old camera/old video → local scan compensation | Specific to the old camera; not used for the current version |
| `final_face_audio.py` | Chinese master → UVR vocal stem `voice.wav` | Front end for expression/lip sync |
| `final_face.py` | `voice.wav`, syllables/vocal segments → `face.npz`; in Blender → `face.blend`, `验证.json` | Current latest expression version; confirm that the target project has been baked |
| `final_hjt_probe.py` | HJT portable environment, project | Checks plugin registration/nodes/tests | Evaluation only; not integrated |
| `native_camera.py`, `stage.py`, `lookdev.py`, `shots_v10.py`, `render_v8.py` | Old camera/stage/version 17 render checks | Historical; do not mistake these for the final entry point |

## 5. Compositing, Portrait, and Reporting Scripts

| Script | Parameters/inputs | Outputs |
|---|---|---|
| `final_mux.py` | `--work-dir <job>`, `--manifest <manifest.txt>`; optional `--verify`, `--test`, `--cpu` (original menu) | `<job>/交付/01..03.mp4`, 全曲网格.csv, 合成验收.json, 验收记录.md; requires `<job>/渲染` |
| `make_vertical_delivery.py` | Reads the fixed path `服务器渲染/angel_vertical_final1217/渲染` and the expected range in the same directory | `复梦天使_竖屏短视频.mp4`, and deletes temporary composited video/audio |
| `portrait_camera.py` | `python portrait_camera.py <输出npz>` | 9:16 full-song projection/eye points in `portrait.npz` |
| `spatial_review.py` | Current spatial final video | 亮度.csv |
| `native_review.py` | Imported library/auxiliary CLI | Video checks, playback/contact-sheet tools; common functions include `check_timing/inspect_video` |
| `drape_review.py` / `soft_compare.py` | Directories of two rounds of physics trials | Comparison MP4, JSON, local crops; change paths/frame lists for different sample clips |
| `final_mux.py`, various `*_check.py` | Corresponding reports are in 13/14 | Component acceptance or development diagnostics |

## 6. Historical/Deprecated/Diagnostic Scripts

These are readable and may be consulted, but must not be used directly in the current official pipeline:

- Old motion evolution and solver experiments: `dance.py`, `dance_v2.py` through `dance_v17.py`, `dance_solve.py`, `dance_track.py`, `dance_body_v2.py`, `arms_v12.py`, `hands_v13.py`, `face_v11.py`, `performance.py`, `performance_v2.py`, `music_v10.py`, `steps_check.py`, `jump_check.py`, `jump_review.py`, `temporal_check.py`.
- Old stage/rendering/shot scripts: `stage.py`, `lookdev.py`, `starlight.py`, `render_v8.py`, `shots.py`, `shots_v8.py`, `shots_v10.py`, `apply_vmd.py`, `final_camera.py`.
- Diagnostic and verification scripts: `check_stage.py`, `check_mirror.py`, `check_vmd_bones.py`, `cuff_check.py`, `cuff_fit.py`, `verify_v3.py`, `verify_reference.py`, `verify_clean_stage.py`, `verify_crossing_fix.py`, `verify_duplicate_fix.py`, `verify_memory_prune.py`, `verify_delivery_v10.py`, `joint_check_v9.py`, `limb_metrics.py`, `diag*.py`, `test_addons.py`, `inspect_scene.py`, `bench_detect.py`, `toon_material_report.py`, `check_masked.py`, `check_secondary.py`.
- Delivery helpers: `make_covers.py` and similar tools are not part of the numerical verification chain for the final picture.

Before modifying these scripts, search for their own path references, default `OUT/WORK`, and dependencies on intermediate products that have since been cleaned up. Retaining historical scripts does not mean they are safe to run unchanged.

## 7. Summary of Common Parameter Semantics

| Switch/method | Default or value | Caveat |
|---|---|---|
| `--full` | Full song: 11,446 frames, vs. 5 trial segments totaling 1,380 frames | `native_motion` actually writes the full song; trial clips are not a full-song result |
| `--small` | 960×540 | Not an official output |
| `--final` | Release mode | Requires `--toon` and baked physics; determines the final material/lighting/sampling path |
| `--ss` | 1.5× internal sampling | Portrait output is still 1080×1920; the script computes the internal multiplier |
| `--egl` | Headless EGL | Enabled on the server; optional locally |
| `--cpu-encode` | libx264 | Enabled on the server; local H.264 NVENC may differ |
| `--movie start stop` | Closed interval | Each segment can easily be off by one frame; always take end=next begin-1 from the manifest |
| `--clip-dir dir` | Output directory | Specifying a new directory is safest |
| `--camera-preview` | Sampled low-resolution viewport | Checks camera placement only; not for numerical acceptance |
| `--verify` | Script-specific checks in `final_mux`/`final_face`, etc. | Its meaning differs between scripts; inspect the script first |
| `native_motion --full` | Writes/replaces `motion.npz` | Keep a copy of the existing result before reverting |
| `native_physics.py` | Writes `physics.blend` | Use a new work directory or make a backup before running |
