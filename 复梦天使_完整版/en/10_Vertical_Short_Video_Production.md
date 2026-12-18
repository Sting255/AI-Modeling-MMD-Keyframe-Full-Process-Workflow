# Vertical Short-Video Production

## 1. Output Target and Why It Is Re-rendered

The user requested a vertical version suitable for Douyin and Xiaohongshu; it does not need to replace the complete three-version main delivery. The final output is 1080×1920, 9:16, 60 fps, H.264 High, AAC-LC 48 kHz stereo, approximately 50.72 seconds long.

The 1920×1080 picture cannot simply be center-cropped to 9:16: this dance is a three-person lateral performance, so direct cropping would cut off the performers on both sides, and solo close-ups might also not be centered. The approach is to solve for a new 9:16 camera from the native motion and the third-pass physics version, re-render 3,043 frames on the server, then transfer them back and mux the audio.

## 2. Segment Selection

- Blender 1-based final-video frames: **8,073–11,115** inclusive, 3,043 frames total.
- Original-video 0-based indices: 8,072–11,114.
- Audio time `134.533333 s` (2:14.5333), duration `3,043/60 = 50.716667 s`, end boundary approximately 3:05.25.
- This is the second complete chorus (including the lead-in, group dance, lead performer's visual highlight, and closing), making a more satisfying complete viewing than cutting together scattered climaxes.
- The shared Chinese master is used without speed-up or slow motion to preserve synchronization.

## 3. Vertical Projection Solve

Code: `制作工具\portrait_camera.py`, with inputs `制作\原生60帧\空间运镜版\camera.npz`, `motion.npz`, and the two-/three-person geometry `geometry()`.

### 3.1 Shot Sequence

The frames here are internal 0-based samples and differ by 1 from the 1-based frames in the final video:

| Internal interval | Subject | Type |
|---|---|---|
| 8072–8114 | actor 1 | Lead performer close-up |
| 8114–8599 | three-person group | Group dance in 9:16 |
| 8599–8864 | actor 1 | Close-up |
| 8864–9046 | three-person group | Push/pull and performance build |
| 9046–9086 | actor 0 | Left-side beat close-up |
| 9086–9126 | actor 2 | Close-up on the other side |
| 9126–9746 | three-person group | Continuous group dance |
| 9746–9946 | actor 2 | Close-up |
| 9946–10102 | actor 0 | Close-up |
| 10102–10302 | actor 1 | Close-up |
| 10302–10696 | three-person group | Slightly wider full shot, FOV gradually narrows from 1.15 |
| 10696–11446 | three-person group | Closing section (only rendered through 11115 in the final) |

`actor 1` is the character index with the strongest initiative for short close-ups, and `0/2` are the two sides; verify this in code using `geometry` or model metadata rather than guessing from the viewer's perspective.

### 3.2 Composition Math

- Preserve the reference spatial camera's per-frame rotation basis (right, up, back) instead of creating an entirely new orbital animation.
- Group dance: use the bounding box of the three heads and hand/arm extremes, set the eye point from the smoothed head-group center; compute the horizontal/vertical projection extents of heads and hands, and choose distance/FOV so all three fit inside the 9:16 safe frame; smooth the transitions between major phases. Segments 10302 and 10696 include intentional near/far variation.
- Solo shots: use the smoothed center of the head, pull the eye point back by approximately 2.25 (short close-up) or 3.0+ proportional distance; offset the projected head center downward by approximately 0.236/0.405 so the chest, shoulders, and gestures are framed together; add a slight push-in and avoid having the top of the head touch the frame edge.
- Save `projection[帧]` (4×4) and `eye[帧]` to `portrait.npz`. Because this is not a Blender camera object, these matrices drive the projection while the eye points are also supplied for shaders and lighting positions.
- `concert.py` reads `--portrait`: the width and height change from 1920×1080 to 1080×1920, and rendering uses the custom matrices rather than Blender's camera `calc_matrix_camera`.

### 3.3 Generation/Preview

```powershell
$env:PYTHONUTF8 = '1'
& .\.renderenv\Scripts\python.exe -B 制作工具\portrait_camera.py `
  '服务器渲染\angel_vertical1217\portrait.npz'

$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'
& $bt -b '制作\原生60帧\空间运镜版\空间运镜.blend' --python-exit-code 1 `
  -P 制作工具\concert.py -- --egl --cpu-encode --toon --final --trim-curtain `
  --drape-trial --refit-cuff --portrait --camera-preview --clip-dir '预览目录'
```

Actual previews on the server do not require `--cpu-encode --egl`, or adjust these flags to suit the machine; inspect key frames 8073, 8115, 8235, 8510, 8620, 8790, 8930, 9060, 9100, 9130, 9500, 9730, 9781, 9990, 10140, 10430, 10790, 11200, and 11446 (1-based in the final video) for headwear, feet, hands, and all three performers remaining in frame. Do not render the entire song from the beginning immediately.

## 4. Server Rendering

- Job `angel_vertical_final1217`, with an independent working directory; copy `concert.blend`, `assets`, `materials.json`, `portrait.npz`, and the matching `tools`; `launch` adds `--portrait` on top of the physics version.
- 32 processes covering 8,073–11,115, 3,043 frames in total, with segment boundaries divided approximately evenly across all 32; each segment outputs `part_<begin>_<end>.mp4/.csv`.
- Started 2026-12-17 18:34:08, finished validation 18:57:32, approximately 23 minutes 24 seconds.
- Check each segment for frame count `end-begin+1` and CSV coverage of every character on every frame (row count `3×frames+1`); hashes and files are returned to local `服务器渲染\angel_vertical_final1217\渲染`.

The vertical `launch` inherits `--audit` and also writes CSVs for pre-mux validation; do not skip the CSV checks just because the video is short.

## 5. Concatenation and Audio

`制作工具\make_vertical_delivery.py`:

1. Finds `渲染/part_*.mp4` under `FOLDER='服务器渲染/angel_vertical_final1217'` and sorts them by the integer first-frame number in each filename.
2. Verifies the first frame is 8,073, coverage is continuous through 11,115, and each segment CSV has exactly `3*frames` rows.
3. Writes a concat list and uses ffmpeg `-f concat -safe 0 -i ... -c copy -movflags +faststart` to concatenate the silent full video.
4. Extracts the master from `-ss 134.533333333 -t 50.716666667` (the script actually uses `.9f`) at 48k/2 channels, encodes AAC 320k, and writes a temporary m4a.
5. Remuxes with `-map 0:v:0 -map 1:a:0 -c:v copy -c:a copy -movflags +faststart`; mtime is correct and no intermediate video is left behind.
6. Outputs `复梦天使_竖屏短视频.mp4`, 119,574,212 bytes.

```powershell
$env:PYTHONUTF8 = '1'
& .\.renderenv\Scripts\python.exe -B 制作工具\make_vertical_delivery.py
```

`make_vertical_delivery.py` hard-codes FOLDER, the source master, and the first/last frame boundaries; when reusing it for another episode, change these and the `portrait_camera` shots list; do not force the 16:9 layout from `final_mux.py` onto a vertical video.

## 6. Vertical Acceptance Results

- `check_timing(path,3043,60,'1080x1920')`: PTS is continuous at 60 fps, with no missing or extra frames.
- `inspect_video(path,[0,3043])`: whole-frame black/white/short-flicker results are `[]`.
- `ffmpeg -hide_banner -i`: H.264 High, yuv420p, 1080×1920, 60 fps, AAC-LC 48k stereo; duration approximately 50.72 s.
- Audio-video alignment spot check: compare the first 6 seconds as 48 kHz mono (video starts at 0, master starts at 134.533333 s); the maximum correlation is `0.999969` at lag 0 samples, and it decreases when shifted. The lower `0.947` correlation at 16 kHz comes from sampling/filtering differences and is not evidence of an offset.
- Frame grabs in `竖屏抽帧.jpg` cover frames 0, 120, 121, 506, 507, 508, 1200, 1800, 2400, 2800, 3000, 3042, and others, verifying the start/end, cuts, group dances, and close-ups.
- Assets: `竖屏版说明.md`, `竖屏首帧.jpg`, `竖屏抽帧.jpg`, plus the original segments, manifest, and SHA values.

## 7. Notes for Subsequent Vertical Iterations

- If you want to reserve top/bottom space for platform UI, use a 4:5 safe frame and adjust the projection separately rather than merely adding black bars at output; platform UI occlusion is outside this project's test scope.
- Clothing physics is inherited from the third-pass original delivery; cloth was not recalculated separately for 9:16. When the new camera angle changes the viewpoint, additionally inspect cuffs, skirt hem, reflections, and the stage edge.
- The original vertical segment is not a loop of the whole-song chorus and does not generate repeated signal; changing the time window necessarily requires recalculating the audio offset, segment count, portrait shots, and delivery notes.
