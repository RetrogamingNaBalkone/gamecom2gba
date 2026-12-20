# Run after testing the converter built with build.ps1 -OutputDirectory.
param([Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$exe = Get-Item -LiteralPath (Join-Path $OutputDirectory 'gamecom2gba.exe')
$version = $exe.VersionInfo.ProductVersion
if (!$version -or !(Select-String -LiteralPath "$root/CHANGELOG.md" -Pattern "^## $([regex]::Escape($version))$" -Quiet)) {
    throw "Missing changelog for converter version $version"
}
$zip = Join-Path $exe.DirectoryName "gamecom2gba-$version-windows.zip"
$files = @($exe.FullName, "$root/docs/README.txt", "$root/LICENSE")
Compress-Archive -LiteralPath $files -DestinationPath $zip -Force
Get-FileHash -LiteralPath $zip -Algorithm SHA256
