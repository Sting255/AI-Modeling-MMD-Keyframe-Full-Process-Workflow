# Production History and Overall Architecture

## 1. Project Starting Point: Migration from Local Mocap

The project was originally located at `E:\MMD` and ran on a local machine with an RTX 4060 Laptop 8 GB GPU. After migration to `D:\MMD`, it retained the source video, three sets of models and textures, the Chinese audio track, stage project, mocap observations, scripts, and rendering environment. For migration details, see `迁移说明.md` and `渲染迁移说明.md`; drive letters and absolute paths in the older scripts cannot be reused directly.

The initial pipeline was "mocap results → 30 fps VMD → import MMD character → render in Blender". After several versions, the user confirmed that the motion was still stiff, with occasional twitching while standing still, and found that the source video is actually 60 fps. Work therefore stopped patching the old curves and switched to native 60 fps continuous skeletal retargeting; the old motion and renders were saved separately.

The old 30 fps pipeline scripts (`dance_v2.py` through `dance_v17.py`, `render_v8.py`, `shots_v10.py`, etc.) and 806 legacy outputs remain for historical traceability. The old outputs were collected on 2026-12-16 into the Windows Recycle Bin folder `复梦天使_旧版动作与渲染_20261216`, totaling 16.14 GiB. If restoring the old directory later, do not mix it into the new workflow.

## 2. Native 60 fps Main Pipeline

| Layer | Files/Directory | Responsibility |
|---|---|---|
| Source observations | `制作\动作\原片多源动捕` | RTMPose/RTMW/MediaPipe/SAM 3D and optical flow, sole candidates, confidence, and missing-measurement flags |
| Unified reconstruction | `native_motion.py` + `native_source.py` + `native_legs.py` + `native_hands.py` | Calibration, foot support, hand constraints, and 60 fps quaternions/displacements for the three characters |
| Metric review | `native_metrics.py` | Rotation angles and displacement second differences, foot sliding, hand-holding, and candidate collision checks |
| Target project | `native_stage.py` → `stage.blend` | Writes the solved motion onto the three target skeletons, materials, scene, and camera |
| Baked physics | `native_physics.py` → `physics.blend` | Hair, skirt, and tail-ornament auxiliary bone chains and secondary springs; outputs `physics.json` |
| Pre-render packaging | `server_bundle.py` | Outputs standalone `concert.blend`, SHA-named textures, and material configuration `materials.json` |

The core design principle is to separate "what is observed in the image", "how the target skeleton should move", and "how the cloth deforms after skinning". Each layer can be reverted and measured independently, preventing pose problems from being hidden behind materials or camera work.

## 3. Camera Progression: From Fixed to Performance

