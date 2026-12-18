# Server Computing and Operations

## 1. Architecture and Access Boundaries

The private Linux server is used for official rendering, so the local D drive does not occupy the GPU for long periods. Connection goes from local PowerShell through the OpenSSH alias `YOUR_SSH_HOST`; after administrator login, execution drops privileges to `mmdrender`, and render files and logs belong to that account. The project stores no SSH keys, passwords, or login cookies. System services and other users' processes are left untouched.

Shared server environment under `/mnt/blander`:

| Item | Verified configuration |
|---|---|
| CPU | Dual-socket Intel Xeon Gold 6226R, 32 physical cores / 64 logical threads |
| Memory/disk | About 503 GiB RAM; `/mnt` NVMe about 3.5T (about 2T free on 2026-12-17) |
| GPU | No discrete GPU; Mesa llvmpipe (LLVM 12.0.0, 256-bit) software EGL |
| Main software | Blender 5.2.3 LTS, Python 3.13 (server environment), ModernGL 5.13.0, glcontext 3.2.0, Pillow 13.0.0, FFmpeg 9.0.2, libx264 |
| Directories | `env/` runtime environment, `cache/` offline cache, `home/`, `tmp/`, `projects/`, `logs/`, `bin/` |

Capabilities and limits: CPU parallelism is well suited to this project's software rasterization; do not infer local GPU speed from it. Rendering is still software computation, and `--ss` 4× MSAA and `--audit` are very expensive.

## 2. Preflight Checks

```powershell
@'
set -eu
cd /mnt/blander
id
uptime
free -h
df -h .
nproc
lscpu -e=CPU,CORE,NODE
ps -u mmdrender -o pid,etime,pcpu,rss,args
bin/mmd-render --check
'@ | ssh -o BatchMode=yes -o StrictHostKeyChecking=yes YOUR_SSH_HOST 'tr -d "\r" | runuser -u mmdrender -- bash -s'
```

- `id` should be the low-privilege render account; `--check` returns the current UID and `llvmpipe`, with exit code 0.
- Before submitting, check that available memory can accommodate about 170 GiB plus operational headroom, along with disk and CPU load; once all 32 processes are running, do not casually add more.
- Check whether old jobs are still running; never `pkill blender` or reuse someone else's job directory.
- Windows line endings passed over SSH cause errors on Linux; uniformly apply `tr -d "\r"`. For complex scripts containing Chinese characters or quotes, prefer writing a script or transferring a single file rather than stuffing everything into a long argument.

## 3. Exporting the Local Project

Rendering does not require installing all local MMD add-ons on the server; export a standalone project that can be read reliably:

```powershell
$bt = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'
& $bt -b '制作\原生60帧\空间运镜版\空间运镜.blend' --python-exit-code 1 `
  -P 制作工具\server_bundle.py -- '你的新任务导出目录'
```

`server_bundle.py` does three things:

1. Copies image external files to `assets/`, named by content SHA-256, and rewrites their paths to relative `assets/` paths;
2. Reads `mmd_material.alpha/diffuse_color` from each `_mesh` material and writes `materials.json`;
3. Saves a copy as `concert.blend` (without remapping relative paths) and does not modify the original project.

The job directory should contain `concert.blend`, `materials.json`, `assets/`, `tools/`, and `launch`; it applies only to compatible native 60 fps projects with three skeletons and baked physics. When changing skeletons/versions, render test frames first.

## 4. Project Directory, Flags, and Dependencies

Using the final job as an example:

```text
/mnt/blander/projects/angel_cuff_final_1217_1607/
  concert.blend  -> 共享工程/独立副本
  assets/  materials.json  tools/
  launch
  render/part_0001_0357.mp4 + .csv
  start.txt  finish.txt  manifest.txt  SHA256SUMS
```

The final physics version's `launch` (current directory `$PWD`):

```bash
exec nice -n 10 "$blender" -b "$PWD/concert.blend" -t 4 \
  --python-use-system-env --python-exit-code 1 \
  -P "$PWD/tools/concert.py" -- \
  --egl --cpu-encode --toon --final --trim-curtain \
  --drape-trial --refit-cuff --ss --audit \
  --movie "$2" "$3" --clip-dir "$PWD/render"
```

Required `tools` include at least `concert.py`, `final_look.py`, `native_cloth.py`, `cloth_v3/10/11/15/16/17.py`, `soft_trial.py`, `drape_trial.py`, and the older `dance_physics.py` (relied on by the physics bake report and used by the renderer as needed), plus `native_cloth_check.py` (used by `--audit`). The vertical job additionally has `portrait_camera.py`, `portrait.npz`, and `--portrait`.

The generic `bin/mmd-render <project> <first> <last>` serves the old `projects/angel`; its arguments are fixed inside the script and it does not automatically accept `--drape-trial`. New jobs must use a `launch` matching the final parameters; do not just change the job name.

## 5. Submitting 32 Processes and Managing Resources

```bash
count=$((last-first+1))
begin=$((first+worker*count/workers))
end=$((first+(worker+1)*count/workers-1))
core=$((worker/2+16*(worker%2)))
LP_NUM_THREADS=2 nohup taskset -c "$core,$((core+32))" \
  ./launch "$job" "$begin" "$end" >"$begin.log" 2>&1 </dev/null &
