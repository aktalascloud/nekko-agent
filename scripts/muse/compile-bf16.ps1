param(
 [Parameter(Mandatory)][string]$Engine,
 [Parameter(Mandatory)][string]$Build,
 [string]$Tools=$env:NEKKO_BUILD_TOOLS
)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
if (-not $Tools) { throw "Pass -Tools or set NEKKO_BUILD_TOOLS" }
$Engine=(Resolve-Path -LiteralPath $Engine).Path
$Build=(Resolve-Path -LiteralPath $Build).Path
Set-Location -LiteralPath $PSScriptRoot
$vc="$Tools\msvc\Contents\VC\Tools\MSVC\14.44.35207"
$sdk="$Tools\sdk\c"
$inc="$sdk\Include\10.0.26100.0"
$llvm="$Tools\hip\Lib\site-packages\_rocm_sdk_devel\lib\llvm\bin"
$env:PATH="$llvm;$vc\bin\Hostx64\x64;$sdk\bin\10.0.26100.0\x64;$env:PATH"
$env:LIB="$vc\lib\x64;$sdk\um\x64;$sdk\ucrt\x64"
$env:INCLUDE="$vc\include;$inc\um;$inc\shared;$inc\ucrt;$inc\winrt;$inc\cppwinrt"
& "$llvm\clang++.exe" -std=c++20 -O3 -march=haswell -mtune=haswell -flto=thin -fuse-ld=lld -D_DLL -D_MT -Xclang --dependent-lib=msvcrt -I "$Engine\third_party\strata-ggml\ggml\include" -I "$Engine\src\glimmer" -I "$Engine\include" -shared directquant.cpp "$Build\ggml\src\ggml-base.lib" -o directquant.dll -Xlinker /opt:lldltojobs=2
