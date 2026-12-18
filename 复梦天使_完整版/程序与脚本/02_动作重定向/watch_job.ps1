param(
    [Parameter(Mandatory = $true)][string]$JobId,
    [int]$IntervalSeconds = 20,
    [int]$TimeoutMinutes = 180
)

# Polls one FlowHMR job through MCP and prints a line whenever the visible state changes.
# Exits when the job reaches a state that needs a decision or has finished.

$ErrorActionPreference = 'Stop'
$client = Join-Path $PSScriptRoot 'mcp_call.mjs'
$deadline = (Get-Date).AddMinutes($TimeoutMinutes)
$last = ''

while ((Get-Date) -lt $deadline) {
    $raw = node $client flowhmr_get_job ('{"job_id":"' + $JobId + '"}')
    if ($LASTEXITCODE -ne 0) {
        Write-Output "$(Get-Date -Format 'HH:mm:ss') poll failed: $raw"
        Start-Sleep -Seconds $IntervalSeconds
        continue
    }
    $job = $raw | ConvertFrom-Json
    $stage = ($job.stages | ForEach-Object { "$($_.name):$($_.status):$($_.progress)" }) -join ' '
    $line = "$($job.status) | $($job.message) | $stage"
    if ($line -ne $last) {
        Write-Output "$(Get-Date -Format 'HH:mm:ss') $line"
        $last = $line
    }
    if ($job.status -in @('waiting_user', 'done', 'failed', 'cancelled')) {
        Write-Output "$(Get-Date -Format 'HH:mm:ss') reached $($job.status)"
        exit 0
    }
    Start-Sleep -Seconds $IntervalSeconds
}
Write-Output "$(Get-Date -Format 'HH:mm:ss') timeout"
