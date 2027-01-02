param([string]$Polaris='../Polaris-llama-atomic/runtime/bin',[switch]$Prepare)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location "$PSScriptRoot/../.."
$bin=(Resolve-Path runtime/resources/bin).Path
if(!$bin.StartsWith("$pwd\runtime\") -or !(Test-Path "$bin/atomic/python/python.exe")){throw 'Extract verified Nekko base first'}
$atomic="$bin/atomic"
$sd="$bin/diffusion"
if($Prepare){
    if(!(Test-Path "$Polaris/llama-server.exe")){throw 'Missing Polaris Vulkan server'}
    foreach($name in '.kpack','atomic/.kpack','atomic/bin','atomic/terminal','diffusion/rocblas'){
        $dir=Join-Path $bin $name
        if(Test-Path $dir){
            $resolved=(Resolve-Path -LiteralPath $dir).Path
            if(!$resolved.StartsWith("$bin\")){throw $resolved}
            Remove-Item -LiteralPath $resolved -Recurse -Force
        }
    }
    foreach($name in 'amd_comgr.dll','amdhip64_7.dll','hipblas.dll','libhipblaslt.dll','libomp.dll','libtensilelite-host.dll','origami.dll','rocblas.dll','rocm_kpack.dll','rocsolver.dll','sd-cli.exe','sd-server.exe','media/audio/model_specs/yue2.json'){
        $path=Join-Path $sd $name
        if(Test-Path $path){Remove-Item -LiteralPath $path -Force}
    }
    New-Item -ItemType Directory -Path "$atomic/bin" | Out-Null
    if (Test-Path "$Polaris/valight") {
        New-Item -ItemType Directory "$atomic/valight" -Force | Out-Null
        Copy-Item "$Polaris/valight/*" "$atomic/valight" -Force
    }
    Copy-Item "$Polaris/*.dll","$Polaris/llama-server.exe" "$atomic/bin"
    if(Test-Path "$Polaris/libgcc_s_seh-1.dll"){Copy-Item "$Polaris/libgcc_s_seh-1.dll","$Polaris/libstdc++-6.dll","$Polaris/libwinpthread-1.dll","$Polaris/libgomp-1.dll","$Polaris/libdl.dll" $sd}
    Copy-Item .scratch/whisper/bin/whisper-cli.exe $sd -Force
    'bed7848a1 Vulkan Polaris NeoHorse Precision' | Set-Content "$atomic/version.txt"
    g++ -O3 -march=haswell -mtune=haswell -ffp-contract=off -shared -static-libgcc -static-libstdc++ apps/desktop/diffusion/rgb8.cpp -o "$sd/nekko-rgb8.dll"
    if ($LASTEXITCODE) { throw 'RGB8 build failed' }
    'cf692c3 Polaris Vulkan' | Set-Content "$sd/version.txt"
    (Get-Content runtime/resources/app-update.yml).Replace('owner: feravolt','owner: aktalascloud') | Set-Content runtime/resources/app-update.yml
    node scripts/polaris/desktop.cjs
    $env:NEKKO_POLARIS_VERSION=(Get-Content VERSION.txt -Raw).Trim()
    node apps/cli/scripts/bundle-app.mjs
    New-Item -ItemType Directory -Force runtime/resources/cli | Out-Null
    Copy-Item apps/cli/app-dist/nekko-agent-cli.cjs runtime/resources/cli/nekko-agent-cli.cjs -Force
} else {
    Copy-Item target/release/nekkod.exe,target/release/pdfium.dll $bin -Force
    # A CPU-only ORT build may leave an empty delay-load placeholder.
    if ((Get-Item target/release/DirectML.dll -ErrorAction SilentlyContinue).Length -gt 0) {
        Copy-Item target/release/DirectML.dll $bin -Force
    }
    Copy-Item .scratch/sd/bin/sd-cli.exe,.scratch/sd/bin/sd-server.exe $sd -Force
}
Copy-Item apps/desktop/atomic/launch.py $atomic -Force
Copy-Item apps/desktop/resources/bin/nekko-tinyasr.exe,apps/desktop/resources/bin/LICENSE.tinyasr,apps/desktop/resources/bin/LICENSE.silero-vad $bin -Force
Copy-Item apps/desktop/diffusion/online_media.py,apps/desktop/diffusion/moss.py,apps/desktop/diffusion/speech.py,apps/desktop/diffusion/studio.py $sd -Force
