param([int]$CaptureProcess)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$full = '制作\原生60帧\全曲'
$python = '.\.renderenv\Scripts\python.exe'
$blender = '.\制作工具\blender-5.2.3-windows-x64\blender.exe'
if ($CaptureProcess -and (Get-Process -Id $CaptureProcess -ErrorAction SilentlyContinue)) {
    Wait-Process -Id $CaptureProcess
}
if (!(Test-Path -LiteralPath "$full\dense70.npz")) { throw '三维采集尚未完成' }
& $python -B 制作工具/native_motion.py --full
if ($LASTEXITCODE) { throw '动作求解失败' }
& $python -B 制作工具/native_metrics.py --full
if ($LASTEXITCODE) { throw '骨骼验收失败' }
& $blender -b --python-exit-code 1 -P 制作工具/native_stage.py -- --full
if ($LASTEXITCODE) { throw '舞台装配失败' }
& $blender -b "$full\stage.blend" --python-exit-code 1 -P 制作工具/concert.py -- --toon --small 1 180 480 1350 2046 3050 3820 4410 5310 6120 6991 7530 8680 9600 10500 11040 11446 --clip-dir "$full\固定机位"
if ($LASTEXITCODE) { throw '固定机位抽查失败' }
