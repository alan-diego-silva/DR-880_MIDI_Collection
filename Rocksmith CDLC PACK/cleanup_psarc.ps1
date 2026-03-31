$backup = Join-Path $PWD "cleanup_removed"
if (-not (Test-Path $backup)) { New-Item -ItemType Directory -Path $backup | Out-Null }
$files = Get-ChildItem -Path . -Filter '*.psarc'
$map = @{}
function Normalize([string]$s) {
    $n = $s.ToLower()
    $n = $n -replace '[_:-]+', ' '
    $n = $n -replace '\s+', ' '
    $n = $n -replace '[\p{P}\p{S}]', ''
    if ($n -match '\bstokes\b' -and $n -notmatch '\bthe strokes\b') { $n = $n -replace '\bstokes\b','the strokes' }
    $n = $n.Trim()
    return $n
}
function NormalizeKey([string]$s) {
    $n = $s -replace '(?:\bdd\b|\bndd\b|\b_p\b|\b_p$)', ''
    $n = $n -replace '\b_v?\d+(?:[._]\d+)*\b', ''
    $n = $n -replace '\s+', ' '
    $n = $n.Trim()
    return $n
}

# 1) Rename similarity fix by mapping
$renameCandidates = @()
foreach ($f in $files) {
    $base = [System.IO.Path]::GetFileNameWithoutExtension($f.Name)
    $norm = Normalize($base)
    if ($norm -match '\bstokes\b' -and $norm -notmatch '\bthe strokes\b') {
        $targetNorm = $norm -replace '\bstokes\b','the strokes'
        # keep version suffix and original punctuation in name
        $targetName = $f.Name -replace 'Stokes','The Strokes'
        if ($targetName -ne $f.Name -and -not (Test-Path $targetName)) {
            $renameCandidates += [pscustomobject]@{Source=$f.FullName; Target=Join-Path $PWD $targetName}
        }
    }
}
foreach ($r in $renameCandidates) {
    Rename-Item -Path $r.Source -NewName (Split-Path $r.Target -Leaf)
}

# 2) Rebuild file list and map for dedupe/version cleanup
$files = Get-ChildItem -Path . -Filter '*.psarc'
foreach ($f in $files) {
    $base = [System.IO.Path]::GetFileNameWithoutExtension($f.Name)
    $norm = Normalize($base)
    $key = NormalizeKey($norm)
    $ver = 0
    if ($base -match '_v(\d+)(?:[._](\d+))?') {
        $major = $matches[1]; $minor = $matches[2]
        if ($minor) { $ver = [double]($major + '.' + $minor) } else { $ver = [double]$major }
    } elseif ($base -match 'v(\d+)(?:[._](\d+))?') {
        $major = $matches[1]; $minor = $matches[2]
        if ($minor) { $ver = [double]($major + '.' + $minor) } else { $ver = [double]$major }
    }
    if (-not $map.ContainsKey($key)) { $map[$key] = @() }
    $map[$key] += [pscustomobject]@{File=$f.FullName; Name=$f.Name; Norm=$norm; Version=$ver}
}

$removedCount = 0
$keptCount = 0
foreach ($grp in $map.GetEnumerator() | Where-Object { $_.Value.Count -gt 1 }) {
    $items = $grp.Value | Sort-Object Version, Name
    $keep = $items | Where-Object Version -eq 1 | Sort-Object Name | Select-Object -First 1
    if (-not $keep) { $keep = $items[0] }
    $keptCount += 1
    foreach ($item in $items) {
        if ($item.File -ne $keep.File) {
            $dest = Join-Path $backup $item.Name
            if (Test-Path $dest) { $dest = Join-Path $backup ($item.Name + "_removed") }
            Move-Item -Path $item.File -Destination $dest
            $removedCount++
        }
    }
}

Write-Host "Rename changes applied: $($renameCandidates.Count)" -ForegroundColor Green
Write-Host "Multi-version groups pruned: $keptCount" -ForegroundColor Green
Write-Host "Removed duplicate/multi-version files: $removedCount" -ForegroundColor Green
Write-Host "Cleanup complete. Moved removed files to: $backup" -ForegroundColor Cyan
