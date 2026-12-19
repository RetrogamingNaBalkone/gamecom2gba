param([string]$OutputDirectory, [string]$ZigExe = $env:ZIG_EXE, [string]$GbaFix = $env:GBAFIX,
      [switch]$IndyNative, [switch]$IndyCompatibility, [switch]$SkipSonicJam,
      [switch]$IndyOrderedTraffic, [switch]$IndyOrderedMixer, [switch]$IndyStoredContacts,
      [switch]$IndyProfileRanked, [switch]$IndyScheduledMotion, [switch]$IndyScheduledThrottle,
      [switch]$IndyLegacyNative, [switch]$Re2WeaponTrace)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$explicitIndyTiming = $IndyOrderedTraffic -or $IndyOrderedMixer -or $IndyStoredContacts -or
                      $IndyScheduledMotion -or $IndyScheduledThrottle
if (($IndyCompatibility -and ($IndyNative -or $IndyLegacyNative -or $explicitIndyTiming)) -or
    ($IndyLegacyNative -and $explicitIndyTiming)) { throw 'Choose one Indy 500 runtime.' }
$scheduledThrottle = $IndyScheduledThrottle -or !($IndyCompatibility -or $IndyLegacyNative -or $explicitIndyTiming)
$scheduledMotion = $IndyScheduledMotion -or $scheduledThrottle
$storedContacts = $IndyStoredContacts -or $scheduledMotion
if ($IndyProfileRanked -and !$storedContacts) { throw 'Ranked profiling requires stored contacts or scheduled motion.' }
$orderedMixer = $IndyOrderedMixer -or $storedContacts
$orderedTraffic = $IndyOrderedTraffic -or $orderedMixer
$indyVariant = if ($IndyCompatibility) { 'compatibility' }
    elseif ($IndyLegacyNative) { 'native-legacy' }
    elseif ($IndyScheduledThrottle) { 'native-scheduled-throttle' }
    elseif ($IndyScheduledMotion) { 'native-scheduled-motion' }
    elseif ($IndyStoredContacts) { 'native-stored-contacts' }
    elseif ($IndyOrderedMixer) { 'native-ordered-mixer' }
    elseif ($IndyOrderedTraffic) { 'native-ordered-traffic' }
    else { 'native' }