echo "$! $begin $end $core $begin.log" >>manifest.txt
```

- There are 32 physical cores; each worker is pinned to a pair of same-core logical threads, `core` and `core+32`. Each Blender process uses `LP_NUM_THREADS=2`; do not blindly launch 64.
- Both the first and last frames are inclusive; the 32 segments should cover the full film or selected vertical interval with no gaps or overlaps. The script uses a same-directory lock to prevent duplicate launches of identical ranges; different directories still require manual checking.
- Physics and vertical versions use `--audit` to generate `part_<begin>_<end>.csv`, with three rows of character data per frame; rendered segment videos are silent H.264.
- Before official submission, test key positions with 4–20 frames, checking frame count, composition, and consistency with same-version local output; then run the full song.
- `start.txt`/`finish.txt` record ISO local time; `manifest.txt` has one `PID begin end core log` record per line.

## 6. Monitoring, Failures, and Recovery

```bash
cd /mnt/blander/projects/<job>
date
grep -l '^Elapsed ' [0-9]*.log | wc -l
grep -L '^Elapsed ' [0-9]*.log | xargs -r tail -3
grep -HE 'Traceback|Error|failed' [0-9]*.log | tail -20
ps -u mmdrender -o pid,etime,pcpu,rss,args | head
```

- A submitted PID does not mean an image was produced; `Rendered <frame> elapsed ...` is progress. Every segment should have `Elapsed`, but you still need per-segment decoding and CSV checks before declaring success.
- If SSH disconnects, `nohup` processes can keep running; upon reconnecting, inspect `manifest`, logs, and processes first; do not resubmit.
- For an abnormal segment, locate the cause first: wrong arguments or missing `tools` files usually fail immediately at the start; memory/disk exhaustion or an individual-frame error occurs mid-run. Retry only the failed range, ideally in a new job directory to preserve the original logs, rather than overwriting successful segments.
- Do not modify the same project, tools, master, or source directory during rendering; do not delete existing episodes or services.

## 7. Completion Verification and Transfer

### 7.1 Per-Segment Checks on the Server

```bash
while read -r pid begin end core log; do
  printf -v stem 'render/part_%04d_%04d' "$begin" "$end"
  frames=$(../../bin/ffmpeg -nostdin -v error -xerror -threads 2 \
    -i "$stem.mp4" -progress pipe:1 -f null - \
    | awk -F= '/^frame=/{value=$2} END{print value}')
  [[ $frames == $((end-begin+1)) ]]
  [[ $(wc -l < "$stem.csv") == $((3*frames+1)) ]]
  sha256sum "$stem.csv" "$stem.mp4"
done <manifest.txt >SHA256SUMS
```

Confirm that all processes have exited, logs contain no Traceback/Error, each video segment's frame count equals `end-begin+1`, the CSV row count is `3×帧数+1` (including the header), and mesh fields are finite and non-negative. Finally record `finish.txt`.

### 7.2 Transfer, Hashing, and Local Organization

```powershell
$job = '实际任务名'
New-Item -ItemType Directory -Force -Path "服务器渲染\$job" | Out-Null
foreach ($item in 'SHA256SUMS','manifest.txt','start.txt','finish.txt','render') {
  scp -q -o BatchMode=yes -o StrictHostKeyChecking=yes -r "YOUR_SSH_HOST:/mnt/blander/projects/$job/$item" "服务器渲染\$job"
}
```

Verify each file (filenames may contain Chinese characters; do not crudely split on spaces):

```powershell
foreach ($line in Get-Content "服务器渲染\$job\SHA256SUMS") {
  if ($line -notmatch '^([0-9a-fA-F]{64})\s+(.+)$') { throw "坏行：$line" }
  $path = Join-Path "服务器渲染\$job" $Matches[2]
  if ((Get-FileHash -LiteralPath $path).Hash -ne $Matches[1].ToUpper()) { throw $path }
}
```

Locally, rename the downloaded `render` directory uniformly to `渲染` before giving it to `final_mux.py`; alternatively arrange for it to land in `渲染` before download. Do not leave two identically named directories causing confusion.

## 8. Actual Jobs and Timings

| Item | Value |
|---|---|
| First-round server spatial camera | `angel_final_20261217_140144`, 47 min 14 sec; dark bands/flicker were found and further fixes followed, so this is not the final version |
| Third-round full-song physics | `angel_cuff_final_1217_1607`, 2026-12-17 16:07:35 → 17:16:16, about 68 min 41 sec |
| Vertical second chorus | `angel_vertical_final1217`, 18:34:08 → 18:57:32, about 23 min 24 sec, 3,043 frames |
| Three rounds of short physics trials | `angel_soft1217`, `angel_drape1217`, `angel_cuff1217`, each with 4 sections and 480 frames in total, to avoid wasting a full-song run first |
| Server disk | Returned and retained in the local job; additionally compressed as `交付.7z` for archiving |

The background job's system Python/ModernGL has nothing to do with synchronization of the D drive; local compositing/verification runs after server rendering finishes. Do not start local Blender while waiting on the server and waste the desktop foreground.
