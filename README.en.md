[中文](README.md) | English

# AI-Assisted Modeling and MMD Keyframe Production: Full-Process Workflow

This repository turns a real three-character MMD project, *ReDreaming Angel* (《复梦天使》), into a reusable production manual. It covers the complete chain: **AI-assisted multi-source motion observation → 60 fps MMD skeletal retargeting → cloth and physics enhancement → facial expression and lip sync → spatial camera work → in-house toon rendering → 32-process server rendering → three main delivery edits and a vertical short video**.

The repository contains only **stage-by-stage documentation, custom scripts, and software name/version indexes**. It does not bundle Blender, FFmpeg, Python environments, model weights, plugin packages, source footage, music, character assets, `.blend` projects, or finished videos. This keeps the repository small and suitable for reading, learning, and reuse after installing the necessary tools separately.

## Final Video Preview

▶ **[Watch the final preview on Bilibili](https://www.bilibili.com/video/BV1TkmZz2EQU/)**

The preview page shows the finished video. This repository contains only the workflow documentation and custom scripts, not the rendered video files.

## Quick Links

| What you need | Entry |
|---|---|
| Read the manual in English | [English manual](复梦天使_完整版/en/README.md) |
| Read the original Chinese manual | [Chinese manual](复梦天使_完整版/README.md) |
| Start with the project overview | [01_Project_History_and_Architecture.md](复梦天使_完整版/en/01_Project_History_and_Architecture.md) |
| Reuse checklist and templates | [14_Reuse_Startup_and_Delivery_Templates.md](复梦天使_完整版/en/14_Reuse_Startup_and_Delivery_Templates.md) |
| Script and software navigation | [Program and Script Index](复梦天使_完整版/程序与脚本/00_必读_程序脚本对应总索引.md) |
| Map all 169 custom scripts to stages | [脚本与阶段对应表.csv](复梦天使_完整版/程序与脚本/02_分类索引/脚本与阶段对应表.csv) |
| Software names, versions, and roles | [程序与运行环境清单.csv](复梦天使_完整版/程序与脚本/02_分类索引/程序与运行环境清单.csv) |
| Full workflow SHA-256 manifest | [全量文件SHA256SUMS.txt](复梦天使_完整版/程序与脚本/02_分类索引/全量文件SHA256SUMS.txt) |
| Third-party software and asset boundaries | [NOTICE.en.md](NOTICE.en.md) |

The CSV file names and some script-index pages remain in Chinese because they are original project artifacts; the English manual explains their contents and how to use them.

## What This Workflow Covers

| Stage | Main work | Documentation |
|---|---|---|
| G0 Capture and observation | Source beats, multi-model pose/dense 3D/hand observations, and fusion | [02_Multi_Source_Mocap_and_Observation_Data.md](复梦天使_完整版/en/02_Multi_Source_Mocap_and_Observation_Data.md) |
| G1 60 fps motion | Target skeleton, foot support/flight phases, hand contact, continuity, and jump checks | [03_60fps_Skeletal_Retargeting_and_Acceptance.md](复梦天使_完整版/en/03_60fps_Skeletal_Retargeting_and_Acceptance.md) |
| G2/G6 Physics and cloth | Spring/damper bone-chain baking, self-collision, skirt/cuff correction, and three enhancement rounds | [04_Cloth_Physics_and_Three_Enhancement_Rounds.md](复梦天使_完整版/en/04_Cloth_Physics_and_Three_Enhancement_Rounds.md) |
| G3/G8 Performance and rendering | Gaze, blinking, Chinese lip sync, 17-shot spatial camera work, in-house toon shading, and background flicker control | [05_Facial_Expression_Lip_Sync_and_Performance.md](复梦天使_完整版/en/05_Facial_Expression_Lip_Sync_and_Performance.md), [06_Camera_Design_and_Camera_Data.md](复梦天使_完整版/en/06_Camera_Design_and_Camera_Data.md), [07_Toon_Shading_and_Background_Flicker_Control.md](复梦天使_完整版/en/07_Toon_Shading_and_Background_Flicker_Control.md) |
| G5/G9 Compute and delivery | 32-process Linux server rendering, three-version muxing, frame-by-frame acceptance, and a 9:16 vertical short | [08_Server_Rendering_and_Operations.md](复梦天使_完整版/en/08_Server_Rendering_and_Operations.md), [09_Post_Production_Muxing_and_Acceptance.md](复梦天使_完整版/en/09_Post_Production_Muxing_and_Acceptance.md), [10_Vertical_Short_Video_Production.md](复梦天使_完整版/en/10_Vertical_Short_Video_Production.md) |
| Troubleshooting and reuse | Quality gates, failure boundaries, command quick reference, and asset/evidence indexes | [11_Troubleshooting_and_Quality_Baselines.md](复梦天使_完整版/en/11_Troubleshooting_and_Quality_Baselines.md), [12_Software_Tools_and_Programs_Inventory.md](复梦天使_完整版/en/12_Software_Tools_and_Programs_Inventory.md), [13_Script_Entry_Points_Parameters_and_Outputs.md](复梦天使_完整版/en/13_Script_Entry_Points_Parameters_and_Outputs.md), [Appendix A](复梦天使_完整版/en/Appendix_A_Frame_Numbers_Commands_and_Glossary.md), [Appendix B](复梦天使_完整版/en/Appendix_B_Final_Evidence_and_File_Index.md) |

## Repository Layout

```text
.
├─ README.md                    # Chinese README
├─ README.en.md                 # This English README
├─ NOTICE.md                    # Chinese scope and rights notice
├─ NOTICE.en.md                 # English scope and rights notice
├─ .gitattributes
├─ .gitignore
└─ 复梦天使_完整版/
   ├─ README.md                 # Chinese manual index
   ├─ 01_制作历程与总架构.md
   ├─ ...
   ├─ 14_复用开工与交付模板.md
   ├─ 附录A_帧号命令与术语速查.md
   ├─ 附录B_最终证据与文件索引.md
   ├─ en/                       # Complete English manual (README plus 16 translated documents)
   └─ 程序与脚本/
      ├─ 00_必读_程序脚本对应总索引.md
      ├─ 01_采集与源观测/        # 18 custom scripts
      ├─ 02_动作重定向/          # 37 custom scripts
      ├─ 03_物理布料与衣物/      # 23 custom scripts
      ├─ 04_镜头表情与渲染/      # 27 custom scripts
      ├─ 05_合成验收与竖屏/      # 18 custom scripts
      ├─ 06_历史试验与诊断/      # 46 custom scripts
      ├─ 07_服务器脚本/          # launch/tools snapshots from the two final jobs
      ├─ 08_环境版本与重建说明/  # version locks and rebuild steps; no environment binaries
      └─ 02_分类索引/            # 169-row script map, 19-row software index, SHA manifest
```

## Main Software Names and Versions (Install Separately)

Key tools used in the actual production: Blender **5.2.3 LTS** (Windows local and Linux server), FFmpeg **7.1** (local) / **9.0.2** (server), Python **3.12.8** with `numpy 2.5.5`, `scipy 1.18.1`, `pillow 13.0.0`, `moderngl 5.13.0`, `glcontext 3.2.0`, and `imageio-ffmpeg==0.8.2`; MediaPipe **1.4.0**, MMD Tools **4.5.14**, CheryStage **2.0.0**, HJT_Shaders **1.0.0** (evaluation only), FlowHMR **0.4.3** (capture only), RTMPose-m / RTMW-L / YOLOv8n-pose, UVR-MDX-NET-Voc_FT, and Visual Studio 2022 C++ Build Tools. See the software index above; installers are not included in this repository.

## Verification

`全量文件SHA256SUMS.txt` covers the 212 files under `程序与脚本/`; it is the authoritative checksum manifest for the published workflow payload. Run from the repository root:

```powershell
Set-Location '.\复梦天使_完整版\程序与脚本'
$bad = 0; $n = 0
Get-Content -LiteralPath '02_分类索引\全量文件SHA256SUMS.txt' -Encoding UTF8 | ForEach-Object {
  $n++
  if ($_ -notmatch '^([0-9a-f]{64})  (.+)$') { throw "Bad line: $_" }
  $h = (Get-FileHash -LiteralPath ($Matches[2] -replace '/', '\') -Algorithm SHA256).Hash.ToLower()
  if ($h -ne $Matches[1]) { Write-Host "MISMATCH $($Matches[2])"; $bad++ }
}
"checked=$n bad=$bad"
```

## Notes About This Publication

- This is a share-ready edition: `__pycache__` and `.pyc` files were removed; local usernames and private server hostname/SSH alias in scripts were replaced with `USER`, `YOUR_LINUX_HOST`, and `YOUR_SSH_HOST`, and the script manifests were regenerated from the sanitized files.
- Paths such as `D:\MMD` in the scripts are original workstation examples. For reuse, change them to your own project directories as described in `14_Reuse_Startup_and_Delivery_Templates.md`; search for `D:\MMD`, output directories, and hard-coded frame ranges before running anything.
- The adapted camera reference comes from 千月其一; its camera data is restricted to non-commercial use and redistribution is prohibited. This repository therefore contains no camera VMD, reference zip, or original footage. Verify the rights for source footage, music, characters, and third-party plugins yourself.
