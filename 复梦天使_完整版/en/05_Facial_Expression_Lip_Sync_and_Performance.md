# Facial Expressions, Lip Sync, and the Performance Layer

## 1. Role in the Full Film

Expressions are not a 2D layer temporarily pasted on inside the renderer; they are written as keyframes by `final_face.py`, using the shape keys built into the three character source models' `皮肤_mesh` objects (about 71 per model). The main outputs are:

- `制作\原生60帧\最终交付\面部\face.npz`: curve data for the three character sets;
- `面\face.blend`: a Blender copy containing the facial animation;
- `面部\验证.json`: per-curve re-verification after writing back;
- `面部\voice.wav`: the vocal track extracted from the master using the separation model;
- `面部\分唱.csv`, `音节.csv`: the vocal-part assignment, syllables, and timing cues.

Whether the visual pipeline for the final server physics film references this version of the expressions should be checked consistently across the delivery chain: `制作\原生60帧\最终交付\面部\face.blend` is the project's facial experiment/final output, while `concert.blend` for the current server job `angel_cuff_final_1217_1607` comes from the earlier spatial final project. If re-exporting locally, first confirm in the target project whether the shape-key action is already present; do not assume that copying the file makes it take effect automatically.

## 2. `final_face_audio.py`: Separate the Vocals First

The input Chinese master `复梦天使_中文版.wav` is a stereo 48 kHz audio mix containing accompaniment. `final_face_audio.py`:

- uses FFmpeg to decode to f32le, stereo, 44.1 kHz;
- runs chunked STFT inference with the separation model `UVR-MDX-NET-Voc_FT.onnx` (inside the project directory, about 66.8 MB), with hop=1024, FFT size=7680, a Hann window, and an edge margin of 24 hops;
- supports `onnxruntime` on CPU and prefers DML if DirectML is available in the environment;
- writes `面部\voice.wav` (44.1 kHz) for subsequent vowel/energy analysis.

The current main `.renderenv` pip list shows no `onnxruntime`; the script adds `pose\rtm_lib` to `sys.path` (that directory contains the local onnxruntime). If moving to another machine produces `No module named onnxruntime`, install it in the original model/runtime environment or use the existing `voice.wav`. Do not mix a tool upgrade and a waveform-algorithm change in the same debugging pass.

## 3. `final_face.py`: From Curves to Shape Keys

`final_face.py` has two execution modes, selected with `'bpy' in sys.modules`:

1. **Pure Python**: read the vocals, vocal-part assignment table, and syllable table; generate 45 non-negative, finite, [0,1] curves (15 per character, for three characters); and write `face.npz`. The curves cover vowel opening/closing, width, and lip rounding; lip closure/transitions; blinking; brows; smiling; gaze direction; and so on. The vocal assignment and lyrics combine manual choreography settings with automatic phoneme fitting; they are not speech-recognition results.
2. **Blender mode**: after `import bpy`, read `face.npz`, identify the `ShapeKey` blocks of the three `皮肤_mesh` objects, write linear keyframes for the selected shape keys, and save `face.blend`.

Characters are distinguished by bone names:

| Character | Rest-pose identifying bone | Notes |
|---|---|---|
| A | `スカート_0_0` | Fitted-skirt character; the dedicated skirt/sleeve fitting correction also uses this class as its key |
| B | `Ctr_L_SkirtA_01` | Coat-skirt character |
| C | Remaining character, the main dancer/other set | Must have the `まばたき` key block |

Saving and verification:

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$py = '.\.renderenv\Scripts\python.exe'
$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'

# 已有面部数据的日常工作流
& $py -B 制作工具\final_face_audio.py
& $py -B 制作工具\final_face.py

# 第一行需在已打开/选定的60fps皮肤工程中执行，实际输入路径按需改脚本
& $bt -b '你的60fps源工程.blend' --python-exit-code 1 -P 制作工具\final_face.py

# 验证 face.blend 中的15×3条曲线和值域
& $bt -b '制作\原生60帧\最终交付\面部\face.blend' --python-exit-code 1 `
  -P 制作工具\final_face.py -- --verify
```

Mode prerequisites:

- The source scene must be 60 fps, and the frame range must correspond to 0..11445 according to `source_frames` or the scene range (following the script logic);
- There must be no existing action affecting the same shape keys; otherwise the script raises `Existing shape animation`. Merge or clear the conflict first rather than ignoring it;
- `--verify` checks all 15 curves per character frame by frame with error <1e-5, and temporarily writes non-zero peak values for `あ`, `まばたき`, and 口角上げ. It then checks evaluated mesh vertex displacement to verify that the shape keys really drive the correct object, and outputs `验证.json`;
- Each set's shape-key names and order must genuinely match the model. Do not force the same Weight name onto different game models.

## 4. Relationship to Skeleton and Clothing

- Shape keys are pre-skinning/mesh-local deformation. During subsequent rendering they still follow the original skin weights with movement of the head bone and body; expressions and bones both remain at 60 fps.
- `final_look.py` handles color/brightness separately for `目/目光/目光2`, `齿`, `口/舌`, `顔`, etc. When shape keys open, the perceived lighting at the eye and mouth positions is still determined by the shader, not by texture switching.
- After modifying the mouth shape or blink, recheck highlights/face shadows, excessively dark closed eyes, and tooth/tongue colors, especially in close-up shots.
- `final_face_audio.py` and acoustic fitting provide only the lip-sync data layer; for final approval, still manually review key lyrics, chorus/unison assignments, and blink rhythm. The earlier statement in the documentation of "46 segments, 340 syllables" refers to the automatic fitting schedule and does not mean that every word and frame received professional voice-over review.
- Optimizing facial geometry will not automatically fix clipping in the body or cuffs; conversely, body physics cannot replace facial expressions.

## 5. A Finer Performance Check

1. Pick three time points each from the opening, the first verse, around 1:20, the chorus, the close-ups at 2:30–2:50, and the curtain call;
2. Watch at least one close-up of every character, not only the center lead dancer. When eyes close, the mouth opens, or the character smiles, the eye/brow/tooth/tongue materials must show no anomalies;
3. During rapid head turns, the eyes must not "drift like a pasted decal"; when bangs cover the eyes, no glitched white patch or inverted expression should show through;
4. Lip sync can be simplified outside close-ups, but a large close-up holding on a vowel should look reasonable; avoid continuous mechanical mouth opening during pauses/interludes;
5. If later revising word by word, preferably build a correction table first: timecode, frame, character, lyric, target phoneme, and adjusted curve. Keep the original automatic version for comparison and do not overwrite the source data;
6. Model output only proves that the shape keys and curves exist; the final judgment still rests on watching at normal or half speed inside the camera view.

## 6. Backup and Migration

- Files that need to be carried along: `最终交付\面部\face.npz`, `face.blend`, the verification JSON, `voice.wav`, `分唱.csv`, `音节.csv`, and the model `UVR-MDX-NET-Voc_FT.onnx` (only with local authorization).
- Copying only `face.npz` into a new Blender project does not make it take effect automatically; it must be remapped to the correct character `皮肤_mesh` shape keys. A rendered video alone cannot be used to edit lip sync.
- Do not write an unverified new shape-key list into the existing final save path. `final_face.py` outputs to the old `最终交付\面部` by default; change `OUT` before reuse to avoid overwriting old data.
