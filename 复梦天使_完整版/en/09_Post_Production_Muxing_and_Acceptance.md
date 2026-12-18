# Post-Production Muxing and Final Acceptance

## 1. Inputs That Must Be Confirmed Before Muxing

Final muxing requires only one consistent set of sources below and does not start local Blender:

| Input | Path/Requirement |
|---|---|
| Segmented video | `服务器渲染\<job>\渲染\part_<begin>_<end>.mp4`, silent H.264 per segment, typically 1080p60 |
| Segmented meshes | `.csv` files with the same prefix, one row per person per frame, produced by `--audit` |
| Segment manifest | `<job>\manifest.txt`, whose first two columns are the integers `begin end` |
| Original video | `动作参考\*35683241822.mp4`, used for the right side of the split screen or for the picture-in-picture window; `final_mux.py` locates it internally using a fixed glob |
| Subtitles/other assets | If post-production is done separately; the final videos in this project have no burned-in subtitles, and shot notes/covers are stored separately |
| Chinese master audio | `制作\动作\第十版\复梦天使_中文版.wav`, 48 kHz, stereo |

`final_mux.py` can be reused for other jobs, but its fixed constants (`SOURCE`, `MASTER`, `BASE`, `NAMES`, `LAYOUT`, `SIZE`) must be changed first. It expects `work_dir/渲染`, not `render`; after downloading, rename the directory, or use one consistent directory naming convention from the start of a new job.

## 2. Three Outputs and Layouts

| File | Frame size | Rules |
|---|---|---|
| `01_复梦天使_MMD最终版.mp4` | 1920×1080 | Full-screen MMD in the main picture; video stream is concatenated and stream-copied, AAC 320k audio track, faststart |
| `02_复梦天使_左MMD右原片.mp4` | 3840×1080 | Left 1920×1080 MMD, right 1920×1080 live-action original; vertical separator approximately 2 px wide, dark and semi-transparent; BT.709 H.264 |
| `03_复梦天使_右下角原片.mp4` | 1920×1080 | Full-frame MMD; bottom-right picture-in-picture original scaled to 768×432 at `(1128,624)`; placed over a dark semi-transparent frame at `(1122,618,780×444)`, covering approximately 16% of the picture; may cover part of the right-side feet |

`LAYOUT` filter names: `[left][right]hstack` produces `[wide]`; a canvas of the main picture plus a small-original overlay produces `[pip]`. The main-picture pipe comparison must exclude the picture-in-picture window and border region so the PIP is not matched against the full-screen thumbnail. The small window occupies about 16% of the picture, within the planned 15–20% range, ensuring that action details remain visible without covering most of the main stage.

## 3. Muxing Command and Generated Artifacts

```powershell
$env:PYTHONUTF8 = '1'
$job = '服务器渲染\angel_cuff_final_1217_1607'
& .\.renderenv\Scripts\python.exe -B 制作工具\final_mux.py `
  --work-dir (Resolve-Path $job).Path --manifest "$job\manifest.txt"
