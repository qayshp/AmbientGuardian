<#
Summarize only documented Portal tags and known marker families. No raw log
messages, device identifiers or observation timestamps are written.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Serial,
    [string]$Adb = 'adb',
    [ValidateRange(1, 600)][int]$Seconds = 70
)
$ErrorActionPreference = 'Stop'
$tags = 'PresenceManager:I aloha.CameraServiceController:I aloha.TrackAndHoldAiDirectorDefaultNudgeMovement:I'
$families = [ordered]@{
    Notify = 'Notify people presence|onNotifyPresence presence updated'
    Tracking = 'Forcing fast track movement|boundaryViolatedPct'
    Brake = 'Forcing brake movement'
}
$ringMatches = 0
$newest = $null
& $Adb -s $Serial shell "logcat -d -v epoch -s $tags" | ForEach-Object {
    if ($_ -match ($families.Values -join '|')) {
        $ringMatches++
        if ($_ -match '^\s*(\d+)\.\d+\s') { $newest = [long]$Matches[1] }
    }
}
if ($LASTEXITCODE -ne 0) { throw 'Cannot read selected log tags with this ADB connection.' }
$start = [long](& $Adb -s $Serial shell 'date +%s')
$counts = @{Notify = 0; Tracking = 0; Brake = 0}
# -T 1 may emit the final buffered record. Require a timestamp at or after
# the start so old data cannot masquerade as a new marker in this window.
& $Adb -s $Serial shell "timeout $Seconds logcat -T 1 -v epoch -s $tags" | ForEach-Object {
    if ($_ -match '^\s*(\d+)\.\d+\s' -and [long]$Matches[1] -ge $start) {
        foreach ($key in $families.Keys) {
            if ($_ -match $families[$key]) { $counts[$key]++; break }
        }
    }
}
if ($LASTEXITCODE -notin 0,124,137,143) { throw 'Timed observation stopped unexpectedly.' }
[pscustomobject]@{
    BufferedMarkerLines = $ringMatches
    LatestBufferedAgeSeconds = if ($null -ne $newest) { $start - $newest } else { $null }
    ObservationWindowSeconds = $Seconds
    NotifyMarkerLines = $counts.Notify
    TrackingMarkerLines = $counts.Tracking
    BrakeMarkerLines = $counts.Brake
}
