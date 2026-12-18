# Comprehensive Inventory of Tools, Software, and Programs

This table answers “what was actually used.” Status is divided into four categories:

- **Used in final**: directly needed to generate the third-pass main/vertical videos on 2026-12-17;
- **Used in data pipeline**: used for historical capture or prerequisite artifact generation; the current results already exist;
- **Historical/experimental**: old routes or experiments, retained without changing the final output;
- **Evaluation only**: tested but not integrated into the final videos.

**Relationship to the workflow package**: this inventory provides only software/program names, versions, purposes, and original local paths; it does **not** include installers, executables, Python environments, model weights, or project files. The self-made scripts that can be shared directly are in `程序与脚本\01`–`07`; the searchable table of software names is [程序与运行环境清单.csv](../程序与脚本/02_分类索引/程序与运行环境清单.csv), and the master entry point is [Program and Script Master Index](../程序与脚本/00_必读_程序脚本对应总索引.md). For reproduction, install software yourself according to this table and `程序与脚本\08_环境版本与重建说明\环境说明与重建.md`; the original machine's `.renderenv`, `.motionenv`, Blender, FFmpeg, plugin packages, and final project paths are still recorded as shown in this table.

## 1. Operating System and Command-Line Tools

| Tool | Version/location | Purpose | Status |
|---|---|---|---|
| Windows + PowerShell | Local `D:\MMD` | Launch scripts, run Python/Blender, build contact sheets, hashes, SSH | Used in final |
| OpenSSH `ssh` / `scp` | Windows local PATH; remote alias `YOUR_SSH_HOST` | Transfer scripts, launch/monitor the server, return files | Used in final |
| Linux Bash | Private server `/mnt/blander` | Job launch, counting, monitoring, hashloop | Used in final |
| `runuser` | Server root launch entry | Drop privileges to `mmdrender` to run rendering and write files | Used in final |
| `nohup` / `taskset` / `nice` / `flock` | Linux server | Background persistence, CPU-core binding, low priority, same-segment mutual exclusion | Used in final |
| Git / version control | Environment available locally; this project did not use Git commits | Historical versions tracked through directory/file copies and hashes | Not a dependency |

Credentials are handled by the host's own SSH configuration; no passwords or private keys are stored in the project. When converting PowerShell text to Bash through `tr -d "\r"`, CRLF is removed.

## 2. Python and Libraries

### 2.1 Main Environment `.renderenv`

Location: `D:\MMD\.renderenv\Scripts\python.exe`, measured **Python 3.12.8**. Key packages verified with `pip list`:

| Package | Version | Purpose |
|---|---|---|
| `numpy` | 2.5.5 | Matrices, vectors, quaternions, motion/mesh statistics |
| `scipy` | 1.18.1 | Interpolation, filtering, quaternions, coordinate mapping, audio-track correlation, etc. |
| `pillow` | 13.0.0 | Frame grabs, contact sheets, regional acceptance |
| `moderngl` | 5.13.0 | Custom OpenGL rendering in `concert.py` |
| `glcontext` | 3.2.0 | Local/server EGL/OpenGL contexts |
| `imageio-ffmpeg` | 0.8.2 | Video readout/encoding assistance |

The `onnxruntime` required by `final_face_audio.py` is found through the `pose\rtm_lib` path and is not a pip package in the main venv. When moving to another machine, do not miss this local import by checking only `pip list`.

### 2.2 Multi-Source Capture Environments

| Environment | Python/version | Verified packages/contents | Purpose |
|---|---|---|---|
| `pose\.motionenv` | Python 3.12.8 | `mediapipe 1.4.0`, `numpy 2.3.5`, `pillow 13.0.0`, `opencv-contrib-python` directory package; no `pip` module | Local capture with MediaPipe Pose/Hand |
| `pose\rtm_lib` | Local module directory | RTM/RTMW ONNX inference code and `onnxruntime` directory; not a complete venv | Inference for original poses and the chunked vocal model |
| `制作工具\FlowHMR\runtime\python.exe` | Python 3.10.11 | Local metadata shows `numpy 1.26.4`, `opencv-python`; no `torch` version metadata detected | Historical runtime environment for FlowHMR/SAM3D capture |
| Other Windows Python installations | PATH contains 3.12/3.14 and others | Not treated as the project runtime | System environment only; do not mix |

`迁移说明.md` records FlowHMR 0.4.3 configured with CUDA 12.1, PyTorch 2.5.1, and an RTX 20/30/40 compatibility package (approximately 2.4 GB); to rerun 3D capture on a new GPU, rebuild the CUDA GPU environment according to those notes instead of calling the current rendering venv.

## 3. 3D, Rendering, and Media Programs

