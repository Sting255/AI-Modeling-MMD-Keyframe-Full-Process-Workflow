# Appendix B: Final Evidence and File Index

This appendix lists only the main evidence for the current third-round delivery and portrait video. Historical directories still contain older reports: they are traceable, but do not mix them into the current conclusions. Local root: `D:\MMD`.

## B1. Third-Round Full-Song Delivery

Root directory: `服务器渲染\angel_cuff_final_1217_1607\`. Job time: 2026-12-17 16:07:35 to 17:16:16 (about 68 minutes 41 seconds). There are 32 segments from frame 1 through frame 11,446 inclusive, processed by 32 processes, with full per-segment decoding and CSV/hash verification. In addition to the server-job outputs, this directory contains `manifest.txt`, `SHA256SUMS`, `start.txt`, `finish.txt`, `渲染/32个part mp4+csv`, and `交付`.

| Delivery file | 1920/dimensions/file size | SHA-256 (verified) |
|---|---|---|
| `交付\01_复梦天使_MMD最终版.mp4` | 1920×1080; 440,482,109 B | `3DF04B95086106AE824D7FF6DC1DECEAC8FC6E5BC10A3BEFACF9B1F0DBFE182A` |
| `交付\02_复梦天使_左MMD右原片.mp4` | 3840×1080; 1,773,166,688 B | Hash in `SHA256SUMS`/local file; can be recomputed during acceptance |
| `交付\03_复梦天使_右下角原片.mp4` | 1920×1080; 910,396,165 B | Same as above |
| `交付\交付.7z` | 3,124,045,314 B | Archive of all three versions; verify after extraction/decompression |

Supplementary files:

- `交付\合成验收.json`: approximately 21K JSON containing frames=11446, fps=60, actor_frames=34338; per-item mesh total/peak/frame/actor; and three sections covering video/audio/thumbnail checks and flash frames.
- `交付\全曲网格.csv`: 4,009,185 B, 34,338 character-frame rows, used for final collision statistics.
- `交付\验收记录.md`: per-frame timestamps, formats of the three versions, audio-track consistency correlation, PIP position/coverage, and scope notes stating that this does not determine motion conclusions.
- `交付\亮度.csv`: about 377KB, motion-compensated ambient-light three-frame rebound windows.
- `交付\物理版说明.md`: core changes, final old/new metrics, limitations, and attribution.
- `交付\主片抽帧.jpg`: 11-point frame samples; `局部抽查.jpg`: 3 consecutive frames sampled for the old tail/hand-sleeve/background anomalies.

### B1.1 Final Full-Song Mesh Summary

Aggregated from `全曲网格.csv` across the three characters:

| Metric | Original delivery | Third round |
|---|---:|---:|
| `leg` skirt hem–leg | 140 / 50 character frames | 53 / 16 |
| `lower` lower-region skirt–body | 0 | 0 |
| `inner` skirt–inner layer | 48,088 / 7,358 | 5,703 / 1,233 |
| `self_pairs` non-adjacent face self-intersections of skirt cloth | 306,735 / 10,051 | 34,325 / 5,196 |
| `palms` both palms | 0 | 14 / 1 (frame 8761) |
| `L_arm` left sleeve–forearm | 685,149 / 11,446 | 90,202 / 8,692 |
| `R_arm` right sleeve–forearm | 108,716 / 7,484 | 71,670 / 6,432 |
| `L_hand` / `R_hand` / `L_cross` / `R_cross` / `sleeves` | 0 | 0 |

Note that "Original delivery" in this table refers to the previously accepted local/server version; different historical intermediate reports may use another earlier sampling baseline, and these figures must not be interchanged. The third-round self-intersection maximum occurs around frame 7,581, with a spike near 289 pairs; these are triangle-face counts, not equivalent to visible frames.

## B2. Portrait Delivery

Root directory: `服务器渲染\angel_vertical_final1217\`. The 32 segments cover 8,073–11,115, totaling 3,043 frames, with 32 processes. It started at 18:34:08 and verification finished at 18:57:32, about 23 minutes 24 seconds. This root retains `manifest.txt`, `SHA256SUMS`, `start.txt`, `finish.txt`, `渲染/`, and `竖屏版说明.md`.

Main file: `复梦天使_竖屏短视频.mp4`:

- 1080×1920, 60 fps, 3,043 frames, 50.7167 seconds, H.264 High 1080p portrait + AAC-LC 48 kHz stereo 320k; 119,574,212 bytes.
- SHA-256: `22366DDDF57A176C6A1DC5386939E76284BD5750F837AE18C2B7B023F1781909`.
- `竖屏首帧.jpg` and `竖屏抽帧.jpg` are manual frame samples; `竖屏版说明.md` documents specifications and intended use.

Independent acceptance: `check_timing` passed for 3043 frames/60fps/1080×1920; `inspect_video` found no full-frame flash frames; the 48 kHz audio 6s alignment correlation is 0.999969, with best lag=0.

## B3. Where to Find Upstream Motion/Physics Evidence

| Evidence | Path | How to read it/notes |
|---|---|---|
| Raw multi-source observations | `制作\动作\原片多源动捕\observations60.npz`, etc. | Read-only; NaNs preserved; source bitmask; source-video 0-based |
| Documentation | `制作\动作\原片多源动捕\README.md` | Filtering thresholds, four-frame off-ground candidates, permissions/download sources |
| Full-song motion | `制作\原生60帧\全曲\motion.npz` | 60fps, 11446 frames, 56 bones + root per person |
| Full-song skeleton acceptance | `制作\原生60帧\全曲\骨骼验收.json` | 0-based frame numbers; verify metrics, not visual perfection |
| Past fixed-camera cloth reports | `制作\原生60帧\全曲\布料检查\检查报告.md` | Retains raw records of multiple sampling/fix rounds; read figures by stage |
| Physics baking report | `制作\原生60帧\全曲\physics.json` | Bone-chain classification, difference peaks, pre-roll, and elapsed time |
| Native-source plan | `制作\60帧骨骼重定向方案.md` | Early trial/occlusion explanations and full-song correction retrospective |
| Initial-version materials | `制作\反应/…`, `制作工具\迁移说明`, etc. | Environment migration, old dependencies, and imports |
| Actual old HJT tests | `制作\原生60帧\最终交付\HJT\实测报告.md`, `probe.json`, sample images | Only establish the trial boundary; not used in the final version |
| Old local spatial/face acceptance | `制作\原生60帧\最终交付\交付\制作与验收说明.md`, `合成验收.json` | Old 28-segment stage/automatic-fitting record, not the third round |
| First-round server version | `服务器渲染\angel_final_20261217_140144\交付` | 47 minutes 14 seconds; retains old reports/early dark bands and cannot replace the third round |
| Three rounds of physics trials | `服务器渲染\angel_soft1217`, `angel_drape1217`, `angel_cuff1217` | Each has render/comparison MP4/mesh JSON/half-speed/cuff crops; use matching frames |

## B4. Final Video and Report Verification Commands

```powershell
Set-Location D:\MMD
$paths = @(
 '服务器渲染\angel_cuff_final_1217_1607\交付\01_复梦天使_MMD最终版.mp4',
 '服务器渲染\angel_cuff_final_1217_1607\交付\02_复梦天使_左MMD右原片.mp4',
 '服务器渲染\angel_cuff_final_1217_1607\交付\03_复梦天使_右下角原片.mp4',
 '服务器渲染\angel_vertical_final1217\复梦天使_竖屏短视频.mp4')
