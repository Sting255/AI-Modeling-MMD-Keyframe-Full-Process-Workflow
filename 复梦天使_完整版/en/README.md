[中文](../README.md) | English

# ReDreaming Angel: Complete MMD Production Workflow

Version: Complete edition, 2026-12-18. Root directory: `D:\MMD`. This is a complete reusable manual covering multi-source mocap from the source video, 60 fps retargeting, cloth and physics enhancement, facial expressions and lip sync, performance camera work, custom toon shading, 32-process server compute, the three primary deliverables, and the 9:16 vertical short video.

**Final video preview**: ▶ [Watch the finished video on Bilibili](https://www.bilibili.com/video/BV1TkmZz2EQU/)

This manual differs from the initial `D:\MMD\工作流\*.md` version as follows:

- Content is split by production stage, retaining commands, inputs/outputs, parameters, acceptance figures, and failure boundaries.
- Software, Python packages, models, plugins, system commands, availability status, and versions actually used are listed separately.
- "Main-pipeline scripts", "experimental scripts", "historical scripts", and "external programs" are separated to reduce the risk of misusing old scripts on official projects.
- All key artifacts, report fields, final delivery paths, file sizes, and hashes are listed.
- Copy order, checklists, handover templates, and issue-closure loops for starting a new project are provided.
- **Self-written scripts are archived; programs are listed by name and version only**: `程序与脚本\` is about 1.8 MB and contains 169 locally written scripts grouped by stage plus verbatim snapshots of `launch`/`tools` for two official server jobs; Blender, FFmpeg, the Python environments, plugin packages, model weights, and project files themselves are not packaged with the workflow. Names, versions, purposes, and original machine locations are in the [Program and Script Master Index](../程序与脚本/00_必读_程序脚本对应总索引.md).

> **Sharing entry point**: Start with the [Program and Script Master Index](../程序与脚本/00_必读_程序脚本对应总索引.md) and the CSV/hash lists under `程序与脚本\02_分类索引\`, then look up scripts by stage and the names of the software needed. Commands in these documents still use the original `D:\MMD` workspace paths as examples; installer binaries, model weights, source video, project files, and rendered videos are not included in the sharing package. Their original machine locations are indexed in [Appendix B: Final Evidence and File Index](Appendix_B_Final_Evidence_and_File_Index.md).

## Which Document to Read First

| Need | Document |
|---|---|
| Overall view and evolution | [01_Project_History_and_Architecture.md](01_Project_History_and_Architecture.md) |
| Source video, beats, identity, multi-model sampling | [02_Multi_Source_Mocap_and_Observation_Data.md](02_Multi_Source_Mocap_and_Observation_Data.md) |
| 60 fps skeletal solving, foot planting, hand contact | [03_60fps_Skeletal_Retargeting_and_Acceptance.md](03_60fps_Skeletal_Retargeting_and_Acceptance.md) |
| Hair and skirt-hem baking, chest/shoulder buffering, skirt/sleeve correction | [04_Cloth_Physics_and_Three_Enhancement_Rounds.md](04_Cloth_Physics_and_Three_Enhancement_Rounds.md) |
| Gaze, blinking, brows/smile, Chinese lip sync | [05_Facial_Expression_Lip_Sync_and_Performance.md](05_Facial_Expression_Lip_Sync_and_Performance.md) |
| 17-shot spatial camera, reference VMD, and camera adaptation | [06_Camera_Design_and_Camera_Data.md](06_Camera_Design_and_Camera_Data.md) |
| Custom toon shading, HJT evaluation, glow, curtain, flicker control | [07_Toon_Shading_and_Background_Flicker_Control.md](07_Toon_Shading_and_Background_Flicker_Control.md) |
| Partitioning, 32 processes, monitoring, return transfer, recovery | [08_Server_Rendering_and_Operations.md](08_Server_Rendering_and_Operations.md) |
| Three final versions, A/V sync, decoding, and manual acceptance | [09_Post_Production_Muxing_and_Acceptance.md](09_Post_Production_Muxing_and_Acceptance.md) |
| Segment selection, vertical camera, re-render, and independent acceptance | [10_Vertical_Short_Video_Production.md](10_Vertical_Short_Video_Production.md) |
| Troubleshooting, root causes, regression thresholds | [11_Troubleshooting_and_Quality_Baselines.md](11_Troubleshooting_and_Quality_Baselines.md) |
| Which tools, programs, models, and versions were used | [12_Software_Tools_and_Programs_Inventory.md](12_Software_Tools_and_Programs_Inventory.md) |
| Script entry points, parameters, inputs/outputs, and status | [13_Script_Entry_Points_Parameters_and_Outputs.md](13_Script_Entry_Points_Parameters_and_Outputs.md) |
| Starting a new project, handover, versioning rules, templates | [14_Reuse_Startup_and_Delivery_Templates.md](14_Reuse_Startup_and_Delivery_Templates.md) |
| Quick lookup for timecodes, filenames, and commands | [Appendix A: Frame Numbers, Commands, and Glossary](Appendix_A_Frame_Numbers_Commands_and_Glossary.md) |
| Where the final reports, evidence, files, and hashes are | [Appendix B: Final Evidence and File Index](Appendix_B_Final_Evidence_and_File_Index.md) |

## Current Official Deliverables

| Deliverable | Path (relative to `D:\MMD`) | Specifications |
|---|---|---|
| Main video | `服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4` | 1920×1080, 60 fps, 11,446 frames, about 3 min 10.77 s, 440,482,109 bytes |
| Left-right comparison | Same directory: `02_复梦天使_左MMD右原片.mp4` | 3840×1080, 60 fps, MMD on the left, source video on the right, 1,773,166,688 bytes |
| Lower-right inset | Same directory: `03_复梦天使_右下角原片.mp4` | 1920×1080, 60 fps, 768×432 inset, 910,396,165 bytes |
| Vertical short video | `服务器渲染\angel_vertical_final1217\复梦天使_竖屏短视频.mp4` | 1080×1920, 60 fps, 3,043 frames, about 50.72 s, 119,574,212 bytes |
| Three-version archive | `服务器渲染\angel_cuff_final_1217_1607\交付\交付.7z` | 3,124,045,314 bytes |

Main video SHA-256: `3DF04B95086106AE824D7FF6DC1DECEAC8FC6E5BC10A3BEFACF9B1F0DBFE182A`.
Vertical version SHA-256: `22366DDDF57A176C6A1DC5386939E76284BD5750F837AE18C2B7B023F1781909`.

## One Command for One Clear Stage

```text
原片 + 多模型采集 → observations60.npz + 各模型原始观测
                 → native_motion.py --full → 全曲\motion.npz
                 → native_metrics.py --full → 全曲\骨骼验收.json
                 → native_stage.py -- --full → 全曲\stage.blend
                 → native_physics.py → 全曲\physics.blend + physics.json
                 → server_bundle.py → 独立 concert.blend + assets + tools
                 → 服务器 launch → part_####_####.mp4 + .csv（32 段）
                 → final_mux.py → 01/02/03 MP4 + 合成验收.json
                 → spatial_review.py + 人工抽帧 → 交付说明、压包
                 └ 需要竖屏 → portrait_camera.py → 服务器重渲 8073–11115
                                   → make_vertical_delivery.py → 竖屏 MP4
```

## Version Discipline

- Treat only `服务器渲染\angel_cuff_final_1217_1607\交付` as the current main-video delivery. Do not treat the old local `制作\原生60帧\最终交付`, the old server's 28-segment plan, the first-round server spatial-camera version, or trial clips as the final version.
- Old versions, reports, and the three rounds of trial clips all have comparison value and are retained rather than deleted.
- Once an official full-song job starts, do not modify the source project or dependencies in place; put new physics, cameras, and expressions in a new directory and revalidate from frames 4–20 first.
- Every new effect must be reviewed in data, at normal speed, and at half speed simultaneously; do not treat model metrics or screenshots alone as sufficient evidence.
- Original camera author: 千月其一 (adapted). The camera data is for non-commercial use only, and redistribution is prohibited; credit the author according to the original author's instructions, and separately verify the source video, character, and music licenses before publishing comparison versions.
- Production and reproduction notes must not record login passwords, SSH keys, or cookies.