| Software | Version | Location/notes |
|---|---|---|
| Blender local portable version | **5.2.3 LTS** | `制作工具\blender-5.2.3-windows-x64\blender.exe`; includes local plugins; builds the target project, bakes, and runs runnable bpy scripts |
| Blender official archive | 5.2.3 | `制作工具\packages\blender-5.2.3-windows-x64.zip` (405,839,452 bytes); the server uses the same major version, 5.2.3 |
| Blender HJT trial version | 5.3.1 | `制作\原生60帧\最终交付\HJT\blender-5.3.1-windows-x64`; third-party shading evaluation only |
| FFmpeg local | **7.1-essentials_build** (gyan.dev, gcc14.2.0/MSYS2) | Local PATH: currently `...\Hermes Agent CN Desktop\bin\ffmpeg.exe`; used for decoding, frame grabs, muxing, and MP4 packaging. No `ffprobe` command is available here |
| FFmpeg server | **9.0.2** (`n9.0.2-17-g2a571b6068`) | `/mnt/blander/bin/ffmpeg`; complete per-segment decoding and libx264 CPU encoding |
| Mesa llvmpipe | LLVM 12.0.0, 256-bit | Server-side software OpenGL 4.3+ `llvmpipe` backend for EGL, not a GPU driver |
| Visual Studio 2022 C++ Build Tools | Installed locally | `dance_physics.cpp` is compiled with MSVC `/O2` in a temporary directory before running; only `native_physics.py` requires it |

Actual available server resources: dual-socket Xeon Gold 6226R, 32 physical cores/64 logical threads, approximately 503 GiB RAM, no discrete GPU; `/mnt/blander/env` also contains the server's Blender/Python/EGL libraries. According to the migration skill notes, the server's Python3.13/ModernGL/Pillow/glcontext versions are 5.13.0/13.0.0/3.2.0 (subject to the actual `/mnt/blander` installation).

## 4. Blender Plugins and Capture/Production Programs

| Name | Version | Location | Purpose/status |
|---|---|---|---|
| MMD Tools | **4.5.14** (Blender 4.2 compatibility package) | `制作工具\packages\mmd_tools-v4.5.14-bl4.2.zip` | Local import of PMX materials, bones, job projects, and `mmd_material` parameters; the final server does not depend on this plugin |
| CheryStage | **2.0.0** | `制作工具\packages\CheryStage_v2.0.0.zip` | Needed for historical MMD physics/stage stages; use it if rebuilding related projects |
| HJT_Shaders | **1.0.0** | `制作\原生60帧\最终交付\HJT\hjt.zip`, extracted to `hjt_shaders` | Official shader package; the experiment registered 29 ZZZ node groups; lacks official data, so it was not adopted for the final version |
| FlowHMR | **0.4.3 Windows** | `制作工具\packages\FlowHMR-Windows-v0.4.3.zip`, `制作工具\FlowHMR` | Captures 3D and motion candidates for blind spots; includes CUDA toolchain; reference source for old motion capture and SAM3D |
| Custom project renderer | This repository version | `制作工具\concert.py` + `final_look.py` + low-level modules | **Used in final**; distinct from Blender's built-in engine |

## 5. Model Weights and Purposes

| Model/data | Local location | Output/purpose | Dependency of final videos? |
|---|---|---|---|
| RTMPose-m | `pose\rtmpose-m.zip`, capture code/dependencies | Provides 2D human keypoint scores and participates in unified screening; corresponds to the historical `rtmpose60.npy` baseline | Observation stage/data pipeline |
| RTMW-L 384×288 | `pose\rtmw-l-384.zip`, `pose\raw_all.json`, `rtmw133.npz` | 133-point body/feet/face/hand observations, shoe-sole contours, and scores | Data pipeline |
| YOLOv8n-pose | `pose\yolov8n-pose.pt` | Tracking/human bounding-box assistance | Data pipeline |
| MediaPipe Pose Landmarker Full | `pose\pose_landmarker_full.task`, `pose\.motionenv` | 49-second local 3D/pixel body observations and quality | Data pipeline |
| MediaPipe Hand Landmarker | `pose\hand_landmarker.task`, same environment as above | 25-second gesture observations | Data pipeline |
| FlowHMR / SAM 3D Body | `制作工具\FlowHMR\models\...`, `dense70.npz` | 8 segments of MHR70 camera-coordinate positions and local depth | Data pipeline |
| Visible FlowHMR weight files | `flowhmr_latest\flowhmr_latest.ckpt`, `sam-3d-body-dinov3\model.ckpt`, `assets\mhr_model.pt`, `sam2\sam2.1_hiera_small.pt`, `yolox\yolox_l.pth`, `vggt-omega\vggt_omega_1b_512.pt` | Multiple stages/optional functions; `.part`/`.retry` files also exist under `models`; do not treat incomplete downloads as used weights | Capture/experiment |
| UVR-MDX-NET-Voc_FT vocal-separation ONNX | `制作\原生60帧\最终交付\面部\UVR-MDX-NET-Voc_FT.onnx` (approximately 66.8 MB) | `final_face_audio.py` separates vocals from the master and writes `voice.wav` | Pre-stage for expression/lip-sync |
| OpenMMLab / Google / official sources | See `制作\动作\原片多源动捕\README.md`, `迁移说明.md` | Weight download source records; only model data are loaded, and no unknown code outside the source packages is run | Evidence |