Get-Item $paths | Select-Object Name,Length
foreach ($p in $paths) {
  ffmpeg -nostdin -v error -xerror -i $p -f null -
  if ($LASTEXITCODE -ne 0) { throw "解码失败：$p" }
}
(Get-FileHash -LiteralPath $paths[0] -Algorithm SHA256).Hash
(Get-FileHash -LiteralPath $paths[3] -Algorithm SHA256).Hash
```

Then cross-check `合成验收.json`, `亮度.csv`, `验收记录.md`, `物理版说明.md`, `竖屏版说明.md`, and the frame-sample images. Re-verification does not modify originals; if recompositing or changing parameters, be sure to use copies or a new directory.

## B5. Scope Statements for the Final File Evidence

1. There is no evidence that the three versions and portrait video have "zero clipping at every size and from every angle"; the intersection tables report only specified triangle-face categories.
2. The absence of full-frame flash frames differs from the local background check over 11,412 windows with 178 without valid samples; there is no claim that every pixel was exhaustively checked.
3. The 14 palm pairs, source-occlusion reprojection problems, and foot sliding still exist; these are disclosed limitations, not metrics that can be hidden.
4. All hyperlinks/templates refer to the local working directory; do not repost local private paths/IPs/credential material to the public internet.
5. Rights to characters, music, camera data/source footage not originating in this manuscript belong to their respective rights holders; use of the work and redistribution must follow the applicable licenses/authorization.

## B6. Archive of Workflow Documentation, Programs, and Scripts

Root directory: `D:\MMD\工作流\复梦天使_完整版`. This is a lightweight workflow for sharing. `程序与脚本\` is about 1.8 MB and contains only self-developed scripts, explanatory documents, and a software-name index. It does not package Blender, FFmpeg, Python environments, plugin installers, model weights, projects, or finished videos. Entry point: `程序与脚本\00_必读_程序脚本对应总索引.md`.

| Archive block | Contents | Exact inventory/checksum |
|---|---|---|
| 169 self-developed scripts | Classified from `01_采集与源观测` through `06_历史试验与诊断`; original path, purpose, byte count, SHA-256 | `程序与脚本\02_分类索引\自制脚本清单.csv`, `脚本与阶段对应表.csv` |
| Server script snapshots | `07_服务器脚本`: `bin\mmd-render`, main/portrait `launch` scripts, and each job's 15 Python `tools` files, verbatim | `程序与脚本\07_服务器脚本\服务器脚本对应说明.md` and the full hash table |
| Software-name index | Windows/PowerShell, OpenSSH, Blender 5.2.3 LTS, FFmpeg 7.1/9.0.2, Python environment packages, MMD Tools, CheryStage, HJT, FlowHMR, pose models, UVR, MSVC, etc. | `程序与脚本\02_分类索引\程序与运行环境清单.csv` (names/versions/original paths only; no packaged programs) |
| Environment versions and reconstruction | Versions of the six main-environment packages, MediaPipe environment, RTM/RTMW inference directories, and written documentation for the server Linux environment; no environment payload attached | `程序与脚本\08_环境版本与重建说明\环境说明与重建.md`, `renderenv_requirements.txt` |
| Original-machine final-output and project references | Third-round `concert.blend`, `assets`, `portrait.npz`, and official finished videos remain at their original `D:\MMD` locations and are not copied into the sharing package | B1–B3, `08_服务器计算与运维.md`, `09_后期合成与成片验收.md` |
| Full-archive integrity | SHA-256 of every file under this archive directory (excluding the checksum list itself) | `程序与脚本\02_分类索引\全量文件SHA256SUMS.txt` |

Boundary: The workflow sharing package contains only manuals and self-developed scripts. It does not package third-party programs/installers/model weights, source video, music, motion/physics intermediate projects, final projects, or finished videos; locate those at their original `D:\MMD` paths listed in B1–B3. Program copies previously placed in the workflow directory have been moved out to `D:\MMD\_工作流_已移出的程序副本_可删除`, which can be deleted directly.