if ($IndyProfileRanked) { $indyVariant += '-profile' }
if (!$OutputDirectory) {
    $OutputDirectory = if ($Re2WeaponTrace) { "$root/build/resident-evil-2/weapon-trace" }
                       elseif ($IndyNative -or $IndyCompatibility -or $IndyLegacyNative -or
                           $explicitIndyTiming -or $IndyProfileRanked) { "$root/build/indy-500/$indyVariant" }
                       else { "$root/dist" }
}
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
$zig = Find-Tool $ZigExe zig "$env:LOCALAPPDATA/Programs/Zig/0.13.0/zig.exe"
$fix = Find-Tool $GbaFix gbafix "$env:LOCALAPPDATA/Programs/gba-tools/gbafix.exe"
$csc = "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
$build = [IO.Directory]::CreateDirectory("$root/build").FullName
$dist = [IO.Directory]::CreateDirectory($OutputDirectory).FullName
$previousCache = $env:ZIG_GLOBAL_CACHE_DIR
$stage = [IO.Directory]::CreateDirectory("$build/$([guid]::NewGuid())").FullName
try {
    $env:ZIG_GLOBAL_CACHE_DIR = "$root/build/zig-cache"
    Run $zig @('cc','-target','arm-freestanding-eabi','-mcpu=arm7tdmi','-c',"$root/gba/duke3d/start.S",'-o',"$stage/start.o")
    Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-Oz','-ffreestanding','-fno-unwind-tables','-fno-exceptions','-Wall','-Werror','-c',"$root/gba/duke3d/duke.c",'-o',"$stage/duke.o")
    Run $zig @('ld.lld','--oformat=binary','-T',"$root/gba/duke3d/rom.ld","$stage/start.o","$stage/duke.o",'-o',"$stage/runtime.bin")
    Run $fix @("$stage/runtime.bin",'-tDUKE-GAMECOM','-cGDUP','-m00')
    Run $zig @('cc','-target','arm-freestanding-eabi','-mcpu=arm7tdmi','-c',"$root/gba/resident-evil-2/start.S",'-o',"$stage/re2-start.o")
    $objects = @("$stage/re2-start.o")
    foreach ($source in (Get-ChildItem "$root/gba/resident-evil-2/*.c")) {
        $object = "$stage/re2-$($source.BaseName).o"
        $re2Flags = @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-Oz','-ffreestanding','-fno-unwind-tables','-fno-exceptions','-Wall','-Werror')
        if ($Re2WeaponTrace) { $re2Flags += '-DRE2_TRACE_WEAPON' }
        Run $zig ($re2Flags + @('-c',$source.FullName,'-o',$object))
        $objects += $object
    }
    Run $zig (@('ld.lld','--oformat=binary','-T',"$root/gba/resident-evil-2/rom.ld") + $objects + @('-o',"$stage/re2.bin"))
    Run $fix @("$stage/re2.bin",'-tRE2-GAMECOM','-cGRE2','-m00')
    Run $zig @('cc','-target','arm-freestanding-eabi','-mcpu=arm7tdmi','-c',"$root/gba/indy-500/start.S",'-o',"$stage/indy-start.o")
    $objects = @("$stage/indy-start.o")
    $indySources = if ($IndyCompatibility) {
        Get-ChildItem "$root/gba/*.c","$root/gba/indy-500/*.c" | Where-Object { $_.Name -notlike 'native_*' }
    } else {
        Get-ChildItem "$root/gba/indy-500/native_*.c"
    }
    foreach ($source in $indySources) {
        $object = "$stage/indy-$($source.BaseName).o"
        $mode = if (@('sm8500','gamecom','pcm_isr','audio') -contains $source.BaseName) { 'arm-freestanding-eabi' } else { 'thumb-freestanding-eabi' }
        $flags = @('cc','-target',$mode,'-mcpu=arm7tdmi','-O2','-ffreestanding','-fno-unwind-tables','-fno-exceptions','-Wall','-Werror')
        if ($orderedTraffic) { $flags += '-DINDY_ORDERED_TRAFFIC' }
        if ($orderedMixer) { $flags += '-DINDY_ORDERED_MIXER' }
        if ($storedContacts) { $flags += '-DINDY_STORED_CONTACTS' }
        if ($scheduledMotion) { $flags += '-DINDY_SCHEDULED_MOTION' }
        if ($scheduledThrottle) { $flags += '-DINDY_SCHEDULED_THROTTLE' }
        if ($IndyProfileRanked) { $flags += '-DINDY_PROFILE_RANKED' }
        Run $zig ($flags + @('-c',$source.FullName,'-o',$object))
        $objects += $object
    }
    Run $zig (@('ld.lld','-T',"$root/gba/indy-500/rom.ld") + $objects + @('-o',"$stage/indy.elf"))
    Run $zig @('objcopy','-O','binary',"$stage/indy.elf","$stage/indy.bin")
    $indyResource = if ($IndyCompatibility) { 'indy-500-compat' } else { 'indy-500-native' }
    $indyElfDirectory = [IO.Directory]::CreateDirectory("$build/indy-500/$indyVariant").FullName
    Copy-Item "$stage/indy.elf" "$indyElfDirectory/runtime.elf"
    Run $fix @("$stage/indy.bin",'-tINDY-GAMECOM','-cGIND','-m00')
    $resources = @("/resource:$stage/runtime.bin,runtime","/resource:$stage/re2.bin,resident-evil-2","/resource:$stage/indy.bin,$indyResource")
    $sources = @(Get-ChildItem "$root/converter/*.cs","$root/converter/duke3d/*.cs","$root/converter/resident-evil-2/*.cs","$root/converter/indy-500/*.cs" | ForEach-Object FullName)
    Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-O2','-ffreestanding','-Wall','-Werror','-c',"$root/gba/mortal-kombat-trilogy/main.c",'-o',"$stage/mkt.o")
    Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-c',"$root/gba/mortal-kombat-trilogy/div.S",'-o',"$stage/mkt-div.o")
    Run $zig @('ld.lld','--oformat=binary','-T',"$root/gba/duke3d/rom.ld","$stage/start.o","$stage/mkt-div.o","$stage/mkt.o",'-o',"$stage/mkt.bin")
    Run $fix @("$stage/mkt.bin",'-tMK-TRILOGY','-cGMKT','-m00')
    $resources += "/resource:$stage/mkt.bin,mortal-kombat-trilogy"
    $sources += @(Get-ChildItem "$root/converter/mortal-kombat-trilogy/*.cs" | ForEach-Object FullName)
    Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-O2','-ffreestanding','-Wall','-Werror','-c',"$root/gba/batman-robin/main.c",'-o',"$stage/batman.o")
    Run $zig @('ld.lld','-T',"$root/gba/batman-robin/rom.ld","$stage/start.o","$stage/mkt-div.o","$stage/batman.o",'-o',"$stage/batman.elf")
    Run $zig @('objcopy','-O','binary',"$stage/batman.elf","$stage/batman.bin")
    Run $fix @("$stage/batman.bin",'-tBATMAN-ROBIN','-cGBAR','-m00')
    $resources += "/resource:$stage/batman.bin,batman-robin"
    Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-DBATMAN_CALIBRATED','-O2','-ffreestanding','-Wall','-Werror','-c',"$root/gba/batman-robin/main.c",'-o',"$stage/batman-calibrated.o")
    Run $zig @('ld.lld','-T',"$root/gba/batman-robin/rom.ld","$stage/start.o","$stage/mkt-div.o","$stage/batman-calibrated.o",'-o',"$stage/batman-calibrated.elf")
    Run $zig @('objcopy','-O','binary',"$stage/batman-calibrated.elf","$stage/batman-calibrated.bin")
    Run $fix @("$stage/batman-calibrated.bin",'-tBATMAN-ROBIN','-cGBAR','-m00')
    $resources += "/resource:$stage/batman-calibrated.bin,batman-robin-calibrated"
    $sources += @(Get-ChildItem "$root/converter/batman-robin/*.cs" | ForEach-Object FullName)
    $defines = @()
    if (!$SkipSonicJam) {
        Run $zig @('cc','-target','arm-freestanding-eabi','-mcpu=arm7tdmi','-c',"$root/gba/sonic-jam/start.S",'-o',"$stage/sonic-start.o")
        $objects = @("$stage/sonic-start.o")
        foreach ($source in (Get-ChildItem "$root/gba/sonic-jam/*.c")) {
            $object = "$stage/sonic-$($source.BaseName).o"
            Run $zig @('cc','-target','thumb-freestanding-eabi','-mcpu=arm7tdmi','-O2','-ffreestanding','-fno-unwind-tables','-fno-exceptions','-Wall','-Werror','-c',$source.FullName,'-o',$object)
            $objects += $object
        }
        Run $zig (@('ld.lld','-T',"$root/gba/sonic-jam/rom.ld") + $objects + @('-o',"$stage/sonic.elf"))
        Run $zig @('objcopy','-O','binary',"$stage/sonic.elf","$stage/sonic.bin")
        Copy-Item "$stage/sonic.elf" ([IO.Directory]::CreateDirectory("$build/sonic-jam").FullName + "/runtime.elf")
        Run $fix @("$stage/sonic.bin",'-tSONIC-JAM-GC','-cGSNJ','-m00')
        $resources += "/resource:$stage/sonic.bin,sonic-jam"
        $sources += @(Get-ChildItem "$root/converter/sonic-jam/*.cs" | ForEach-Object FullName)
        $defines += '/define:SONIC_JAM'
    }
    $executable = 'gamecom2gba.exe'
    $stagedExe = Join-Path $stage $executable
    Run $csc (@('/nologo','/optimize+','/reference:System.IO.Compression.dll',"/out:$stagedExe") + $defines + $resources + $sources)
    $target = Join-Path $dist $executable
    if ([IO.File]::Exists($target)) {
        $backup = "$stage/previous.exe"
        [IO.File]::Replace($stagedExe, $target, $backup, $true)
    } else { [IO.File]::Move($stagedExe, $target) }
    Write-Output $target
} finally {
    $env:ZIG_GLOBAL_CACHE_DIR = $previousCache
    $resolvedStage = Get-Item -LiteralPath $stage -Force
    if ((Split-Path -LiteralPath $resolvedStage.FullName) -eq $build -and
        !($resolvedStage.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Remove-Item -LiteralPath $resolvedStage.FullName -Force -Recurse
    }
}
