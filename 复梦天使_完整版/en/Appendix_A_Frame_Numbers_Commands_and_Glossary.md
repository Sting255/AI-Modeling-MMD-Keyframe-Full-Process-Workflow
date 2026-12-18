# Appendix A: Frame Numbers, Commands, and Terminology Quick Reference

## A1. Frame Number/Time Conversion

| Object | Minimum/maximum | Conversion |
|---|---|---|
| Source video/observations/some diagnostic JSON | 0–11,445 | `t 秒 = 原片帧 / 60` |
| Blender/output video/mesh CSV | 1–11,446 | `Blender 帧 = 原片帧 + 1` |
| Original frame rate/total duration | 60 fps | `11446 / 60 = 190.7667 s = 3:10.77` |
| Source black tail | Source 11,444, 11,445 / output 11,445, 11,446 | When solving the full song, held at the preceding pose and not used as valid measurements |
| Image extraction `ffmpeg -ss` | Seconds = `(成片1起帧-1)/60` | Note that `-ss 0` is the first frame; output frame 9781 is about 163.0 s |
| 1:53 positions | Around source frame 6780, output frame 6781 / interval 109–113s | Focus on preventing side cameras from splitting the front and back rows |
| 2:43 background focus | Around 163s/output frame 9781 | `spatial_review` reports 1-based frame numbers |
| Frame 8761 palms | Around source frame 8760 | New version: 14 pairs of fingertip triangular faces; close-up frames sampled |
| Backlight/background brightness peaks | Around 10,541, 9,784, etc. | Check whether hair tips or tails swept through; do not assume every peak is a failure |
| Portrait segment | Output 8,073–11,115 (3,043 frames) | Audio start: `(8073-1)/60=134.533333s` |

For other frame numbers in specific reports, distinguish source-video 0-based frames from mesh/output-video 1-based frames. When reporting an issue, state the seconds, output frame, and data file together to reduce ambiguity.

## A2. Common Environment Setup

```powershell
Set-Location D:\MMD
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$py = '.\.renderenv\Scripts\python.exe'
$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'
$ff = 'ffmpeg'
```

## A3. Minimal Read-Only Checks

```powershell
# 文件规格，本地没有 ffprobe 时
ffmpeg -hide_banner -i '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4'

# 完整解码（依赖的投影/图全片解码，会花几秒到几十秒）
ffmpeg -nostdin -v error -xerror -i '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4' -f null -

# 计算文件哈希
Get-FileHash '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4' -Algorithm SHA256

# 仅看动作指标（基本不涉及重渲染）
& $py -B 制作工具\native_metrics.py --full --work-dir '制作\原生60帧\全曲'
```

Note that `native_metrics --work-dir` writes `骨骼验收.json` into the specified directory. If an existing report must not be disturbed, first copy the project/report or use a new directory.

## A4. Motion/Baking/Server/Post-Production Command Index

```powershell
# 动作求解（先备份旧 motion.npz；脚本内固定输出）
& $py -B 制作工具\native_motion.py --full

# 目标工程（stage.blend）
& $bt -b --python-exit-code 1 -P 制作工具\native_stage.py -- --full

# 烘焙次级物理
& $bt -b --python-exit-code 1 -P 制作工具\native_physics.py

# 导出服务器副本
& $bt -b '制作\原生60帧\空间运镜版\空间运镜.blend' --python-exit-code 1 `
  -P 制作工具\server_bundle.py -- '新目录\export'

# 竖屏投影
& $py -B 制作工具\portrait_camera.py '新目录\portrait.npz'

# 正式合三版（要求 job\渲染 与 manifest）
& $py -B 制作工具\final_mux.py --work-dir (Resolve-Path '服务器渲染\<job>').Path `
  --manifest '服务器渲染\<job>\manifest.txt'

# 背景复核
$env:PYTHONPATH = '制作工具'
& $py -B -c "from pathlib import Path; from spatial_review import review; f=Path('服务器渲染/<job>/交付'); review(next(f.glob('01_*.mp4')), f/'亮度.csv', 1)"

# 竖屏拼接封装（路径写死，复用先改 make_vertical_delivery.py）
& $py -B 制作工具\make_vertical_delivery.py
```

Server inspection/submission command templates and hash loops are in chapter 08. When copying commands directly, replace placeholders such as `<job>`, `<first>`, and `<last>`; do not execute scripts containing placeholders.

## A5. Key Terminology

| Term | Meaning |
|---|---|
| Native 60 fps | Solving/recording skeletons frame by frame from the 60 fps source, not interpolating a 30 fps animation |
| `observations60.npz` | Consistent 2D observations and source masks after multi-model filtering; NaN=missing |
| `motion.npz` | Continuous 60fps three-character skeleton/root/camera data; not the same as final skinning |
| `stage.blend` | Scene after motion is written to the target armature; physics layer not yet baked |
| `physics.blend` | Project with offline hair/garment-hem/accessory physics layered in |
| `native_cloth.py` | Layer corrected on skinned meshes at render time; not visible in the ordinary viewport |
| `audit CSV` | Per-frame triangular character-geometry metrics written during rendering, one character per row |
| `cuff` / cuff | Contact region of wrist cuff panels with the hand, forearm, or other cuff |
| `hem` / skirt hem | Middle-to-lower edge of skirt panels; self-intersections, inner layer, and leg contacts are counted separately |
| `cel` / cel shading | Non-photorealistic rendering with diffuse/highlight values quantized in bands; this project branches by material |
| `trim curtain` | Clamps curtain vertices to z≥0, fixing pattern/reflection dark bands caused by geometry extending below the floor |
| `portrait` | 9:16 camera reprojected from native 3D, not a center crop of the landscape frame |
| `PIP` | Lower-right picture-in-picture window with fixed position/size, covering about 16% |
| `faststart` | Moves the MP4 moov atom to the front for progressive network playback |
| Secondary distribution of source assets (`素材二次配布`) | Supplying source data such as camera or character assets to a third party; check the license separately—it is not the same as publishing the finished video |

## A6. Quick Identification of Historical Stages and Current Versions

- `原生60帧/全曲`: 60fps fixed-camera and physics baseline, the most complete original record.
- `原生60帧/运镜版`, `原生60帧/最终交付`: prior-stage local final project and delivery (including old 28 segments/HJT/face/professional gaze review); not the final third-round server delivery.
- `服务器渲染/angel_final_20261217_140144`: first-round server spatial-camera version, 47 minutes 14 seconds; old dark bands/flash were fixed later, so this is not final.
- `angel_soft1217` → `angel_drape1217` → `angel_cuff1217`: three rounds of 480-frame physics trials, in order: chest/shoulders → shared front-waist displacement → left cuff refit.
- `angel_cuff_final_1217_1607`: final third-round main video and its three versions.
- `angel_vertical_final1217`: 3,043-frame portrait deliverable; `angel_vertical1217` is its earlier trial/preview directory.
