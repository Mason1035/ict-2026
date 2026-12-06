#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path (Join-Path $PSScriptRoot 'ZhishaoGateway.exe')).Path
$name = 'ZhishaoField-MQTT-Wireless'
$rule = Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue
if ($rule) {
    $rule | Get-NetFirewallApplicationFilter | Set-NetFirewallApplicationFilter -Program $exe | Out-Null
    $rule | Enable-NetFirewallRule | Out-Null
} else {
    New-NetFirewallRule -Name $name -DisplayName 'Zhishao Field MQTT - wireless subnet' -Direction Inbound -Action Allow -Profile Any -InterfaceType Wireless -RemoteAddress LocalSubnet -Protocol TCP -LocalPort 1883 -Program $exe | Out-Null
}
