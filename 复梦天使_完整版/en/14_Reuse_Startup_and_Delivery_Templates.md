# Reuse Startup and Delivery Templates

## 1. New Project Startup Decisions

Before starting, specify which layer is being reused; do not "run the full song right away":

| Goal | Smallest layer to recompute | Actions not needed |
|---|---|---|
| Only change the camera or aspect ratio for existing motion | Camera parameters/projection → map to the new camera/aspect ratio → rerender | No bone or physics recomputation (unless the new viewpoint exposes clipping that must be fixed) |
| Change the outfit version or make cloth more realistic | Run physics in a new trial subdirectory; keep the current original `physics.blend` | Do not redo verified motion or dialogue |
| Change facial expressions or lip sync | `face.npz` → shape keys → expression action project/camera close-up | Do not recompute the full character motion |
| Change front teeth, facial shadows, or materials | `final_look.py` per-material changes + sample-frame verification | Do not change the performance timeline |
| Only make comparison or portrait composites | Use existing full renders or rerender the portrait version | Do not overwrite the three main deliveries |
| Change the source clip, dancer, or fps | Resample → skeleton → physics → camera → render, covering almost the entire pipeline | Do not apply old `observations60/motion` |

## 2. Inputs Every New Project Must Record

```text
原片：路径、分辨率、实际 fps、总帧数、黑帧/片头、编码
音乐：路径、采样率、声道、与帧0对应关系、片尾实际使用长度
角色：名称/轴序、身份识别（服装/骨骼名）、静止姿态、缩放、可用形态键、
      胸骨/裙骨/发束、材质、UV、贴图、复用约定
镜头：参考作者/URL/授权、VMD zip 或手动机位、段落切点、竖屏需求
工具：Blender 准确版本、MMD 插件、.renderenv/ML 环境、FFmpeg、GPU/服务器
素材：原片、人物、贴片、音乐、插件包是否可公开、是否需署名/禁止二配
```

### 2.1 20-Item Pre-Start Checklist

- [ ] Source fps, frame count, and black tail have been checked; do not replace them with an assumed "should be 60/30".
- [ ] Character identity axes and each model's distinguishing features are written down one by one.
- [ ] The master and animation share the same zero point, and the end truncation is numerically specified.
- [ ] Source assets and the previous version are fully backed up; the new version gets its own directory.
- [ ] Time budget/compute has been planned, with a sensible choice between local machine and server.
- [ ] `.renderenv`, Blender path, and dependency versions are verified.
- [ ] Windows/PowerShell/SSH quoting issues are handled through small scripts or base64 transmission.
- [ ] Rest-pose models for all three characters and the stage load correctly; bone names/materials/shape keys exist.
- [ ] No scripts or external models with unclear permissions are added; no credentials are printed or exposed.
- [ ] If using third-round physics, all `native_cloth`/`cloth_v*`/`soft_trial`/`drape_trial` dependencies are present.
- [ ] Decide up front between "reproducing the old version" and "adding a change", using the same frames as a baseline.
- [ ] Test segments cover at least idle/jump/occlusion/turn/close-up; select a complete chorus separately for portrait.
- [ ] Programmatic acceptance metrics, manual review views, and stopping thresholds are defined in advance.
- [ ] Expected filenames/job names/report names for each step are unambiguous.
- [ ] The committed delivery scope is complete: candidate verification, full song, three versions, reports, and archive are all included.
- [ ] Private assets and camera data do not go into a public repository.
- [ ] Staging and archive directories are separate; do not clear old results to "make room".
- [ ] While a long task is uninterrupted, carry it through to an acceptable result in one pass; interim updates should state only actual progress.
- [ ] When a new issue appears, record the reproduction frame, evidence, and impact before changing anything.
- [ ] Run self-checks on documents/links/hashes before handing anything to the user.

## 3. Stage Gates and Outputs

| Gate | Required output | If it fails |
|---|---|---|
| G0 Sampling | Consistent observations, coverage, missing-data statistics, source verification | Adjust scheduling/clip capture; do not skip missing data |
| G1 Motion | 60fps `motion.npz`, `骨骼验收.json`, original/half-speed review of key segments | Return to the corresponding solver/constraints; keep the original version |
| G2 Physics baseline | `physics.blend`, `physics.json`, cloth-test baseline | Check bone chains/weights/collisions and rebake |
| G3 Look and camera | Specified camera/material sample images, background checks, key frames | Recompute camera or materials without overwriting the previous version |
| G4 Small-scale trial | 4–20 frames / 480-frame performance/visual/quality table | Fix small samples before running the full song |
| G5 Server full song | 32-segment MP4+CSV, manifest, complete validation, hashes | Fill in only anomalous segments in a separate job |
| G6 Expression/physics enhancement candidate | Same-frame quantification + half-speed/local crops + limitations | Record failures, roll back, then run the full song again |
| G7 Three post-production versions | 01/02/03, audio, mesh table, acceptance JSON/record | Rerun the failed composite; do not claim completion |
| G8 Background/manual review | `spatial_review` table, contact sheets, normal-speed viewing | If abnormal, return to rendering/camera/compositing |
| G9 Portrait (if applicable) | New projection, advance checks, 3,043-frame segment, separate audio report | Return to portrait acceptance; do not substitute the main video |

