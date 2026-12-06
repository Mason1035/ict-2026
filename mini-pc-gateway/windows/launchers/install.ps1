$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'Programs\ZhishaoField'
New-Item -ItemType Directory -Path $root -Force | Out-Null
foreach ($name in 'ZhishaoField.exe','ZhishaoGateway.exe','allow-lan.ps1') {
    $source = Join-Path $PSScriptRoot $name
    $target = Join-Path $root $name
    if ([IO.Path]::GetFullPath($source) -ne [IO.Path]::GetFullPath($target)) { Copy-Item $source $target -Force }
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Zhishao Field Gateway.lnk'))
$shortcut.TargetPath = Join-Path $root 'ZhishaoField.exe'
$shortcut.WorkingDirectory = $root
$shortcut.Save()
$ruleScript = Join-Path $root 'allow-lan.ps1'
try {
    $admin = Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "' + $ruleScript + '"') -Wait -PassThru
    if ($admin.ExitCode -ne 0) { Write-Warning 'The hotspot firewall rule was not installed.' }
} catch { Write-Warning 'Firewall permission was skipped. Run allow-lan.ps1 as administrator to receive ESP32 traffic.' }
Start-Process $shortcut.TargetPath
