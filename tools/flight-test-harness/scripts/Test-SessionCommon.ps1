# Offline checks for the preflight, shutdown-stage and strike helpers in
# Session-Common.ps1. Needs no simulator, network listener or installation.
$ErrorActionPreference='Stop'
. "$PSScriptRoot/Session-Common.ps1"
$failures=[Collections.Generic.List[string]]::new()
function Expect($Condition,$Message){if(-not $Condition){$failures.Add($Message)}}

$stages=[ordered]@{
 'no-log'=''
 'running'="0:00:01 I/SIM: flight loaded`nC182 conversion: bracket yoke_ratio 2 -> 0"
 'exit-requested'="0:05:26.436 I/SIM: Exiting the sim without confirmation"
 'plugins-unloading'="I/SIM: Exiting the sim without confirmation`nUnloading plugin PluginAdmin (xpsdk.examples.pluginadmin)"
 'plugins-unloaded'="Exiting the sim`nUnloading plugin X`nPlugin unload complete."
 'threads-exited'="Exiting the sim`nPlugin unload complete.`nClean exit from threads."
 'shut-down'="Exiting the sim`nClean exit from threads.`n----- X-Plane has shut down -----"
}
foreach($expected in $stages.Keys){
 $actual=Get-LogShutdownStage $stages[$expected]
 Expect ($actual -eq $expected) "Shutdown stage: expected $expected, got $actual"
}

