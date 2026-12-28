param([string]$Tools='C:/AI/KoboldCpp/build/toolchain')
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location "$PSScriptRoot/../.."
$env:Path="$Tools/winlibs/mingw64/bin;$env:Path"
$zip='.scratch/whisper.zip'
if(!(Test-Path $zip)){
    curl.exe -fsSL --retry 3 'https://codeload.github.com/ggml-org/whisper.cpp/zip/refs/tags/v1.9.6' -o $zip
}
if((Get-FileHash $zip).Hash -ne 'b30a7eb598a85356d85ef31e1116b2dd22edeeb45393262cc2ee40ba64745011'){
    throw 'Whisper source hash mismatch'
}
tar.exe -xf $zip -C .scratch
$cpu='.scratch/whisper.cpp-1.9.6/ggml/src/ggml-cpu/ggml-cpu.c'
(Get-Content $cpu -Raw).Replace('#if _WIN32_WINNT >= 0x0602','#if _WIN32_WINNT >= 0x0602 && defined(THREAD_POWER_THROTTLING_CURRENT_VERSION)') | Set-Content $cpu -NoNewline
$flags='-O3 -DNDEBUG -mtune=haswell -mstackrealign'
cmake -S .scratch/whisper.cpp-1.9.6 -B .scratch/whisper -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_FLAGS_RELEASE=$flags" "-DCMAKE_CXX_FLAGS_RELEASE=$flags" -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF -DWHISPER_SDL2=OFF -DWHISPER_CURL=OFF -DBUILD_SHARED_LIBS=OFF
ninja -C .scratch/whisper -j 3 whisper-cli

# Pinned ABI for the persistent Vulkan worker. Keep whisper-cli as the fallback.
$bundle = '.scratch/whisper-vulkan.zip'
$hash = 'd2fcb589269d1a70ae164f1402adba977aad3504579dfb50fe993674527be11e'
if (!(Test-Path $bundle)) {
    Invoke-WebRequest 'https://api.nuget.org/v3-flatcontainer/whisper.net.runtime.vulkan/1.9.6/whisper.net.runtime.vulkan.1.9.6.nupkg' -OutFile $bundle
}
if ((Get-FileHash $bundle).Hash -ne $hash) { throw 'Unexpected Whisper Vulkan package' }
$dest = New-Item -Type Directory -Force .scratch/whisper-vulkan
$zipFile = [IO.Compression.ZipFile]::OpenRead((Resolve-Path $bundle).Path)
try {
    foreach ($name in 'whisper','ggml-whisper','ggml-cpu-whisper','ggml-base-whisper','ggml-vulkan-whisper') {
        $entry = $zipFile.GetEntry("build/win-x64/$name.dll")
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, "$dest/$name.dll", $true)
    }
} finally { $zipFile.Dispose() }
