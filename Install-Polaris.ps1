$ErrorActionPreference = 'Stop'
$dest = Join-Path $env:LOCALAPPDATA 'Programs\Nekko Polaris'
$exe = Join-Path $dest 'runtime\NekkoAgent.exe'
$launcher = Join-Path $dest 'Start-Polaris.cmd'
if (!(Test-Path "$PSScriptRoot\runtime\resources\bin\nekkod.exe")) {
    throw 'Extract the complete Nekko Polaris archive first.'
}
if ((Test-Path $dest) -and !(Test-Path $launcher)) {
    throw "Unexpected existing directory: $dest"
}
if (Get-Process NekkoAgent -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) {
    throw 'Close Nekko Polaris before updating.'
}
if ($PSScriptRoot -ne $dest) {
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    foreach ($name in 'runtime','Start-Polaris.cmd','LICENSE','README.md','README.ru.md','docs','scripts','VERSION.txt') {
        $source = Join-Path $PSScriptRoot $name
        if (Test-Path $source) {
            if ($name -eq 'docs' -or $name -eq 'scripts') {
                New-Item -ItemType Directory -Path "$dest\$name" -Force | Out-Null
                $files = if ($name -eq 'docs') { 'aio-gpt.md','aio-gpt.sha256' } else { 'check-aio.py','install-tinyasr.py','install-tiny-vanya.py' }
                foreach ($file in $files) { Copy-Item -LiteralPath "$source\$file" -Destination "$dest\$name" -Force }
            } else {
                Copy-Item -LiteralPath $source -Destination $dest -Recurse -Force
            }
        }
    }
}
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in 'DesktopDirectory','Programs') {
    $path = Join-Path ([Environment]::GetFolderPath($folder)) 'Nekko Polaris.lnk'
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $launcher
    $link.WorkingDirectory = $dest
    $link.IconLocation = if (Test-Path "$dest\Nekko.ico") { "$dest\Nekko.ico,0" } else { "$exe,0" }
    $link.Save()
}
Write-Host "Installed Nekko Polaris in $dest"