The historical `迁移说明.md` also lists optional or login-required assets such as SMPL-H, MANO, HaMeR, flowhmr_base, GeoCalib, and VGGT. They are alternatives for rebuilding the capture environment; do not write “once listed in the inventory” as “all were actually used.” The current final output depends on the already-saved `observations60.npz/motion.npz` and the subsequent workflow.

## 6. Models/Functions and Custom Algorithms

These are not external software packages; they are core modules defined by this project's scripts:

| Name | File | Purpose |
|---|---|---|
| Multi-source screening/voting fusion | `prepare_motion_sources.py` | Generates consistent 2D observations from scores, torso consistency, pixel-neighborhood support, and model weights |
| Target skeleton solution | `native_motion.py`/`native_source.py`/`native_legs.py`/`native_hands.py` | Camera calibration, foot support/airborne/knee constraints, and hand and human continuity |
| Secondary dynamics baking | `dance_physics.py` + `.cpp` | Spring/damping/collision/wind-feel bone-chain solve for hair, skirts, tail ornaments, and accessories (within the generic constraint layer) |
| Native/rendered cloth correction | `cloth_v3/10/11/15/16/17.py`, `native_cloth.py` | Material partitioning, skirt cloth/cuff/hand/inner-layer contact, and self-collision |
| Third-pass chest/shoulder/skirt | `soft_trial.py`, `drape_trial.py` | Chest bone/upper body/front-waist cloth shared displacement, circumferential coupling, and local left-sleeve adjustment |
| Toon-shaded physical rendering | `concert.py`, `final_look.py` | Software OpenGL toon shading, shadows/reflections/camera/post-processing, and auditing |
| Spatial camera | `spatial_camera.py`, `portrait_camera.py` | VMD sample adaptation, group/solo camera positions, and vertical projection |
| Automatic lip-sync/performance | `final_face.py`, `final_face_audio.py` | Vocal separation and vowel/syllable/blink/brow-smile curves written to shape keys |
| Muxing and validation | `final_mux.py`, `native_review.py`, `spatial_review.py` | Three-version packaging, timestamp/audio/whole-frame/background rechecks, and reports |

## 7. Software Acquisition Sources and Records

- Original motion-capture dependencies and local packages recorded in migration docs: `迁移说明.md`, `制作工具\packages\*`.
- Original sources and download requirements for FlowHMR- and SAM3D-related public models: see `制作工具\FlowHMR\models\README.md` and `迁移说明.md` for details.
- Public download URLs for RTMW-L/MediaPipe weights are in `制作\动作\原片多源动捕\README.md`.
- HJT_Shaders: `https://github.com/GladiusTyrfing/HJT_Shaders`, release 1.0.0; its archive is retained as a trial file. Checksums for Blender and the HJT package are in `制作\原生60帧\最终交付\HJT\实测报告.md`.
- Camera reference comes from the user-provided `ReDreaming Angel camera.zip`, by 千月其一; **this is not equivalent to general-purpose material that can be freely redistributed alongside the software**.

## 8. Minimum Reproduction Boundaries of the Toolchain

- To redo only post-production muxing/vertical concatenation: Windows PowerShell + FFmpeg 7.1 + the main `.renderenv` are sufficient; there is no need to reinstall FlowHMR/CUDA.
- To redo motion: source observations, target model/plugins, and the main `.renderenv` are required; recapturing requires rebuilding the GPU environment. Without a GPU, you can adjust the solve using only existing observations.
- To rebake physics: Blender 5.2.3 and MSVC ++ Build Tools are required; rendering an already-baked project does not require MSVC (but `--audit` only invokes Python/BVH and does not require recompiling physics).
- To re-render the full song: the above `.blend` + `concert.py` + dependencies + usable EGL/GPU + FFmpeg. The server already has the runtime environment installed; what is occasionally missing is `tools` or `portrait.npz`, not moving the entire FlowHMR stack there.
