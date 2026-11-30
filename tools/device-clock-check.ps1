<#
Compare the existing Day Clock's displayed English date, weekday and minute
to the device's own wall time. The deployed layout combines date and time in
dateTIM. A different layout is reported as unverified. No screenshots.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Serial,
    [string]$Adb = 'adb',
    [ValidateRange(1, 10000)][int]$Samples = 1,
    [ValidateRange(1, 600)][int]$IntervalSeconds = 20,
    [ValidateRange(0, 2)][int]$RetryMissingTree = 0
)
$ErrorActionPreference = 'Stop'
$culture = [Globalization.CultureInfo]::GetCultureInfo('en-US')
$priorMinute = $null
for ($i = 1; $i -le $Samples; $i++) {
    # Filter the temporary accessibility tree on-device. Do not print other
    # views (the user may have configured a personal greeting or footer).
    $probe = @'
f=/data/local/tmp/ambientguardian-clock-$$.xml
trap 'rm -f "$f"' EXIT
date '+%Y-%m-%d %H:%M'
probe_msg=$(uiautomator dump "$f" 2>&1)
if [ -s "$f" ]; then
  sed 's|><|>\n<|g' "$f" | grep -E 'resource-id="net.salisburys.dayclock:id/date(TIM|DOW)"'
else
  case "$probe_msg" in
    *"idle state"*) echo 'probe_error=accessibility_not_idle' ;;
    *"null root node"*) echo 'probe_error=null_accessibility_root' ;;
    *"Killed"*) echo 'probe_error=probe_killed' ;;
    *) echo 'probe_error=no_accessibility_tree' ;;
  esac
fi
date '+%Y-%m-%d %H:%M'
'@
    $attempt = 0
    $probeErrors = @()
    do {
        $attempt++
        $lines = @(& $Adb -s $Serial shell ($probe -replace "`r", ''))
        if ($LASTEXITCODE -ne 0 -or $lines.Count -lt 2) {
            throw 'Clock probe failed. Check the explicit ADB connection.'
        }
        $missing = @($lines | Where-Object { $_ -like 'probe_error=*' })
        $probeErrors += $missing
        if ($missing.Count -eq 0 -or $attempt -gt $RetryMissingTree) { break }
        Start-Sleep -Milliseconds 350
    } while ($true)
    $first = [datetime]::ParseExact($lines[0].Trim(), 'yyyy-MM-dd HH:mm', $culture)
    $last = [datetime]::ParseExact($lines[-1].Trim(), 'yyyy-MM-dd HH:mm', $culture)
    $matchMinute = $null
    $weekdayOK = $false
    $dateOK = $false
    $timeOK = $false
    $fields = @{}
    foreach ($line in $lines) {
        if ($line -match 'text="([^"]*)"[^>]*resource-id="net.salisburys.dayclock:id/(dateTIM|dateDOW)"') {
            $fields[$Matches[2]] = [Net.WebUtility]::HtmlDecode($Matches[1])
        }
    }
    foreach ($instant in @($first, $last)) {
        $wd = $fields['dateDOW'] -eq $instant.ToString('dddd', $culture)
        $dt = [string]$fields['dateTIM'] -match [regex]::Escape($instant.ToString('MMMM d, yyyy', $culture))
        $tm = [string]$fields['dateTIM'] -match ('(?<!\d)' + [regex]::Escape($instant.ToString('h:mm tt', $culture)) + '(?!\w)')
        $weekdayOK = $weekdayOK -or $wd
        $dateOK = $dateOK -or $dt
        $timeOK = $timeOK -or $tm
        if ($wd -and $dt -and $tm) { $matchMinute = $instant; break }
    }
    [pscustomobject]@{
        Sample = $i
        Attempts = $attempt
        FieldsAvailable = $fields.ContainsKey('dateDOW') -and $fields.ContainsKey('dateTIM')
        ProbeErrors = $probeErrors
        WeekdayMatches = $weekdayOK
        DateMatches = $dateOK
        MinuteAndPeriodMatch = $timeOK
        AdvancedSinceVerifiedSample = ($null -ne $priorMinute -and $null -ne $matchMinute -and $priorMinute -lt $matchMinute)
    }
    if ($null -ne $matchMinute) { $priorMinute = $matchMinute }
    if ($i -lt $Samples) { Start-Sleep $IntervalSeconds }
}
