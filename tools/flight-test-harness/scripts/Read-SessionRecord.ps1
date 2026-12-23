# Read the complete old or new record during Write-Record replacement.
# On Windows, a reader can briefly see a missing path or a sharing violation.
param([Parameter(Mandatory)][string]$Path)
$ErrorActionPreference='Stop'
for($attempt=0;;$attempt++){
 try{
  $stream=[IO.File]::Open($Path,[IO.FileMode]::Open,[IO.FileAccess]::Read,
                         [IO.FileShare]::Read -bor [IO.FileShare]::Delete)
  try{
   $reader=[IO.StreamReader]::new($stream,[Text.Encoding]::UTF8,$true)
   try{$text=$reader.ReadToEnd()}finally{$reader.Dispose()}
  }finally{$stream.Dispose()}
  break
 }catch [IO.IOException]{
  if($attempt -ge 39){throw}
  Start-Sleep -Milliseconds 25
 }
}
# A corrupt or incomplete record is a real error. Never infer owner loss
# from a failed read or use a stale process identity to start recovery.
if([string]::IsNullOrWhiteSpace($text)){throw "Empty session record: $Path"}
ConvertFrom-Json -InputObject $text -ErrorAction Stop
