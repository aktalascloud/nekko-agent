param([string]$Tools='C:/AI/KoboldCpp/build/toolchain')
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location "$PSScriptRoot/../.."
$env:Path="$Tools/winlibs/mingw64/bin;$env:Path"
if(Test-Path .scratch/cargo/bin/cargo.exe){
    $env:RUSTUP_HOME="$pwd\.scratch\rustup"
    $env:CARGO_HOME="$pwd\.scratch\cargo"
    $env:Path="$env:CARGO_HOME\bin;$env:Path"
    $env:RUSTUP_TOOLCHAIN='1.96.0'
}
if(Test-Path "$Tools/msvc/setup_x64.bat"){
    cmd.exe /d /c "call `"$Tools/msvc/setup_x64.bat`" && set" | ForEach-Object {
        if($_ -match '^(PATH|INCLUDE|LIB|VCToolsInstallDir|WindowsSDKVersion|WindowsSdkBinPath)=(.*)$'){
            [Environment]::SetEnvironmentVariable($Matches[1],$Matches[2],'Process')
        }
    }
}
$env:CARGO_PROFILE_RELEASE_OPT_LEVEL='3'
$env:CARGO_PROFILE_RELEASE_LTO='fat'
$env:CARGO_PROFILE_RELEASE_CODEGEN_UNITS='1'
$env:CARGO_PROFILE_RELEASE_INCREMENTAL='false'
$env:CARGO_BUILD_JOBS='10'
$env:RUSTFLAGS='-C target-cpu=haswell'
$env:CFLAGS_x86_64_pc_windows_msvc='/O2 /Ob3 /arch:AVX2'
$env:CXXFLAGS_x86_64_pc_windows_msvc=$env:CFLAGS_x86_64_pc_windows_msvc
$env:CMAKE_GENERATOR='Ninja'
New-Item -ItemType Directory -Force -Path target/release/build/examples,target/release/build/deps | Out-Null
cargo build --release --locked -p nekkod
