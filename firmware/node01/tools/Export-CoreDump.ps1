# One of -FromBinFile or -ReadPartition -Port COMx is required for an actual export.
[CmdletBinding()]
param([string]$Port, [Parameter(Mandatory)][string]$ElfPath,
      [Parameter(Mandatory)][string]$OutDir, [int]$PartitionOffset=0x420000,
      [int]$PartitionSize=0x40000, [string]$FromBinFile, [switch]$ReadPartition, [switch]$DryRun)
$ErrorActionPreference='Stop'
$elf=(Resolve-Path -LiteralPath $ElfPath).Path
$out=[IO.Path]::GetFullPath($OutDir)
$raw=Join-Path $out 'coredump.bin'
if ($PartitionOffset -ne 0x420000 -or $PartitionSize -ne 0x40000) { throw 'Unexpected partition layout' }
if ($ReadPartition -and ($FromBinFile -or $Port -notmatch '^COM[1-9][0-9]*$')) {throw 'Explicit serial read requires exactly one COM target'}
if ($FromBinFile) {$source=(Resolve-Path -LiteralPath $FromBinFile).Path}
if ($DryRun) {Write-Output "DRY_RUN elf=$elf destination=$raw offline_decode=info_corefile offset=0x420000 bytes=0x40000";return}
if (!$ReadPartition -and !$FromBinFile) {throw 'Specify -FromBinFile or authorize -ReadPartition with an explicit port'}
if (Test-Path -LiteralPath $out) {throw 'Choose a new private output directory'}
New-Item -ItemType Directory -Path $out -ErrorAction Stop|Out-Null
. "$PSScriptRoot\Activate-ESP-IDF.ps1"
$python="$env:IDF_PYTHON_ENV_PATH\Scripts\python.exe"
$env:PYTHONDONTWRITEBYTECODE='1'; $env:PYTHONUTF8='1'
$env:TEMP=$out; $env:TMP=$out
if ($ReadPartition) {
    & $python -B -m esptool --chip esp32s3 --port $Port --before no_reset --after no_reset --no-stub read_flash $PartitionOffset $PartitionSize $raw
    if ($LASTEXITCODE) {throw 'Read failed; partial output preserved'}
} else {Copy-Item -LiteralPath $source -Destination $raw -ErrorAction Stop}
# The SDK wrapper obtains GDB settings from project_description.json next to the ELF.
# Place the exact ELF in the new output directory with our own non-secret-printing settings.
$localElf=Join-Path $out 'application.elf'
Copy-Item -LiteralPath $elf -Destination $localElf -ErrorAction Stop
$identity=& $python -B "$PSScriptRoot\check_dump_identity.py" $raw $localElf
if ($LASTEXITCODE) {throw 'Invalid dump or mismatched ELF; evidence preserved'}
$identity | Set-Content -Encoding utf8 (Join-Path $out 'identity.json')
$gdbinit=Join-Path $out 'backtrace.gdbinit'
@('set print frame-arguments none','set print entry-values no','set pagination off') | Set-Content -Encoding ascii $gdbinit
$description=@{debug_prefix_map_gdbinit=$gdbinit} | ConvertTo-Json
[IO.File]::WriteAllText((Join-Path $out 'project_description.json'),$description,(New-Object Text.UTF8Encoding($false)))
# Discard free text, register dumps and argument values. Keep every GDB frame.
$trace=@(& $python -B "$PSScriptRoot\run_espcoredump.py" "$env:IDF_PATH\components\espcoredump\espcoredump.py" info_corefile -t raw -c $raw -ex $gdbinit $localElf 2>&1 | ForEach-Object {
    $line=[string]$_
    if ($line -match '^=+ CURRENT THREAD STACK') {'CURRENT THREAD STACK'}
    elseif ($line -match '^=+ THREAD (\d+) \(') {"THREAD $($Matches[1])"}
    elseif ($line -match '^\s*(#\d+)\s+(.*)$') {
        $frame=$Matches[1]; $rest=$Matches[2]; $location='';
        if($rest -match '\s+at (.+?:[0-9]+)\s*$') {$location=' at '+$Matches[1]}
        $symbol=($rest -split ' \(',2)[0]; if($symbol -notmatch '^[\w:$<>~.,*&+? /-]+$') {$symbol='[symbol unavailable]'}
        "$frame $symbol$location"
    }
})
if ($LASTEXITCODE -or !($trace -match '^#\d+')) {throw 'No verified backtrace from SDK decoder'}
$trace | Set-Content -Encoding utf8 (Join-Path $out 'backtrace.txt')
