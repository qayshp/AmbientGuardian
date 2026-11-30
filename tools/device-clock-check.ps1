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
    [ValidateRange(1, 600)][int]$IntervalSeconds = 20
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
uiautomator dump "$f" >/dev/null 2>/dev/null && sed 's|><|>\n<|g' "$f" | grep -E 'resource-id="net.salisburys.dayclock:id/date(TIM|DOW)"'
date '+%Y-%m-%d %H:%M'
'@
    $lines = @(& $Adb -s $Serial shell ($probe -replace "`r", ''))
    if ($LASTEXITCODE -ne 0 -or $lines.Count -lt 2) {
        throw 'Clock probe failed. Check the explicit ADB connection.'
    }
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
        WeekdayMatches = $weekdayOK
        DateMatches = $dateOK
        MinuteAndPeriodMatch = $timeOK
        AdvancedSinceVerifiedSample = ($null -ne $priorMinute -and $null -ne $matchMinute -and $priorMinute -lt $matchMinute)
    }
    if ($null -ne $matchMinute) { $priorMinute = $matchMinute }
    if ($i -lt $Samples) { Start-Sleep $IntervalSeconds }
}
