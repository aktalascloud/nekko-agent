param(
    [Parameter(Mandatory)][string]$ValightSource,
    [Parameter(Mandatory)][string]$Output,
    [string]$Compiler = "glslc.exe"
)
# Rebuild the single-card kernels used by the local NeoHorse profile.
$ErrorActionPreference = 'Stop'
$ref = 'd4f7306e68b9bc7212b456f063717a69aea7dfc2'
if ((git -C $ValightSource rev-parse HEAD) -ne $ref) {throw "Expected Rosetta-Valight $ref"}
$null = New-Item -Path $Output -ItemType Directory -Force
function Build-PolarisShader([string]$source,[string]$name,[string[]]$flags) {
    & $Compiler '--target-env=vulkan1.2' '-O' @flags '-o' "$Output/valight_$name.spv" "$ValightSource/kernels/$source.comp"
    if ($LASTEXITCODE) {throw "glslc failed on $source"}
}
foreach ($q in 'q4k','q6k') {
    Build-PolarisShader "mv_${q}_rpl" $q @('-DXSUM_IN_KERNEL','-DLLAMA_BINDINGS')
    Build-PolarisShader "mv_${q}_rpl" "${q}_add" @('-DXSUM_IN_KERNEL','-DLLAMA_BINDINGS','-DFUSE_ADD')
    Build-PolarisShader "mm3_${q}_rpl" "mm_$q" @('-DLLAMA_BINDINGS')
}
Build-PolarisShader valight_repack repack @()
Build-PolarisShader binop binop @()
# Apply the precision changes to a disposable copy, leaving the pinned source clean.
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("neo-gdn-" + [guid]::NewGuid().ToString('N'))
$kernels = Join-Path $scratch 'kernels'
$null = New-Item -ItemType Directory -Path $kernels
try {
    $kernel = Join-Path $kernels 'gdn_prep.comp'
    $source = [IO.File]::ReadAllText((Resolve-Path "$ValightSource/kernels/gdn_prep.comp").Path)
    [IO.File]::WriteAllText($kernel, $source.Replace("`r`n","`n"))
    git -C $scratch apply --no-index --whitespace=nowarn "$PSScriptRoot/gdn-precision.patch"
    if ($LASTEXITCODE) {throw 'GDN source mismatch'}
    & $Compiler '--target-env=vulkan1.2' '-O' '-o' "$Output/valight_gdn_prep.spv" $kernel
    if ($LASTEXITCODE) {throw 'glslc failed on GDN'}
} finally {
    if (Test-Path -LiteralPath $kernel) {Remove-Item -LiteralPath $kernel -Force}
    [IO.Directory]::Delete($kernels)
    [IO.Directory]::Delete($scratch)
}
& $Compiler '--target-env=vulkan1.2' '-O' '-o' "$Output/neo_t4_expand.spv" "$PSScriptRoot/neo_t4_expand.comp"
if ($LASTEXITCODE) {throw 'glslc failed on Turbo4'}
& $Compiler '--target-env=vulkan1.2' '-O' '-DT4_SLICE=1' '-o' "$Output/neo_t4_slice.spv" "$PSScriptRoot/neo_t4_expand.comp"
if ($LASTEXITCODE) {throw 'glslc failed on Turbo4 head slices'}
& $Compiler '--target-env=vulkan1.2' '-O' '-o' "$Output/neo_t4_decode.spv" "$PSScriptRoot/neo_t4_decode.comp"
if ($LASTEXITCODE) {throw 'glslc failed on Turbo4 GQA'}
Copy-Item -LiteralPath "$ValightSource/LICENSE" -Destination "$Output/LICENSE.Valight"
