#Requires -Version 7.4
# Use the primary checkout for caches, even when building in a linked worktree.
# Run in a dedicated PowerShell process. No persistent user or machine variables.
& {
    $ErrorActionPreference = 'Stop'
    $common = git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir
    if ($LASTEXITCODE -ne 0 -or !$common) { throw 'Cannot locate the primary checkout' }
    $root = Split-Path -Parent $common
    $build = Join-Path $root '.scratch/build'
    $paths = @{
        TEMP = 'tmp'
        TMP = 'tmp'
        TMPDIR = 'tmp'
        CARGO_HOME = 'cache/cargo'
        npm_config_cache = 'cache/npm'
        PIP_CACHE_DIR = 'cache/pip'
        ELECTRON_CACHE = 'cache/electron'
        ELECTRON_BUILDER_CACHE = 'cache/electron-builder'
        HF_HUB_CACHE = 'cache/huggingface/hub'
        HF_XET_CACHE = 'cache/huggingface/xet'
        HF_ASSETS_CACHE = 'cache/huggingface/assets'
    }
    foreach ($entry in $paths.GetEnumerator()) {
        $dir = [IO.Directory]::CreateDirectory((Join-Path $build $entry.Value))
        [Environment]::SetEnvironmentVariable($entry.Key, $dir.FullName, 'Process')
    }
    $kit = Join-Path $root '.scratch/vision-kit'
    if (!$env:NEKKO_BUILD_TOOLS -and (Test-Path -LiteralPath $kit -PathType Container)) {
        $env:NEKKO_BUILD_TOOLS = $kit
    }
}
