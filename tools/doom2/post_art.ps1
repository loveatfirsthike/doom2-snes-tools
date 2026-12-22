# Doom II build: host steps between the art/levels Amiga job and doom2_build.job (run from the project root).
# env D2_FX = tree (default doom2-fx), D2_SLOTS = this cartridge's level slots (default: Episode 1's).
$ErrorActionPreference = 'Stop'
$fx = if ($env:D2_FX) { $env:D2_FX } else { 'doom2-fx' }
$slots = if ($env:D2_SLOTS) { $env:D2_SLOTS -split ' ' } else { 'E1M1','E1M2','E1M3','E1M4','E1M5','E1M6','E1M7','E1M8','E1M9','E2M1' }
py tools\heretic\heretic_skyfix.py --fx $fx
py -I tools\doom2\doom2_textab.py --fx $fx   # per-level wall tables (after MKTEX)
$skip = $slots + @('E2M2','E2M5','E2M7','E3M5')
$retail = (Get-ChildItem "$fx\HD2\REALITY2\LEVELS" -Directory).Name | Where-Object { $_ -notin $skip }   # disabled slots hold stale files
py -I tools\doom2\doom2_objfix.py --fx $fx --shift-only @retail
$now = Get-Date
foreach ($f in 'rlwalls.a','rlwallimgdef0.a','rlwallimgdef1.a','rlcutdata.a','rlcutdef.a','rlstatus.a','musicdrv.a','MUSICDAT.A','rlsound.a','rllevels.a','rltextures.a') {
    $p = "$fx\HD\source\$f"; if (Test-Path $p) { (Get-Item $p).LastWriteTime = $now }
}
