param([string]$Package='.scratch/NekkoAgent-0.12.1022-x64.exe',
      [string]$SevenZip='C:/Program Files/7-Zip/7z.exe')
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location "$PSScriptRoot/../.."
if((Get-FileHash $Package).Hash -ne 'cbac1d1972d4ad619c810deaa67676317befc8fdec27c5a0668400c031e8aade'){
    throw 'Unexpected base package hash'
}
if(Test-Path runtime){throw 'Use a clean workspace or keep the existing runtime'}
& $SevenZip x $Package '-o.scratch/portable' '-ir!app-64.7z' -y | Out-Null
$payload=Get-ChildItem .scratch/portable -Recurse -Filter app-64.7z | Select-Object -First 1
if(!$payload){throw 'Missing payload'}
& $SevenZip x $payload.FullName '-oruntime' -y | Out-Null
Get-ChildItem runtime/resources/bin -Name