$root=Join-Path ([IO.Path]::GetTempPath()) ('xpt-selftest-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $root 'Output/preferences')|Out-Null
try{
 $prefs=Join-Path $root 'Output/preferences/Miscellaneous.prf'
 [IO.File]::WriteAllText($prefs,"I`n1100 Version`nconfirm_quit 1`n")
 $good=@('--no_sound','--no_save_prefs','--script=C:/run/startup.test')
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments ($good+'--no_prefs') -MinimumFreeBytes 1
 $text=$result.problems -join "`n"
 Expect (-not $result.ready) 'Preflight accepted a broken fixture'
 Expect ($text -match 'version unreadable') 'Missing X-Plane.exe was not reported'
 Expect ($text -match '--no_prefs') '--no_prefs was not refused'
 Expect ($text -match 'Confirm before quitting') 'confirm_quit 1 was not refused'
 Expect ($text -notmatch 'lack --script') '--script was reported missing although present'
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments @('--no_sound') -MinimumFreeBytes 1
 Expect (($result.problems -join "`n") -match 'lack --script') 'Missing --script was not refused'
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments @('--no_save_prefs') -MinimumFreeBytes 1 -WithSound
 Expect (($result.problems -join "`n") -notmatch 'lack --script') 'A sound session was refused for its missing --script'
 [IO.File]::WriteAllText($prefs,"I`nconfirm_quit 0`n")
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments $good -MinimumFreeBytes ([long]::MaxValue)
 $text=$result.problems -join "`n"
 Expect ($text -notmatch 'Confirm before quitting') 'confirm_quit 0 was refused'
 Expect ($text -match 'GB free') 'Low disk space was not reported'
 Expect ($result.checks.confirm_quit -eq '0') 'confirm_quit readback missing'
 $refused=$false
 try{$null=Assert-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments $good -MinimumFreeBytes ([long]::MaxValue)}catch{$refused=$_.Exception.Message -match 'nothing was changed'}
 Expect $refused 'Assert-SimReady did not stop with a report'
 Expect ((Get-Content -LiteralPath $prefs -Raw) -eq "I`nconfirm_quit 0`n") 'Preflight modified preferences'

 $telemSource=[pscustomobject]@{ProcessId=4242;Name='python.exe';ExecutablePath='C:\Tools\VPforce-TelemFFB\venv\Scripts\python.exe';CommandLine='python main.py -D ffff:2051'}
 $telemCommand=[pscustomobject]@{ProcessId=4243;Name='pythonw3.13.exe';ExecutablePath='C:\Python313\pythonw3.13.exe';CommandLine='pythonw C:\Tools\vpforce-telemffb\main.py'}
 $telemPackaged=[pscustomobject]@{ProcessId=4244;Name='TelemFFB.exe';ExecutablePath='C:\Program Files\VPforce-TelemFFB\TelemFFB.exe';CommandLine='TelemFFB.exe'}
 $editor=[pscustomobject]@{ProcessId=4245;Name='Code.exe';ExecutablePath='C:\Apps\Code.exe';CommandLine='Code.exe C:\Tools\VPforce-TelemFFB'}
 $otherPython=[pscustomobject]@{ProcessId=4246;Name='python.exe';ExecutablePath='C:\Python313\python.exe';CommandLine='python -m tools.flight_test.suite run'}
 $matched=@(Select-TelemFfbProcess -Processes @($telemSource,$telemCommand,$telemPackaged,$editor,$otherPython,$null))
 Expect (($matched.ProcessId -join ',') -eq '4242,4243,4244') "TelemFFB matcher picked $($matched.ProcessId -join ',')"
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments $good -MinimumFreeBytes 1 -ProcessSnapshot @($telemSource,$otherPython)
 $text=$result.problems -join "`n"
 Expect ($text -match 'TelemFFB is running \(PID 4242\)' -and $text -match 'Close TelemFFB' -and $text -match 'axis control') 'Running TelemFFB was not refused with what to do'
 Expect (@($result.checks.telemffb.processes).Count -eq 1 -and $result.checks.telemffb.processes[0].pid -eq 4242) 'TelemFFB check missing from the record'
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments $good -MinimumFreeBytes 1 -ProcessSnapshot @($telemSource) -AllowTelemFfb
 Expect (($result.problems -join "`n") -notmatch 'TelemFFB' -and $result.checks.telemffb.allowed -and @($result.checks.telemffb.processes).Count -eq 1) '-AllowTelemFfb did not accept a recorded TelemFFB'
 $result=Test-SimReady -XPlaneRoot $root -ApiPort 1 -Arguments $good -MinimumFreeBytes 1 -ProcessSnapshot @($editor,$otherPython)
 Expect (($result.problems -join "`n") -notmatch 'TelemFFB') 'TelemFFB reported without a TelemFFB process'

 $ledger=Join-Path $root 'strikes.json'
 Expect ((Update-StrikeLedger -Path $ledger -Key 'smoke@abc' -Verdict fail -Evidence 'run1') -eq 1) 'First strike not counted'
 Expect ((Update-StrikeLedger -Path $ledger -Key 'smoke@abc' -Verdict error -Evidence 'run2') -eq 2) 'Error not counted as a strike'
 Expect (@(Get-BlockedStrikes -Path $ledger -Keys @('smoke@abc')).Count -eq 0) 'Blocked before three strikes'
 Expect ((Update-StrikeLedger -Path $ledger -Key 'smoke@abc' -Verdict fail -Evidence 'run3') -eq 3) 'Third strike not counted'
 $blocked=@(Get-BlockedStrikes -Path $ledger -Keys @('smoke@abc','load@abc'))
 Expect ($blocked.Count -eq 1 -and $blocked[0].key -eq 'smoke@abc' -and @($blocked[0].attempts).Count -eq 3) 'Three strikes did not block with evidence'
 Expect (@(Get-BlockedStrikes -Path $ledger -Keys @('smoke@def')).Count -eq 0) 'Another build inherited strikes'
 Expect ((Update-StrikeLedger -Path $ledger -Key 'load@abc' -Verdict fail) -eq 1) 'Second key not counted'
 Expect ((Update-StrikeLedger -Path $ledger -Key 'load@abc' -Verdict warn) -eq 0) 'Warn did not clear strikes'
 Clear-StrikeLedger -Path $ledger -Keys @('smoke@abc')
 Expect (@(Get-BlockedStrikes -Path $ledger -Keys @('smoke@abc')).Count -eq 0) 'Reset did not clear strikes'

 $dead=@{pid=[int]::MaxValue;executable='Z:\not-running.exe';start_time=[datetime]::UtcNow.ToString('o')}
 $quit=Stop-XPlaneCleanly -Record $dead -ApiPort 1 -XPlaneRoot $root -EvidenceDirectory $root
 Expect ($quit.already_exited -and -not $quit.quit_sent -and -not $quit.clean -and $quit.stage -eq 'no-log') 'Quit of an exited process was not recorded as such'
}finally{
 Remove-Item -LiteralPath $root -Recurse -Force
}
if($failures.Count){$failures|ForEach-Object {Write-Output "FAIL $_"};throw "$($failures.Count) Session-Common self-test(s) failed"}
Write-Output 'Session-Common preflight, shutdown-stage, strike and exited-quit checks passed'
