$directory = $PSScriptRoot
$env:TEMP = $directory
$env:TMP = $directory
& .\制作工具\blender-5.2.3-windows-x64\blender.exe -b 制作/复梦天使_全曲_60fps.blend --python-exit-code 1 -P "$directory/check.py" -- @args > "$directory/$($args[0]).log"
Get-Content "$directory/$($args[0]).log" -Tail 12
exit $LASTEXITCODE
