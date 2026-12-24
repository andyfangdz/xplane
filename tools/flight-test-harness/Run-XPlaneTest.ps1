param(
 [ValidateSet('Flight','Performance','Field')][string]$Mode='Flight',
 [string]$Config="$PSScriptRoot/configs/smoke.json",
 [string]$XPlaneRoot='D:\X-Plane 12',
 [string]$Name=('XPT_'+[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')),
 [int]$ApiPort=8153,
 [switch]$SkipBuild,
 [switch]$RecordVideo,
 [switch]$TraceFlight,
 [switch]$NoDefragment,
 [Nullable[int]]$TextureCacheGB=$null,
 [Nullable[int]]$TextureResolution=$null,
 [ValidateSet('Reduced2D','User2D','User')][string]$RenderingProfile='Reduced2D',
 [switch]$KeepCustomScenery,
 [switch]$VisibleSimulator,
 [switch]$OpenXR,
 [string[]]$IsolateGlobalPlugin=@(),
 [ValidateSet('','after_prepare','after_launch','after_worker_launch','owner_exit_after_prepare')][string]$InjectFailure='',
 [ValidatePattern('\A[a-z][0-9]{3}[a-z]\z')][string]$FieldTrial,
 [ValidateRange(2,10)][int]$FlightModelsPerFrame,
 [switch]$Sound
)
. "$PSScriptRoot/scripts/Session-Common.ps1"
if($null -ne $TextureCacheGB -and ($TextureCacheGB -lt 0 -or $TextureCacheGB -gt 10)){throw 'TextureCacheGB must be between 0 and 10'}
if($null -ne $TextureResolution -and ($TextureResolution -lt 1 -or $TextureResolution -gt 5)){throw 'TextureResolution must be between 1 and 5'}
if($Name -notmatch '^[a-zA-Z0-9_-]+$'){throw 'Run name must be a simple identifier'}
$root=[IO.Path]::GetFullPath($XPlaneRoot).TrimEnd('\','/')
$run=Join-Path $root "Output/performance-tests/$Name"
$python=Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$Config=[IO.Path]::GetFullPath($Config)
$module=if($Mode -eq 'Performance'){'xpt.perf_cli'}else{'xpt.cli'}
$field=$Mode -eq 'Field'
if($FieldTrial -and !$field){throw 'FieldTrial requires Field mode'}
if($FlightModelsPerFrame -and !$field){throw 'FlightModelsPerFrame requires Field mode'}
if($Sound -and !$field){throw 'Sound requires Field mode'}
if($field -and ($VisibleSimulator -or $OpenXR -or $RecordVideo -or $RenderingProfile -eq 'User' -or $InjectFailure -eq 'after_worker_launch')){
 throw 'Field mode requires a hidden 2D session without a recorder or worker'
}
if($Mode -eq 'Performance' -and $RecordVideo){throw 'Video recording is excluded from performance measurements'}
if($TraceFlight -and ($Mode -ne 'Flight' -or $RecordVideo -or -not $VisibleSimulator -or $RenderingProfile -ne 'User2D')){throw 'TraceFlight requires Flight mode, visible User2D and no video'}
if(Test-Path -LiteralPath $run){throw 'Run directory already exists; use a fresh name'}
if(Get-Process X-Plane -ErrorAction SilentlyContinue){throw 'Close X-Plane before launching an isolated harness session'}
if(-not $field -and -not (Test-Path -LiteralPath $python)){& "$PSScriptRoot/scripts/Bootstrap.ps1"}
$null=Assert-InRoot $run (Join-Path $root 'Output/performance-tests')
$campaignLock=[IO.File]::Open((Join-Path $root 'Output/performance-tests/.xpt-session.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
$owner=Get-ProcessRecord (Get-Process -Id $PID)
$m=@{schema_version=1;token=[guid]::NewGuid().ToString('N');xplane_root=$root;project_root=$PSScriptRoot;owner=$owner;worker=$null;simulator=$null;backups_ready=$false;helpers=@();states=@();source_hashes=@();global_plugin_names=@();scenery_inventory=$null}
$m.record_video=$RecordVideo.IsPresent
$m.trace_flight=$TraceFlight.IsPresent
$m.mode=$Mode
$m.global_plugin_isolation=@()
$exitCode=1
$worker=$null
try{
 $simArgs=@("--web_server_port=$ApiPort",'--no_joysticks','--no_save_prefs','--no_crash_reporter')
 if($field){
  # A separate Web API client owns flight setup and sampling. No temporary
  # helpers, TorqueSim state, guidance worker or landing report are involved.
  $relative='Aircraft/SR20 G6 Field Edition'
  if($FieldTrial){
   $relative="Aircraft/SR20 G6 Field Trials/$FieldTrial"
   $trialPath=Assert-InRoot (Join-Path $root $relative) (Join-Path $root 'Aircraft/SR20 G6 Field Trials')
   $check=@('SR20_G6.acf','plugins/SR20Field/64/win.xpl')
   foreach($path in @("$root/Aircraft","$root/Aircraft/SR20 G6 Field Trials",$trialPath,
                         "$trialPath/plugins","$trialPath/plugins/SR20Field","$trialPath/plugins/SR20Field/64",
                         "$trialPath/field-build.json","$trialPath/SR20_G6.acf","$trialPath/plugins/SR20Field/64/win.xpl")){
    if((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Linked trial path $path"}
   }
   $build=Get-Content -LiteralPath "$trialPath/field-build.json" -Raw|ConvertFrom-Json
   foreach($file in $check){
    if((Get-FileHash -LiteralPath "$trialPath/$file").Hash -ne $build.files.$file){throw "Field trial mismatch $file"}
   }
  }
  $aircraft=Join-Path $root $relative
  $m.aircraft=Join-Path $aircraft 'SR20_G6.acf'
  $m.api_port=$ApiPort
  $sourceFiles=@(Get-Item -LiteralPath $m.aircraft)+@(Get-ChildItem -LiteralPath "$aircraft/plugins" -Recurse -File|Where-Object {$_.Extension -in @('.xpl','.dll','.lua')})
  # X-Plane 12.4.5 has no sound in scripted test mode, so a sound session
  # starts parked with an ordinary flight request.
  if($Sound){$simArgs+=@('--pref:_show_qfl_on_start=0',('--new_flight_json="'+$run+'/flight-init.json"'))}
  else{$simArgs+=@('--no_sound',('--script="'+$run+'/startup.test"'),('--load_acf="'+$relative+'/SR20_G6.acf"'))}
  if($NoDefragment){$simArgs+='--gfx_no_defragment'}
  $m.preflight=Assert-SimReady -XPlaneRoot $root -ApiPort $ApiPort -Arguments $simArgs -WithSound:$Sound
 }else{
  Push-Location $PSScriptRoot
  try{
   & $python -m $module validate --config $Config
   if($LASTEXITCODE -ne 0){throw 'Configuration validation failed'}
   if($Mode -eq 'Performance'){
    & $python -m xpt.perf_cli preflight --config $Config --root $root
    if($LASTEXITCODE -ne 0){throw 'Performance capture preflight failed'}
   }
   if(-not $SkipBuild){& "$PSScriptRoot/scripts/Build-Native.ps1" -XPlaneRoot $root}
  }finally{Pop-Location}
 }
 $listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$ApiPort)
 try{$listener.Start()}finally{$listener.Stop()}
 $helperNames=@('SR20G6TestController','XPTNativeGuidance')
 if($field){$helperNames=@()}
 if($Mode -eq 'Performance'){$helperNames=@('XPTPerformanceRecorder')}
 if($TraceFlight){$helperNames+='XPTPerformanceRecorder'}
 if($RecordVideo){$helperNames+='XPTVideoHUD'}
 foreach($helperName in $helperNames){
  $live=Join-Path $root "Aircraft/X-Aviation/TorqueSim SR20/plugins/$helperName"
  if(Test-Path -LiteralPath $live){throw "Temporary helper destination exists: $live"}
  $m.helpers+=@{name=$helperName;live=$live;retired=(Join-Path $run "retired-$helperName")}
 }
 New-Item -ItemType Directory -Path $run | Out-Null
 Write-Record "$run/session.json" $m
 if($field){
  [IO.File]::WriteAllText("$run/startup.test","A`n1000`nCLI_SCRIPT`n`nwait 1`n",[Text.Encoding]::ASCII)
  @{aircraft=@{path="$relative/SR20_G6.acf"};runway_start=@{airport_id='KCDW';runway='22'}}|ConvertTo-Json|Set-Content -LiteralPath "$run/flight-init.json"
 }else{Copy-Item -LiteralPath $Config -Destination "$run/requested-config.json"}
 # Recovery is available before the first installation mutation.
 $shell=(Get-Process -Id $PID).Path
 $watch=Start-Process -FilePath $shell -ArgumentList @('-NoProfile','-File',('"'+$PSScriptRoot+'/scripts/Watch-Owner.ps1"'),'-RunDirectory',('"'+$run+'"')) -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run/watchdog.log" -RedirectStandardError "$run/watchdog-error.log"
 Write-Record "$run/watchdog-process.json" (Get-ProcessRecord $watch)
 & "$PSScriptRoot/scripts/Protect-XPlaneInstallState.ps1" -Mode Capture -XPlaneRoot $root -SnapshotPath "$run/protected-install-state.json" | Set-Content "$run/protected-capture.json"
 $m.global_plugin_names=@(Get-ChildItem -LiteralPath "$root/Resources/plugins" -Force|Select-Object -ExpandProperty Name|Sort-Object)
 # Explicit, temporary isolation of an external control writer. Persist the
 # recovery intent before any atomic move; the owner watchdog uses this record.
 foreach($pluginName in @($IsolateGlobalPlugin|Select-Object -Unique)){
  if($pluginName -notmatch '^[a-zA-Z0-9][a-zA-Z0-9 _.-]*$' -or $pluginName -in @('PluginAdmin','XPLM_64.dll','XPWidgets_64.dll','Commands.txt','DataRefs.txt')){throw "Invalid isolation target: $pluginName"}
  $pluginPath=Assert-InRoot (Join-Path "$root/Resources/plugins" $pluginName) "$root/Resources/plugins"
  if(-not (Test-Path -LiteralPath $pluginPath -PathType Container)){throw "Plugin directory missing: $pluginPath"}
  if((Get-Item -LiteralPath $pluginPath).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Plugin isolation target must be a regular directory'}
  $pluginFiles=Get-FileInventory $pluginPath
  $m.global_plugin_isolation+=@{name=$pluginName;live=$pluginPath;parked=(Join-Path $run "isolated-$pluginName");files=$pluginFiles}
 }
 Write-Record "$run/session.json" $m
 foreach($plugin in $m.global_plugin_isolation){Move-Exact $plugin.live $plugin.parked $root;Assert-Files $plugin.parked $plugin.files}
 $stateDirectories=@('Output/preferences')
 if(-not $field){$stateDirectories+='Output/SR20'}
 foreach($relative in $stateDirectories){
  $live=Join-Path $root $relative;$key=Split-Path $relative -Leaf
  $files=Get-FileInventory $live
  $backup=Join-Path $run "backup-$key"
  Copy-Item -LiteralPath $live -Destination $backup -Recurse
  Assert-Files $backup $files
  $m.states+=@{live=$live;backup=$backup;after=(Join-Path $run "after-$key");files=$files}
 }
 $m.backups_ready=$true
 $m.scenery_inventory=Get-TreeInventory (Join-Path $root 'Custom Scenery')
 $m.keep_custom_scenery=$KeepCustomScenery.IsPresent
 if($KeepCustomScenery){
  $index=Join-Path $root 'Custom Scenery/scenery_packs.ini'
  $m.scenery_index=@{live=$index;backup=(Join-Path $run 'original-scenery_packs.ini');sha256=(Get-FileHash -LiteralPath $index).Hash}
  Copy-Item -LiteralPath $index -Destination $m.scenery_index.backup
 }
 if(-not $field){
  $sourceFiles=@(Get-Item -LiteralPath "$root/Aircraft/X-Aviation/TorqueSim SR20/SR20.acf")+@(Get-ChildItem -LiteralPath "$root/Aircraft/X-Aviation/TorqueSim SR20/plugins" -Recurse -File|Where-Object {$_.Extension -in @('.xpl','.dll')})
 }
 $m.source_hashes=@($sourceFiles|ForEach-Object {@{path=$_.FullName;sha256=(Get-FileHash -LiteralPath $_.FullName).Hash}})
 Write-Record "$run/session.json" $m
 if(-not $KeepCustomScenery){
  Move-Exact (Join-Path $root 'Custom Scenery') (Join-Path $run 'original-scenery') $root
  New-Item -ItemType Directory -Path "$root/Custom Scenery" | Out-Null
  [IO.File]::WriteAllText("$root/Custom Scenery/xpt-marker.txt",$m.token)
 }
 foreach($helper in $m.helpers){Copy-Item -LiteralPath (Join-Path "$PSScriptRoot/build" $helper.name) -Destination $helper.live -Recurse}
 # The default remains the reduced automated 2D rendering profile.
 # Original preferences were snapshotted above and are verified by recovery.
 $prefs="$root/Output/preferences/X-Plane.prf"
 $text=Get-Content -LiteralPath $prefs -Raw
 $renderPrefs=@{'_eq_vr'=0;'_tex_res'=3;'renopt_tex_res_04'=2;
  'renopt_draw_3d_04'=1;'renopt_draw_distance04'=2;
  'renopt_vegetation_3d'=0;'renopt_vegetation_quality_04'=1;
  'renopt_shadow_quality_04'=1;'renopt_SSAO_04'=1}
 if($RenderingProfile -eq 'User2D'){$renderPrefs=@{'_eq_vr'=0}}
 if($RenderingProfile -eq 'User'){$renderPrefs=@{}}
 if($Sound){
  # Quiet on the user's speakers, with only the aircraft audible.
  $renderPrefs['_sound_on']=1;$renderPrefs['_vol_master']=0.1
  foreach($group in 'aircraft','cockpit'){$renderPrefs["_vol_grp_$group"]=1}
  foreach($group in 'enviro','ui','radios'){$renderPrefs["_vol_grp_$group"]=0}
 }
 if($FlightModelsPerFrame){
  # A temporary integration setting, covered by the same preference snapshot.
  $renderPrefs['_fms_per_frame']=$FlightModelsPerFrame
 }
 if($null -ne $TextureResolution){
  $renderPrefs['_tex_res']=$TextureResolution
  $renderPrefs['renopt_tex_res_04']=$TextureResolution-1
 }
 foreach($key in $renderPrefs.Keys){
  $pattern='(?m)^'+[regex]::Escape($key)+' .*$'
  if($text -notmatch $pattern){throw "Rendering preference key is missing: $key"}
  $text=$text -replace $pattern, ($key+' '+$renderPrefs[$key])
 }
 # The beta introduces this optional preference; older saved profiles omit it.
 # It is restored with the complete preference snapshot by normal recovery.
 if($null -ne $TextureCacheGB){
  $cachePattern='(?m)^_tex_cache_gb .*$'
  if($text -match $cachePattern){$text=$text -replace $cachePattern, ('_tex_cache_gb '+$TextureCacheGB)}
  else{$text=$text.TrimEnd()+"`r`n_tex_cache_gb $TextureCacheGB`r`n"}
 }
 $m.stutter_test=@{no_defragment=$NoDefragment.IsPresent;texture_cache_gb=$TextureCacheGB}
 if($RecordVideo){
  $text=$text -replace '(?m)^_movie_dx .*$', '_movie_dx 1920'
  $text=$text -replace '(?m)^_movie_framerate .*$', '_movie_framerate 30.000000'
 }
 [IO.File]::WriteAllText($prefs,$text,[Text.UTF8Encoding]::new($false))
 $m.rendering_profile=$RenderingProfile;$m.rendering_preferences=$renderPrefs;Write-Record "$run/session.json" $m
 if($InjectFailure -eq 'after_prepare'){throw 'Injected failure after preparation'}
 if($InjectFailure -eq 'owner_exit_after_prepare'){[Environment]::Exit(23)}
 if($Mode -eq 'Performance'){
  Push-Location $PSScriptRoot
  try{
   & $python -m xpt.perf_cli emit-flight --config $Config --output "$run/flight-init.json"
   if($LASTEXITCODE -ne 0){throw 'Flight initialization generation failed'}
  }finally{Pop-Location}
  $m.performance_launch_json="$run/flight-init.json"
  $simArgs+=@('--pref:_show_qfl_on_start=0',('--new_flight_json="'+$run+'/flight-init.json"'))
 }
 if(-not $field){
  if($NoDefragment){$simArgs+='--gfx_no_defragment'}
  if($OpenXR){$simArgs+='--open_xr'}
  if(-not $RecordVideo){$simArgs+='--no_sound'}
 }
 $simWindowStyle=if($VisibleSimulator){'Normal'}else{'Hidden'}
 if($field -and $watch.HasExited){throw 'Owner monitor exited before Field launch. See watchdog-error.log'}
 $m.visible_simulator=$VisibleSimulator.IsPresent
 $m.launch_qpc=[Diagnostics.Stopwatch]::GetTimestamp()
 $m.launch_qpc_frequency=[Diagnostics.Stopwatch]::Frequency
 $sim=Start-Process -FilePath "$root/X-Plane.exe" -WorkingDirectory $root -ArgumentList $simArgs -WindowStyle $simWindowStyle -PassThru
 $m.simulator=Get-ProcessRecord $sim;$m.simulator.arguments=$simArgs;Write-Record "$run/session.json" $m
 if($InjectFailure -eq 'after_launch'){throw 'Injected failure after simulator launch'}
 if($field){
  Write-Output "Field test session on port $ApiPort. Create $run/stop.request to finish."
  $elapsed=[Diagnostics.Stopwatch]::StartNew()
  $stable=$null
  $ready=$false
  while(-not (Test-Path -LiteralPath "$run/stop.request" -PathType Leaf)){
   if($sim.WaitForExit(1000)){throw "Simulator exited unexpectedly with code $($sim.ExitCode)"}
   if($watch.HasExited){throw 'Owner monitor exited during Field session. See watchdog-error.log'}
   if($elapsed.Elapsed.TotalMinutes -ge 40){throw 'Field session exceeded its 40-minute limit'}
   if($ready){continue}
   if($elapsed.Elapsed.TotalSeconds -ge 240){throw 'Field simulator API did not stabilize within four minutes'}
   try{
    $catalog=Invoke-SimApi -ApiPort $ApiPort -Path '/datarefs?limit=1'
    if($null -eq $catalog.data){throw 'No dataref catalog'}
   }catch{$stable=$null;continue}
   if(-not $stable){$stable=[Diagnostics.Stopwatch]::StartNew()}
   if($stable.Elapsed.TotalSeconds -ge 20){
    # On a cold start the catalog can be available while the simulator is
    # still loading the initial aircraft. Posting /flight then can stall it.
    try{
     $clockId=Get-SimDatarefId $ApiPort 'sim/time/total_running_time_sec'
     $clock=(Invoke-SimApi -ApiPort $ApiPort -Path "/datarefs/$clockId/value").data
     if($clock -lt 2){continue}
    }catch{continue}
    Write-Record "$run/simulator-readiness.json" @{api_port=$ApiPort;stable_seconds=$stable.Elapsed.TotalSeconds;running_seconds=$clock;elapsed_seconds=$elapsed.Elapsed.TotalSeconds;utc=[datetime]::UtcNow.ToString('o')}
    $ready=$true
   }
  }
  $exitCode=0
 }else{
  $worker=Start-Process -FilePath $python -WorkingDirectory $PSScriptRoot -ArgumentList @('-m',$module,'worker','--run',('"'+$run+'"'),'--port',"$ApiPort") -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run/worker.log" -RedirectStandardError "$run/worker-error.log"
  if($InjectFailure -eq 'after_worker_launch'){throw 'Injected failure before worker identity publication'}
  $m.worker=Get-ProcessRecord $worker;Write-Record "$run/session.json" $m
  Write-Output "Run directory: $run"
  Write-Output "Status: & '$python' -m xpt.cli status --run '$run'"
  while(-not $worker.HasExited){Start-Sleep -Seconds 1;$worker.Refresh()}
  $exitCode=$worker.ExitCode
  if($exitCode -ne 0){throw "Worker failed with exit code $exitCode; see worker-error.log"}
 }
}catch{
 if(Test-Path -LiteralPath $run){Write-Record "$run/runner-error.json" @{error=$_.Exception.Message;stack=$_.ScriptStackTrace;utc=[datetime]::UtcNow.ToString('o')}}
 Write-Error $_ -ErrorAction Continue
 $exitCode=1
}finally{
 if($field -and $m.simulator){
  try{
   $quit=Stop-XPlaneCleanly -Record $m.simulator -ApiPort $ApiPort -XPlaneRoot $root -EvidenceDirectory $run
   Write-Record "$run/quit.json" $quit
   if(-not $quit.clean){Write-Error 'Unclean Field shutdown. See quit.json.' -ErrorAction Continue;$exitCode=1}
  }catch{Write-Error $_ -ErrorAction Continue;$exitCode=1}
 }
 try{
  # A failed manifest write must not orphan the just-started worker. It waits
  # for its published identity before opening the simulator API.
  if($worker){
   $worker.Refresh()
   if(-not $worker.HasExited){Stop-TrackedProcess (Get-ProcessRecord $worker)}
  }
  if(Test-Path -LiteralPath "$run/session.json"){
   & "$PSScriptRoot/scripts/Restore-Session.ps1" -RunDirectory $run
   if(-not $field){
    Push-Location $PSScriptRoot
    try{& $python -m $module report --run $run;if($LASTEXITCODE -ne 0){$exitCode=1}}finally{Pop-Location}
   }
  }
 }catch{Write-Error $_ -ErrorAction Continue;$exitCode=1}
 $campaignLock.Dispose()
}
exit $exitCode
