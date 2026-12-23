# Exercise the independent owner monitor's reader without a simulator.
$ErrorActionPreference='Stop'
$file=Join-Path ([IO.Path]::GetTempPath()) ('xpt-owner-'+[guid]::NewGuid().ToString('N')+'.json')
$read=Join-Path $PSScriptRoot 'Read-SessionRecord.ps1'
$gate=[Threading.ManualResetEventSlim]::new()
try{
 foreach($busy in @($false,$true)){
  $gate.Reset()
  $job=Start-ThreadJob -ArgumentList $file,$gate,$busy -ScriptBlock {
   param($path,$gate,$busy)
   $ErrorActionPreference='Stop'
   $stream=$null
   try{
    if($busy){$stream=[IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Write,[IO.FileShare]::None)}
    $gate.Set()
    Start-Sleep -Milliseconds 150
    if(-not $busy){$stream=[IO.File]::Open($path,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)}
    $data=[Text.Encoding]::UTF8.GetBytes((@{published=$true;busy=$busy}|ConvertTo-Json))
    $stream.SetLength(0)
    $stream.Write($data,0,$data.Length)
   }finally{if($stream){$stream.Dispose()}}
  }
  try{
   if(-not $gate.Wait(5000)){throw 'Record reader test publisher did not start'}
   $record=& $read $file
   if(-not $record.published -or $record.busy -ne $busy){throw 'Missing or stale monitor read'}
  }finally{
   Receive-Job -Job $job -Wait -AutoRemoveJob -ErrorAction Stop
  }
 }
 foreach($bad in @('', '{"owner":')){
  [IO.File]::WriteAllText($file,$bad)
  $rejected=$false
  try{$null=& $read $file}catch{$rejected=$true}
  if(-not $rejected){throw 'Monitor accepted an invalid record'}
 }
 Write-Output 'Owner monitor survives transient missing or busy records and rejects malformed JSON'
}finally{
 $gate.Dispose()
 if(Test-Path -LiteralPath $file){Remove-Item -LiteralPath $file}
}
