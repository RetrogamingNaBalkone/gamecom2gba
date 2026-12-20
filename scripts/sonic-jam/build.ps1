param([string]$OutputDirectory, [string]$ResourceBaseline,
      [string]$ZigExe = $env:ZIG_EXE, [string]$GbaFix = $env:GBAFIX)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot)
$build = [IO.Directory]::CreateDirectory("$root/build/sonic-jam").FullName
if (!$OutputDirectory) { $OutputDirectory = "$build/candidate" }
if (![IO.Path]::IsPathRooted($OutputDirectory)) { $OutputDirectory = Join-Path $root $OutputDirectory }
$targetDirectory = [IO.Path]::GetFullPath($OutputDirectory)
if (!$targetDirectory.StartsWith($build + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Sonic Jam candidates must be written below build/sonic-jam.'
}
$dist = [IO.Directory]::CreateDirectory($targetDirectory).FullName
if (!$ResourceBaseline) { $ResourceBaseline = "$root/dist/gamecom2gba.exe" }
function Find-Tool($explicit, $name, $fallback) {
    if ($explicit) { return (Get-Command $explicit -ErrorAction Stop).Source }
    $found = Get-Command $name -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    return (Get-Item -LiteralPath $fallback -ErrorAction Stop).FullName
}
function Run($program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program failed ($LASTEXITCODE)" }
}
function Resource-Bytes($assembly, $name) {
    $source = $assembly.GetManifestResourceStream($name)
    if (!$source) { throw "Missing native resource: $name" }
    $buffer = New-Object IO.MemoryStream
    try { $source.CopyTo($buffer); return ,$buffer.ToArray() }
    finally { $buffer.Dispose(); $source.Dispose() }
}
function Digest([byte[]]$data) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($data)) }
    finally { $sha.Dispose() }
}
$zig = Find-Tool $ZigExe zig "$env:LOCALAPPDATA/Programs/Zig/0.13.0/zig.exe"
$fix = Find-Tool $GbaFix gbafix "$env:LOCALAPPDATA/Programs/gba-tools/gbafix.exe"
$csc = "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
# Loading bytes avoids holding a filesystem lock on the canonical converter.
$baseline = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($ResourceBaseline))
$preserved = @{}
$stage = [IO.Directory]::CreateDirectory("$build/build-$([guid]::NewGuid())").FullName
$previousCache = $env:ZIG_GLOBAL_CACHE_DIR
try {
    $env:ZIG_GLOBAL_CACHE_DIR = "$root/build/zig-cache"
    Run $zig @('cc','-target','arm-freestanding-eabi','-mcpu=arm7tdmi','-c',"$root/gba/sonic-jam/start.S",'-o',"$stage/start.o")
    $objects = @("$stage/start.o")
    foreach ($source in (Get-ChildItem "$root/gba/sonic-jam/*.c")) {
        $object = "$stage/$($source.BaseName).o"
        Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-O2','-ffreestanding','-fno-unwind-tables','-fno-exceptions','-Wall','-Werror','-c',$source.FullName,'-o',$object)
        $objects += $object
    }
    Run $zig (@('ld.lld','-T',"$root/gba/sonic-jam/rom.ld") + $objects + @('-o',"$stage/runtime.elf"))
    Run $zig @('objcopy','-O','binary',"$stage/runtime.elf","$stage/sonic.bin")
    Run $fix @("$stage/sonic.bin",'-tSONIC-JAM-GC','-cGSNJ','-m00')
    $resources = @("/resource:$stage/sonic.bin,sonic-jam")
    $index = 0
    foreach ($name in $baseline.GetManifestResourceNames()) {
        if ($name -in @('sonic-jam','sonic-jam-calibrated')) { continue }
        [byte[]]$data = Resource-Bytes $baseline $name
        $preserved[$name] = Digest $data
        $file = "$stage/resource-$index.bin"
        [IO.File]::WriteAllBytes($file, $data)
        $resources += "/resource:$file,$name"
        $index++
    }
    if (!$preserved.ContainsKey('runtime') -or !$preserved.ContainsKey('resident-evil-2') -or
        !($preserved.ContainsKey('indy-500-native') -or $preserved.ContainsKey('indy-500-compat'))) {
        throw 'The resource baseline must contain Duke, Resident Evil 2 and Indy 500 native resources.'
    }
    $sources = @(Get-ChildItem "$root/converter/*.cs","$root/converter/duke3d/*.cs","$root/converter/resident-evil-2/*.cs","$root/converter/indy-500/*.cs","$root/converter/sonic-jam/*.cs","$root/converter/mortal-kombat-trilogy/*.cs","$root/converter/batman-robin/*.cs" | ForEach-Object FullName)
    $stagedExe = "$stage/gamecom2gba.exe"
    Run $csc (@('/nologo','/optimize+','/reference:System.IO.Compression.dll','/define:SONIC_JAM',"/out:$stagedExe") + $resources + $sources)
    $result = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($stagedExe))
    foreach ($name in $preserved.Keys) {
        if ((Digest (Resource-Bytes $result $name)) -ne $preserved[$name]) {
            throw "Preserved native resource changed: $name"
        }
    }
    $target = Join-Path $dist 'gamecom2gba.exe'
    if ([IO.File]::Exists($target)) { [IO.File]::Replace($stagedExe, $target, "$stage/previous.exe", $true) }
    else { [IO.File]::Move($stagedExe, $target) }
    Copy-Item -LiteralPath "$stage/runtime.elf" -Destination "$dist/runtime.elf" -Force
    Write-Output "$target ($($preserved.Count) other native resources preserved and SHA-256 verified)"
} finally {
    $env:ZIG_GLOBAL_CACHE_DIR = $previousCache
    $resolvedStage = Get-Item -LiteralPath $stage -Force
    if ((Split-Path -LiteralPath $resolvedStage.FullName) -eq $build -and
        !($resolvedStage.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Remove-Item -LiteralPath $resolvedStage.FullName -Force -Recurse
    }
}
