param([Parameter(Mandatory)][string]$RunDirectory)
. "$PSScriptRoot/Session-Common.ps1"
while($true){
 if(Test-Path -LiteralPath "$RunDirectory/restoration.json"){
  if((& "$PSScriptRoot/Read-SessionRecord.ps1" "$RunDirectory/restoration.json").restored){exit 0}
 }
 $m=& "$PSScriptRoot/Read-SessionRecord.ps1" "$RunDirectory/session.json"
 if(-not ($m.owner.pid -and $m.owner.start_time -and $m.owner.executable)){
  throw 'Missing launcher identity in session record'
 }
 if(-not (Test-ProcessIdentity $m.owner)){
  Write-Record "$RunDirectory/owner-loss.json" @{error='Launcher process ended before restoration';utc=[datetime]::UtcNow.ToString('o')}
  & "$PSScriptRoot/Restore-Session.ps1" -RunDirectory $RunDirectory
  if($m.mode -eq 'Field'){exit}
  Push-Location $m.project_root
  $module=if($m.mode -eq 'Performance'){'xpt.perf_cli'}else{'xpt.cli'}
  try{& (Join-Path $m.project_root '.venv/Scripts/python.exe') -m $module report --run $RunDirectory}finally{Pop-Location}
  exit
 }
 Start-Sleep -Seconds 2
}
