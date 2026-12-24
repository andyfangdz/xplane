# Start one hidden Field session through the flight-test harness, run the
# Python client steps listed in a job file, then stop the session.
#
# Job file: {"name": "SR20FE_x", "port": 8097, "limit_min": 36, "steps": [["tools/sr20g6/matrix.py", "run", ...], ...]}
# "{run}" in a step argument becomes the session's run directory and
# "{deadline}" the Unix deadline capped by remaining Field time after startup.
# A step is not started
# within two minutes of that limit. Progress goes to <job>.log and each
# step's output to <job>.step<N>.log.
param(
 [Parameter(Mandatory)][string]$Job,
 [string]$XPlaneRoot='D:\X-Plane 12',
 [ValidateRange(1,5)][int]$TextureResolution=3,
 [switch]$CheckMemory,
 [ValidatePattern('\A[a-z][0-9]{3}[a-z]\z')][string]$FieldTrial,
 [ValidateRange(2,10)][int]$FlightModelsPerFrame,
 # Play the aircraft quietly on the default output device, for sound_card.py.
 [switch]$Sound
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
$XPlaneRoot=[IO.Path]::TrimEndingDirectorySeparator([IO.Path]::GetFullPath($XPlaneRoot))
$run=Join-Path $XPlaneRoot "Output/performance-tests/$name"
if(Test-Path -LiteralPath $run){throw 'Use a new session name. Existing runs cannot be reused.'}
Set-Location -LiteralPath $repo
Note "driver pid $PID session $name port $port"
if($CheckMemory){
 $os=Get-CimInstance -ClassName Win32_OperatingSystem
 # CIM reports KiB. These reserves reflect the 1.35 test host.
 if($os.FreeVirtualMemory -lt 39MB -or $os.FreePhysicalMemory -lt 27MB){
  throw 'Insufficient memory reserve for a monitored Field launch (39 GiB commit, 27 GiB physical)'
 }
}
$pwsh=(Get-Process -Id $PID).Path
$trialArgs=@()
if($FieldTrial){$trialArgs=@('-FieldTrial',$FieldTrial)}
if($Sound){$trialArgs+='-Sound'}
if($FlightModelsPerFrame){$trialArgs+=@('-FlightModelsPerFrame',"$FlightModelsPerFrame")}
$harness=Start-Process -FilePath $pwsh -WorkingDirectory $repo -WindowStyle Hidden -PassThru `
 -ArgumentList (@('-NoProfile','-File',"`"$repo\tools\flight-test-harness\Run-XPlaneTest.ps1`"",'-Mode','Field',
   '-XPlaneRoot',"`"$XPlaneRoot`"",'-Name',$name,'-ApiPort',"$port",'-TextureResolution',"$TextureResolution")+$trialArgs) `
 -RedirectStandardOutput "$Job.harness.out" -RedirectStandardError "$Job.harness.err"
Note "harness pid $($harness.Id)"
$driverExit=0
try{
 while(-not (Test-Path -LiteralPath "$run/simulator-readiness.json")){
  if($harness.HasExited){Note "harness exited before readiness, code $($harness.ExitCode)";exit 1}
  Start-Sleep -Seconds 2
 }
 Note 'simulator ready'
 $limit=if($j.PSObject.Properties['limit_min']){[double]$j.limit_min}else{36.0}
 $requested=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()+[int]($limit*60)
 # Run-XPlaneTest starts a 40-minute Field clock before it observes
 # readiness. Keep its time limit intact and reserve a clean stop margin.
 $ready=Get-Content -LiteralPath "$run/simulator-readiness.json" -Raw|ConvertFrom-Json
 $fieldStop=([DateTimeOffset]$ready.utc).ToUnixTimeSeconds()+[long][Math]::Floor(2400-[double]$ready.elapsed_seconds-15)
 $deadline=[Math]::Min([long]$requested,[long]$fieldStop)
 if($deadline -lt $requested){Note "deadline capped at $deadline by the Field session limit"}
 $i=0
 foreach($step in $j.steps){
  $i++
  if([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() -gt $deadline-120){Note "step $i not started: session limit";continue}
  $argv=@($step|ForEach-Object{([string]$_).Replace('{run}',$run).Replace('{deadline}',"$deadline")})
  if($CheckMemory -and [IO.Path]::GetFileName($argv[0]) -eq 'standby.py'){$argv+='--check-memory'}
  Note "step $i start: $($argv -join ' ')"
  & python @argv *> "$Job.step$i.log"
  $code=$LASTEXITCODE
  Note "step $i exit $code"
  if($harness.HasExited){throw 'Harness exited during the step'}
  # A rejected individual flight is preserved for review. A failed queue
  # supervisor cannot safely start another batch on this session.
  if($code -ne 0 -and [IO.Path]::GetFileName($argv[0]) -eq 'standby.py'){
   Note "stopping session after queue supervisor exit $code"
   $driverExit=$code
   break
  }
 }
}catch{
 Note "driver error: $($_.Exception.Message)"
 $driverExit=1
}finally{
 if(-not $harness.HasExited){
  if(Test-Path -LiteralPath $run){New-Item -ItemType File -Path "$run/stop.request" -Force|Out-Null}
  $null=$harness.WaitForExit(420000)
 }
 Note "harness exit $(if($harness.HasExited){$harness.ExitCode}else{'still running'})"
}
if(-not $harness.HasExited -or $harness.ExitCode -ne 0){exit 1}
exit $driverExit
