#Requires -RunAsAdministrator
param([switch]$Prefer24GHzForWiFiDirect)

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

if ($Prefer24GHzForWiFiDirect) {
    foreach ($adapter in Get-NetAdapter -Physical -ErrorAction SilentlyContinue) {
        $preference = Get-NetAdapterAdvancedProperty -Name $adapter.Name -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -eq 'Miracast prefer band' }
        if ($preference.ValidDisplayValues -contains '2.4G') {
            Set-NetAdapterAdvancedProperty -Name $adapter.Name -DisplayName 'Miracast prefer band' `
                -DisplayValue '2.4G' -NoRestart -ErrorAction SilentlyContinue | Out-Null
        }
    }
}
