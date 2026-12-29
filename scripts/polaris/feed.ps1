# Run from the repository root after building both Windows packages.
$ErrorActionPreference = 'Stop'
$v = (Get-Content VERSION.txt -Raw).Trim()
$exe = Get-Item "outputs/Nekko-Polaris-$v-Setup.exe"
$zip = Get-Item "outputs/Nekko-Polaris-$v-win-x64.zip"
$sha = [Convert]::ToBase64String([Convert]::FromHexString((Get-FileHash $exe.FullName -Algorithm SHA512).Hash))
@"
version: $v
files:
  - url: $($exe.Name)
    sha512: $sha
    size: $($exe.Length)
path: $($exe.Name)
sha512: $sha
releaseDate: '$([DateTime]::UtcNow.ToString("o"))'
"@ | Set-Content outputs/latest.yml -Encoding utf8NoBOM
Copy-Item scripts/polaris/whats-new.json outputs/whats-new.json -Force
Get-FileHash -Algorithm SHA256 -LiteralPath $exe.FullName,$zip.FullName,'outputs/latest.yml','outputs/whats-new.json' |
    ForEach-Object { $_.Hash.ToLowerInvariant() + '  ' + (Split-Path $_.Path -Leaf) } |
    Set-Content outputs/SHA256SUMS.txt -Encoding ascii
