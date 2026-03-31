# Batch conversion script - Full version (Bass + Drums)
# Usage: .\batch_convert_full.ps1 [-Parallel] [-MaxParallel 4]

param(
    [switch]$Parallel,
    [int]$MaxParallel = 4
)

$scriptPath  = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe   = "C:\\Users\\Usuario1\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
$pythonScript = Join-Path $scriptPath "psarc_to_dr880_full.py"
$psarcFiles  = Get-ChildItem -Path $scriptPath -Filter "*.psarc" | Sort-Object Name
$totalFiles  = $psarcFiles.Count
$startTime   = Get-Date
function Get-Dr880MidiPath {
    param([string]$psarcPath)
    $dir = [System.IO.Path]::GetDirectoryName($psarcPath)
    $base = [System.IO.Path]::GetFileNameWithoutExtension($psarcPath)
    return [System.IO.Path]::Combine($dir, "${base}_DR880.mid")
}
if (-not (Test-Path $pythonExe)) {
    Write-Host "ERROR: Python not found at $pythonExe" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $pythonScript)) {
    Write-Host "ERROR: Conversion script not found: $pythonScript" -ForegroundColor Red
    exit 1
}

$modeLabel = if ($Parallel) { "PARALLEL (max $MaxParallel workers)" } else { "SEQUENTIAL" }
Write-Host "CONVERTING $totalFiles files in mode: $modeLabel"

$successCount = 0
$skipCount = 0
$failureCount = 0

if ($Parallel) {
    Write-Host "Starting conversion in loop mode (parallel not available in this environment)" -ForegroundColor Cyan

    foreach ($file in $psarcFiles) {
        $psarcPath = $file.FullName
        $midiPath  = Get-Dr880MidiPath $psarcPath
        $fileName  = $file.Name

        if (Test-Path $midiPath) {
            Write-Host "SKIP: $fileName" -ForegroundColor DarkGray
            $skipCount++
            continue
        }

        Write-Host "CONVERT: $fileName" -ForegroundColor Yellow
        $fileStart = Get-Date
        $conversionResult = & $pythonExe $pythonScript $psarcPath 2>&1 | Tee-Object -FilePath "convert_output.log" -Append
        $elapsed = [math]::Round(((Get-Date) - $fileStart).TotalSeconds)

        if (Test-Path $midiPath) {
            Write-Host "OK:   $fileName ($elapsed sec)" -ForegroundColor Green
            $successCount++
        } else {
            Write-Host "FAIL: $fileName ($elapsed sec)" -ForegroundColor Red
            $failureCount++
        }
    }

} else {
    Write-Host "Starting sequential conversion..." -ForegroundColor Cyan
    $index = 0
    foreach ($file in $psarcFiles) {
        $index++
        $psarcPath = $file.FullName
        $midiPath  = Get-Dr880MidiPath $psarcPath
        $fileName  = $file.Name
        $progress  = [math]::Round(($index / $totalFiles) * 100)

        if (Test-Path $midiPath) {
            Write-Host "[$index/$totalFiles $progress%] SKIP: $fileName" -ForegroundColor DarkGray
            $skipCount++
            continue
        }

        Write-Host "[$index/$totalFiles $progress%] CONVERT: $fileName" -ForegroundColor Yellow
        $fileStart = Get-Date
        & $pythonExe $pythonScript $psarcPath 2>&1 | Out-Null
        $elapsed = [math]::Round(((Get-Date) - $fileStart).TotalSeconds)

        if (Test-Path $midiPath) {
            Write-Host "OK:   $fileName ($elapsed sec)" -ForegroundColor Green
            $successCount++
        } else {
            Write-Host "FAIL: $fileName" -ForegroundColor Red
            $failureCount++
        }
    }
}

$duration = (Get-Date) - $startTime
$existingMidi = (Get-ChildItem -Path $scriptPath -Filter "*_DR880.mid" -ErrorAction SilentlyContinue | Measure-Object).Count

Write-Host "Conversion completed: Total=$totalFiles, OK=$successCount, SKIP=$skipCount, FAIL=$failureCount, Duration=$($duration.ToString()), MIDI files=$existingMidi" -ForegroundColor Green
cd "C:\Users\Usuario1\MIDI\Rocksmith CDLC PACK"
powershell -NoProfile -ExecutionPolicy Bypass -File .\batch_convert_full.ps1 -Parallel -MaxParallel 8