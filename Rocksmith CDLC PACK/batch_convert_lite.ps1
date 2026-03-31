# Batch conversion script for all .psarc files to MIDI (Lite Version - Bass Only)
# Usage: .\batch_convert_lite.ps1 [-Parallel $true]

param(
    [bool]$Parallel = $false,
    [int]$MaxParallel = 4
)

$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = "C:\Users\Usuario1\AppData\Local\Programs\Python\Python311\python.exe"
$pythonScript = Join-Path $scriptPath "psarc_to_dr880_lite.py"
$psarcFiles = Get-ChildItem -Path $scriptPath -Filter "*.psarc" | Sort-Object Name

$totalFiles = $psarcFiles.Count
$successCount = 0
$failureCount = 0
$skipCount = 0
$startTime = Get-Date

if (-not (Test-Path $pythonExe)) {
    Write-Host "ERROR: Python not found at $pythonExe" -ForegroundColor Red
    Write-Host "Install Python 3.11+: https://www.python.org/downloads/"
    exit 1
}

if (-not (Test-Path $pythonScript)) {
    Write-Host "ERROR: $pythonScript not found" -ForegroundColor Red
    exit 1
}

# Check for psarc
try {
    $psarcTest = & psarc --help 2>$null
    $hasPsarc = $?
} catch {
    $hasPsarc = $false
}

if (-not $hasPsarc) {
    Write-Host "ERROR: psarc CLI not found in PATH" -ForegroundColor Red
    Write-Host ""
    Write-Host "Download from: https://github.com/maxton/psarc/releases"
    Write-Host "Then either:"
    Write-Host "  1. Add to Windows PATH"
    Write-Host "  2. Copy psarc.exe to: $scriptPath"
    Write-Host ""
    exit 1
}

Write-Host "╔════════════════════════════════════════════════════════════════╗"
Write-Host "║  Rocksmith CDLC to Boss DR-880 MIDI - Batch Converter         ║"
Write-Host "║  Mode: Bass Only (Fast, Lightweight)                          ║"
Write-Host "║  Files to convert: $totalFiles" -PadRight 61
Write-Host "║  Parallel mode: $(if ($Parallel) { 'ENABLED' } else { 'SEQUENTIAL' })$(if ($Parallel) { " (max $MaxParallel workers)" } else { '' })" -PadRight 61
Write-Host "╚════════════════════════════════════════════════════════════════╝"
Write-Host ""

if ($Parallel) {
    Write-Host "[INFO] Starting parallel batch conversion..."
    
    $psarcFiles | ForEach-Object -Parallel {
        $file = $_
        $scriptPath = $using:scriptPath
        $pythonExe = $using:pythonExe
        $pythonScript = $using:pythonScript
        $psarcPath = $file.FullName
        $midiPath = [System.IO.Path]::ChangeExtension($psarcPath, "_DR880.mid")
        $fileName = $file.Name
        
        if (Test-Path $midiPath) {
            Write-Host "⊘ SKIP: $fileName (MIDI already exists)"
        } else {
            try {
                Write-Host "▶ CONV: $fileName"
                & $pythonExe $pythonScript $psarcPath 2>&1 | Out-Null
                
                if (Test-Path $midiPath) {
                    Write-Host "✓ OK:   $fileName"
                } else {
                    Write-Host "✗ FAIL: $fileName"
                }
            } catch {
                Write-Host "✗ ERR:  $fileName"
            }
        }
    } -ThrottleLimit $MaxParallel
} else {
    Write-Host "[INFO] Starting sequential batch conversion..."
    Write-Host ""
    
    $psarcFiles | ForEach-Object {
        $file = $_
        $psarcPath = $file.FullName
        $midiPath = [System.IO.Path]::ChangeExtension($psarcPath, "_DR880.mid")
        $fileName = $file.Name
        $fileIndex = $psarcFiles.IndexOf($file) + 1
        
        $progressPercent = [math]::Round(($fileIndex / $totalFiles) * 100)
        Write-Host "[$fileIndex/$totalFiles ($progressPercent%)] " -NoNewline -ForegroundColor Cyan
        
        if (Test-Path $midiPath) {
            Write-Host "⊘ SKIP: $fileName" -ForegroundColor DarkGray
            $skipCount++
        } else {
            Write-Host "▶ Converting: $fileName... " -NoNewline
            
            $startFileTime = Get-Date
            & $pythonExe $pythonScript $psarcPath 2>&1 | Out-Null
            $fileTime = (Get-Date) - $startFileTime
            
            if (Test-Path $midiPath) {
                Write-Host "✓ OK (" ($fileTime.TotalSeconds -as [int]) "s)" -ForegroundColor Green
                $successCount++
            } else {
                Write-Host "✗ FAIL" -ForegroundColor Red
                $failureCount++
            }
        }
    }
}

$endTime = Get-Date
$duration = $endTime - $startTime

Write-Host ""
Write-Host "╔════════════════════════════════════════════════════════════════╗"
Write-Host "║  Batch Conversion Summary                                      ║"
Write-Host "╠════════════════════════════════════════════════════════════════╣"
Write-Host "║  Total files processed: $totalFiles" -PadRight 61
Write-Host "║  ✓ Successful:  $successCount" -PadRight(61)
Write-Host "║  ⊘ Skipped:     $skipCount" -PadRight(61)
Write-Host "║  ✗ Failed:      $failureCount" -PadRight(61)
Write-Host "║  Duration: $(""$($duration.Hours)h $($duration.Minutes)m $($duration.Seconds)s"")" -PadRight 61
Write-Host "╚════════════════════════════════════════════════════════════════╝"

$existingMidi = Get-ChildItem -Path $scriptPath -Filter "*_DR880.mid" 2>$null | Measure-Object | Select-Object -ExpandProperty Count
Write-Host ""
Write-Host "Final status: $existingMidi MIDI files created"

if ($existingMidi -eq 0) {
    Write-Host "⚠ No MIDI files were created. Check:" -ForegroundColor Yellow
    Write-Host "  1. psarc tool is in PATH or folder"
    Write-Host "  2. .psarc files contain _bass.xml"
    Write-Host "  3. Error messages above for details"
}
