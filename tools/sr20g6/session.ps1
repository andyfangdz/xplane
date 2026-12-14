# Start one hidden Field session through the flight-test harness, run the
# Python client steps listed in a job file, then stop the session.
#
# Job file: {"name": "SR20FE_x", "port": 8097, "limit_min": 36, "steps": [["tools/sr20g6/matrix.py", "run", ...], ...]}
# "{run}" in a step argument becomes the session's run directory and
# "{deadline}" the Unix time limit_min after readiness. A step is not started
# within two minutes of that limit. Progress goes to <job>.log and each
# step's output to <job>.step<N>.log.
param(
 [Parameter(Mandatory)][string]$Job,
 [string]$XPlaneRoot='D:\X-Plane 12'
)
$ErrorActionPreference='Stop'
$repo=[IO.Path]::GetFullPath("$PSScriptRoot/../..")
$Job=[IO.Path]::GetFullPath($Job)
$log="$Job.log"
function Note([string]$text){Add-Content -LiteralPath $log -Value ((Get-Date -Format 'HH:mm:ss')+' '+$text)}
$j=Get-Content -LiteralPath $Job -Raw|ConvertFrom-Json
$name=[string]$j.name
$port=[int]$j.port
if($name -notmatch '^[a-zA-Z0-9_-]+$'){throw 'Session name must be a simple identifier'}
$run=Join-Path $XPlaneRoot "Output/performance-tests/$name"
Set-Location -LiteralPath $repo
Note "driver pid $PID session $name port $port"
$pwsh=(Get-Process -Id $PID).Path
$harness=Start-Process -FilePath $pwsh -WorkingDirectory $repo -WindowStyle Hidden -PassThru `
 -ArgumentList @('-NoProfile','-File',"$repo\tools\flight-test-harness\Run-XPlaneTest.ps1",'-Mode','Field','-Name',$name,'-ApiPort',"$port") `
 -RedirectStandardOutput "$Job.harness.out" -RedirectStandardError "$Job.harness.err"
Note "harness pid $($harness.Id)"
try{
 while(-not (Test-Path -LiteralPath "$run/simulator-readiness.json")){
  if($harness.HasExited){Note "harness exited before readiness, code $($harness.ExitCode)";exit 1}
  Start-Sleep -Seconds 2
 }
 Note 'simulator ready'
 $limit=if($j.PSObject.Properties['limit_min']){[double]$j.limit_min}else{36.0}
 $deadline=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()+[int]($limit*60)
 $i=0
 foreach($step in $j.steps){
  $i++
  if([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() -gt $deadline-120){Note "step $i not started: session limit";continue}
  $argv=@($step|ForEach-Object{([string]$_).Replace('{run}',$run).Replace('{deadline}',"$deadline")})
  Note "step $i start: $($argv -join ' ')"
  & python @argv *> "$Job.step$i.log"
  Note "step $i exit $LASTEXITCODE"
  if($harness.HasExited){Note 'harness exited during the step';break}
 }
}catch{
 Note "driver error: $($_.Exception.Message)"
}finally{
 if(-not $harness.HasExited){
  if(Test-Path -LiteralPath $run){New-Item -ItemType File -Path "$run/stop.request" -Force|Out-Null}
  $null=$harness.WaitForExit(420000)
 }
 Note "harness exit $(if($harness.HasExited){$harness.ExitCode}else{'still running'})"
}