## 4. Versions, Naming, and Archiving

### 4.1 Suggested Naming

```text
服务器渲染/<项目>_<变体>_<YYYYMMDD>_<HHMM>/
  manifest.txt              PID begin end core log
  start.txt / finish.txt    ISO时间
  SHA256SUMS                每段 MP4+CSV散列
  渲染/part_%04d_%04d.mp4
  渲染/part_%04d_%04d.csv
  交付/01_..._MMD最终版.mp4
  交付/02_..._左MMD右原片.mp4
  交付/03_..._右下角原片.mp4
  交付/全曲网格.csv
  交付/合成验收.json
  交付/验收记录.md
  交付/物理版说明.md / 竖屏版说明.md
  交付/主片抽帧.jpg / 局部抽查.jpg
  交付/交付.7z
```

Do not casually overwrite files whose paths are hard-coded in scripts (manifest, naming, full-song mesh table). Adding a date/job to the new version is the safest approach.

### 4.2 Version Retention Policy

- Leave `raw` observations/models untouched; keep `motion` recoverable each round; write `stage/physics` as new files; keep candidates separate from official outputs.
- Put trial results in a separate directory; record the round, parameter changes, numerical results, and visual conclusions in a summary table. Do not delete failed tables just because the final round is better.
- Make today's changes in a new directory, not in the previous delivery. If the version is under version control, run `git diff` after editing a script; otherwise copy the original script for backup and comparison.
- When migrating, bring only the verified data, licenses, and programs that are needed; delete incomplete weight downloads such as `.part/.retry`, but do not overwrite usable sources.

## 5. Copyable Progress Template

```text
[阶段] 动捕 / 骨解 / 物理 / 试片 / 排版 / 全曲 / 回传 / 合片 / 竖屏 / 验收
[完成证据] 已通过的段/帧范围、报告文件、哈希、耗时
[当前动作] 正在检查/修正的明确问题与最小范围
[下一节点] 要得到的具体输出和用哪个标准判断
[阻塞] 无 / 缺少的不可替代素材或权限（有则明确请求）
```

## 6. Delivery Note Template

```markdown
# 《复梦天使》···版本交付说明

## 规格
- 主片：分辨率、fps、总帧数、时长、编码、文件字节数
- 分屏版：布局、分隔线、原片比例、音轨
- 小窗版：位置、窗口大小、覆盖率、是否遮挡
- 竖屏：源区间、fps/尺寸、音频、字节数

## 本版改动
- 相对上版做了什么
- 参数/脚本/依赖版本

## 验收证据
- 逐帧时间戳/解码；全画面闪帧
- 音轨哈希与相关系数/采样偏移
- 物理网格指标（相对上次、统计口径）
- 背景运动补偿结果/有效窗口与未覆盖范围
- 人工抽帧与原速/半速观察

## 已知限制
- 残留穿模/动作不确定性/口型非逐字/画面抽查限制
- 镜头、原片、音乐的署名/使用/禁止二次配布要求

## 文件清单
- 主片/对照/竖屏/竖屏说明/抽帧/JSON/CSV/7z
- SHA-256与归档路径
```

## 7. Collaboration and Agent Handoff Template

When assigning work to another session or subagent, use the following structure:

```text
工作根：D:\MMD；只读输入：[]; 可写输出/new job：[]
任务目标：[]；完成条件（文件+验证数字+人眼检查）：[]
禁止：覆盖旧交付/改源工程/打印凭据/无关删除/未授权发布
从哪层开始：[]；不要重复在哪些已有产物上重算：[]
如果发现异常，先在小样本验证并回退，再汇报根因和结果
每次进度只报：阶段、已验证数字、当前改动、下一检查点
```

Do not end a long task merely because "the trial is done" or "the job has been submitted"; wait until the candidate passes, the full song is rendered, acceptance is complete, and all files are finished. When a user asks you not to pause for questions repeatedly, explain why only when the task truly requires their exclusively controlled resources/input, and continue autonomously with any decision you can make internally. Do not fabricate unseen external state.

## 8. Final Release Checklist

- [ ] The main video, both comparison versions, and portrait (if requested) all have final files outside temporary directories.
- [ ] Specifications agree across versions, full decode exits 0, and total frame counts and durations are exact.
- [ ] Full-picture flash-frame checks, audio/video sync, physics mesh summary, and local background checks are complete.
- [ ] Watch normal-speed samples, pausing frequently at high-risk frames; half-speed view and enlarged crops are for confirmation, not a cure-all.
- [ ] Put all residual failures and test boundaries in the notes; do not exaggerate with "perfect/no clipping".
- [ ] Clearly state attribution and redistribution boundaries for camera data, source video, music, and character assets.
- [ ] Recheck SHA-256 and file sizes; confirm the delivery archive opens with the correct paths; retain this version's scripts/dependencies for reproducibility.
- [ ] Only after completion, summarize for the user: results, directly openable links/paths, key numbers, limitations, and optional next steps that are not blockers.