1. Fixed camera: used to validate motion and full-body contact, and the most stable. The finished versions included a fixed-camera version and 17 toon-shading trials.
2. First-round `final_camera.py` spatial plan: a 28-shot storyboard with 8 close-ups of about 1.6 seconds each, still mechanically cut to the beat; the user felt the cuts broke the rhythm, so it was not adopted for the current version.
3. Reference VMD plan: the user provided a Bilibili reference video and `ReDreaming Angel camera.zip` (containing 千月其一's three-character camera data). `spatial_camera.py` parses 739 VMD keyframes and adapts them to the three-character motion, forming the 17-shot camera in `空间运镜版`. The focus is on dolly/zoom, lateral tracking, transitions between long/medium/close shots, and a front-facing lock around the positioning at 1:53, rather than high-frequency hard cuts.

The final official server version retains this 17-shot spatial camera setup. The camera data itself is for local private use only and is not distributed with the public work.

## 4. Look: Why HJT Was Not Used Fully Automatically

The user wanted a more game-like, anime visual style and pointed to `HJT_Shaders`. In tests with Blender 5.3.1 and HJT 1.0.0, the nodes registered, but the current project lacked the material JSON, vertex colors, and character support data needed by HJT, so the official automatic-application path could not work completely; test samples showed black blocks on head accessories and harsh facial shadows. The final version uses per-material toon shading in `concert.py` + `final_look.py`, preserving original textures and UVs and separately controlling light response and warm/cool tones for face, skin, hair, eyes, accessories, teeth/mouth, and shoes. HJT test artifacts remain in the historical directory and are not part of the official final video.

## 5. From Local Rendering to the Server

Full-song local Blender/GPU rendering took too long and had uneven resource utilization. With user coordination, the project moved to a private server at `/mnt/blander`: a 32-core Xeon, 503 GiB RAM, and no discrete GPU, running `concert.py` through software llvmpipe/EGL with 32 single-core-pinned processes in parallel. Files were still uploaded from and returned to the local machine for compositing; installing the full MMD add-on on the server was unnecessary.

Key compute records:

| Job | Frame range | Time | Notes |
|---|---:|---:|---|
| Old `angel_final_20261217_140144` | 1–11,446 | 47 min 14 s | First server spatial-camera version |
| `angel_cuff_final_1217_1607` | 1–11,446 | about 68 min 41 s | Third-round physics enhancement + mesh audit, 32 segments |
| `angel_vertical_final1217` | 8,073–11,115 | about 23 min 24 s | 9:16 new camera, 3,043 frames, 32 segments |

Different versions have different loads, so 47 minutes cannot be used for linear extrapolation to all future versions.

## 6. Three Rounds of Physics Enhancement

The initial native physics already baked the hair and skirt hem, but the user still reported local mesh penetration and body stiffness. Review found:

- All three characters had chest/bust auxiliary/chest-deformation bones and weights, but their motion amplitude had previously been extremely small.
- Upper-body rotation was too synchronized overall, lacking layered delays among shoulders, chest, waist, and pelvis.
- The skirt hem and the original anti-penetration correction existed as separate pure-geometry layers; each cloth panel being extrapolated outward independently made them press against one another.
- One character's left sleeve intersected extensively with the same-side forearm even in a static pose.

Three rounds were tested separately on the same 480 frames (4 segments), compared, and rolled back where needed; the final full song showed:

- Skirt-to-leg intersecting pairs: 140 → 53;
- Cloth-to-inner-layer: 48,088 → 5,703;
- Skirt self-intersections: 306,735 → 34,325;
- Cuff-to-forearm: 793,865 → 161,872;
- New palm-to-palm intersections: 14 pairs (frame 8,761); enlarged inspection of the 5 frames around fingertip closure showed no obvious visible penetration;
- The third-round official render covered all 11,446 frames and redelivered all three versions.

The figures above are "intersecting triangle-pair counts", not "frames with visible mesh penetration". See Document 04 for the full method, limitations, and reproduction parameters.

## 7. Facial Performance and Vertical Video

After the motion was acceptable, 45 shape-key curves were added: blinking, gaze, brows, smile, Chinese lip shapes, etc.; these were fitted from the master vocal track, vowels, and singing time windows, with limited final manual character-by-character revision. The vertical short version takes frames 8,073–11,115 (second chorus) of the third-round physics final, uses `portrait_camera.py` to generate a 9:16 per-frame projection, and re-renders it separately on the server rather than hard-cropping the landscape version.

## 8. Overall Data Flow

```text
原片60fps ─┬─ RTMPose/RTMW/MediaPipe/SAM3D/光流 ─ observations
           └─ 中文母带 ─ 人声分离 ─ 元部分析 ─ face.npz
observations + dance_rig ─ native_motion ─ motion.npz
motion.npz ─ native_metrics ─ 骨骼验收.json
motion.npz ─ native_stage ─ stage.blend
stage.blend ─ native_physics ─ physics.blend/physics.json
space camera + motion ─ spatial_camera ─ camera.npz/镜头表.csv
physics.blend + face/data + camera + tools ─ concert.py ─ 32段无声音画 + 48kHz母带
               → final_mux.py → 01 主片 / 02 分屏 / 03 小窗
               → spatial_review.py + 抽帧 → 验收与交付
               └ 竖屏相机 + concert.py --portrait → 竖屏分段 → make_vertical_delivery.py
```

## 9. Orchestration Rules

- Fixed-camera motion, spatial camera, toon shading, and physics enhancement are four independently verifiable variables; change only one at a time.
- Each experiment starts from an independent directory or a copied job, retaining the original, candidate, and final versions.
- Recheck all mouth shapes, hands, group-dance positions, and close-ups in the final camera framing; fixed-camera approval alone is insufficient evidence.
- When the user requests complete delivery in one pass, continue the experiments, job queue, acceptance, and documentation rather than repeatedly stopping midway to ask "should we do the next step?".
