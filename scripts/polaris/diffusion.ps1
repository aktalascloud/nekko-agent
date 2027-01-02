param([string]$Tools='C:/AI/KoboldCpp/build/toolchain',[string]$Vk='C:/AI/KoboldCpp/build/src/koboldcpp')
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location "$PSScriptRoot/../.."
if (!(Select-String -LiteralPath 'vendor/stable-diffusion.cpp/src/model_loader.cpp' -SimpleMatch 'polaris_tensor_reader' -Quiet)) {
    git -C vendor/stable-diffusion.cpp apply --check "$PSScriptRoot/diffusion-dio.patch"
    if ($LASTEXITCODE) {throw 'Incompatible diffusion model loader'}
    git -C vendor/stable-diffusion.cpp apply "$PSScriptRoot/diffusion-dio.patch"
    if ($LASTEXITCODE) {throw 'Direct I/O patch failed'}
}
$env:Path="$Tools/winlibs/mingw64/bin;$Vk/kcpp_src/bin;$env:Path"
$flags='-O3 -DNDEBUG -march=haswell -mtune=haswell -mstackrealign -fno-lto -fno-semantic-interposition -fomit-frame-pointer -falign-functions=32'
$opts=@('-G','Ninja','-DCMAKE_BUILD_TYPE=Release',"-DCMAKE_C_FLAGS_RELEASE=$flags","-DCMAKE_CXX_FLAGS_RELEASE=$flags",'-DGGML_NATIVE=OFF','-DGGML_AVX2=ON','-DGGML_FMA=ON','-DGGML_F16C=ON','-DGGML_CCACHE=OFF',"-DVulkan_INCLUDE_DIR=$Vk/include/vulkan","-DVulkan_LIBRARY=$Vk/kcpp_src/lib/vulkan-1.lib","-DVulkan_GLSLC_EXECUTABLE=$Vk/kcpp_src/bin/glslc.exe","-DCMAKE_PREFIX_PATH=$Tools/spirv-headers-sdk")
cmake -S vendor/stable-diffusion.cpp -B .scratch/sd @opts -DSD_VULKAN=ON -DSD_OPENSSL=OFF -DSD_SERVER_BUILD_FRONTEND=OFF -DSD_BUILD_EXAMPLES=ON -DSD_WEBM=OFF -DSD_WEBP=OFF -DBUILD_SHARED_LIBS=OFF
ninja -C .scratch/sd -j 6 sd-server sd-cli