```

Local final muxing is slower than the transfer back because it must read every frame, re-encode both layouts, and inspect every frame. To check progress, see whether `02_*`/`03_*` is still being decoded by ffmpeg; the working temporary directory `交付\tmpXXXX` is a normal staging area, and its contents are renamed to their final names after success.

Generated artifacts (on success):

- The three MP4 versions;
- `交付\全曲网格.csv`: 34,338 merged and sorted character mesh records, with the original tables and verification;
- `交付\合成验收.json`: structure, audio tracks, and per-video validation;
- `交付\验收记录.md`: a human-readable summary;
- `交付\master.m4a`, `segments.txt` (intermediate audio/concatenation lists), with other working files cleaned up.

If it fails midway, check `最近失败.json` or the exception stack; do not treat files in the temporary directory as final. The current final output has already passed acceptance, so there is no need to run muxing again.

## 4. How the Program Checks Internally

### 4.1 Manifest and Frame Segments

- `inputs()` reads the first two integers on each line of the manifest, sorts them, and requires the sequence to start at 1, satisfy `end >= start` for every segment, satisfy `start = prev_end+1` between consecutive segments, and end with `end=COUNT=11446`; duplicates or gaps are rejected.
- `check_timing()` reads the video packets/streams: the timebase in stream-copy mode must give a first-to-last-frame timestamp of approximately `index/60` seconds per frame (tolerance 1/2000), and the frame count and dimensions must match.
- Segments are located by `part_<begin>_<end>.mp4/.csv`; the CSVs must provide full coverage for three characters per frame across all 11,446 frames with no duplicates.

### 4.2 Step-by-Step Validation of the Three Versions

1. The output stream must be h264, yuv420p, tv, bt709, progressive, 60 fps (the literal wording checked may differ between encoders).
2. For all three versions, decoded low-resolution thumbnails are compared with the expected result: 01 against the concatenated main video; the left half of 02 against the main video and the right half against the original; 03 excluding the small window against the main video and, within the small-window region, against the scaled original.
3. `inspect_video` measures low-dimensional luminance for every frame across the entire video, as well as black/white frames and short-lived bipolar rebounds in adjacent-frame luminance; this is a whole-frame class flicker check.
4. Audio `sound()` decodes 48 kHz, stereo f32 PCM; the three versions are checked against the same master duration after truncation and verified by SHA-256 to have identical decoded PCM; segmented correlation coefficients are also checked against the master.
5. After validation passes, the files are moved into the `交付` directory and the results are written.

Fields to read in `合成验收.json`:

- `frames`, `fps`, `actor_frames`, `segments`, `audio_samples`;
- `mesh`: for each item, `total`, `nonzero`, `peak`, `frame`, `actor`;
- `videos[filename]`: `stream`, `audio` (PCM SHA, correlation coefficient, etc.), `flash_frames0`, MMD/original matching results;
- `encoder` (which CPU/NVENC scheme was actually used).

### 4.3 Actual Audio Verification Numbers

- The master has 800 samples per frame (48 kHz/60), for 9,156,800 effective samples per channel over the whole song.
- AAC encoding adds priming/padding, so decoded data can be approximately 1024 samples longer than the source; do not judge correctness by exact equality or direct sample count; the final batch report documents approximately 832 samples of tail padding.
- Correlating equal-length prefixes of the master and decoded audio gives a minimum correlation coefficient of **0.99695** across the final three versions.
- The three versions share the same master and have identical decoded PCM hashes. If a vertical cut is made separately later, do not use the main video's hash as the vertical video's hash.

## 5. Local Background Checks and Manual Acceptance

Passing the whole-frame check does not check subtle background flicker of the kind seen at 2:43.

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = '制作工具'
& .\.renderenv\Scripts\python.exe -B -c `
  "from pathlib import Path; from spatial_review import review; f=Path('服务器渲染/angel_cuff_final_1217_1607/交付'); review(next(f.glob('01_*.mp4')), f/'亮度.csv', 1)"
```

Results:

- Approximately 11,412 three-frame background windows, of which 178 have no valid samples; those cannot be treated as flicker-free;
- The old dark band at 2:43 (approximately 162.7 seconds in the original) does not reproduce on recheck; the interpretation of peaks in `亮度.csv` can differ because of camera recomputation and changed background structure, so use the final table as authoritative;
- For strong peaks, inspect neighboring frames and crops to distinguish a character's tail or hair tips sweeping across the background from flicker in the screen itself; the final check shows hair-tip/tail motion around frames 10,541 and 9,784, while the old dark-band positions 10,759/10,333 do not reproduce;
- Frame grabs must inspect the first frame, jump takeoff, the rising phrase of the freeze melody, close-ups, stacked/overlapping positions, 2:43, and the final frame; watch the whole video at normal speed to judge feel, and use half-speed playback or local enlargements to inspect exact magnitude.

## 6. Final Delivery Acceptance Conclusion

| Item | Final status |
|---|---|
| Main video frame count/resolution/duration | 11,446 frames, 1920×1080, 60 fps, approximately 190.767 seconds |
| Left/right split screen / picture-in-picture | 3840×1080, 1920×1080, likewise 11,446 frames/60 fps |
| File sizes | 440,482,109 / 1,773,166,688 / 910,396,165 bytes |
| Whole-frame flicker/black/white frames | None detected in any of the three versions; `flash_frames0=[]` |
| Audio consistency/sync across three versions | Identical decoded PCM SHA; minimum correlation 0.99695 |
| Main-video mesh metrics for the theme song | Character global/low regions: zero new instances for palms, low region, and some cuffs; self-intersections, sleeve-arm, and inner-layer counts fell substantially versus the original, but residual issues remain, including 14 paired-palm pairs and similar cases |
| Manual frame grabs | `主片抽帧.jpg`, `局部抽查.jpg`, and others cover the main checkpoints; they do not replace watching the full video |
| Background | 2:43/the old dark band rechecked; 178 no-sample windows and areas not covered by local detection are disclosed |

## 7. Common Issues

- **Missing/overlapping frames**: check whether the manifest contains rows from an old version or directories were mixed; fix the manifest or use a new job, and never skip gaps.
- **Resolution/frame-rate validation failure**: check whether `launch` was accidentally changed to preview mode or reused old segments; when `ffprobe` is unavailable, use ffmpeg output for checks, and do not attribute encoding errors to the display.
- **01 audio is OK but 02/03 differ**: check encoder fallback and filter versions; do not test only the main video.
- **Whole video sounds slow/fast**: check the 48k master samples, AAC priming, and the one-frame difference between starting at frame 1 and frame 0; do not conclude based on “it sounds about right” by ear.
- **Subtitles/graphic design**: the current pipeline does not burn in subtitles; if added, treat it as a new version requiring independent validation, and do not overwrite the already-verified original version.
