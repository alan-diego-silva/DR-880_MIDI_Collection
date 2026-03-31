# Batch conversion script for all .psarc files to MIDI
# Usage: .\batch_convert.ps1 [-Parallel $true]

param(
    [bool]$Parallel = $false,
    [int]$MaxParallel = 4
)

$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = "C:\Users\Usuario1\AppData\Local\Programs\Python\Python311\python.exe"
$pythonScript = Join-Path $scriptPath "psarc_to_dr880.py"
$psarcFiles = Get-ChildItem -Path $scriptPath -Filter "*.psarc" | Sort-Object Name

$totalFiles = $psarcFiles.Count
$successCount = 0
$failureCount = 0
$skipCount = 0
$startTime = Get-Date

Write-Host "╔════════════════════════════════════════════════════════════════╗"
Write-Host "║  Rocksmith CDLC to Boss DR-880 MIDI - Batch Converter         ║"
Write-Host "║  Files to convert: $totalFiles" -PadRight 61
Write-Host "║  Parallel mode: $(if ($Parallel) { 'ENABLED' } else { 'SEQUENTIAL' })$(if ($Parallel) { " (max $MaxParallel workers)" } else { '' })" -PadRight 61
Write-Host "╚════════════════════════════════════════════════════════════════╝"
Write-Host ""

$results = @()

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
                $output = & $pythonExe $pythonScript $psarcPath 2>&1
                
                if (Test-Path $midiPath) {
                    Write-Host "✓ OK:   $fileName"
                } else {
                    Write-Host "✗ FAIL: $fileName (MIDI not created)"
                }
            } catch {
                Write-Host "✗ ERR:  $fileName - $_"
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
        Write-Host "[$fileIndex/$totalFiles ($progressPercent%)] " -NoNewline
        
        if (Test-Path $midiPath) {
            Write-Host "⊘ SKIP: $fileName"
            $skipCount++
        } else {
            try {
                Write-Host "▶ Converting: $fileName... " -NoNewline
                $output = & $pythonExe $pythonScript $psarcPath 2>&1
                
                if (Test-Path $midiPath) {
                    Write-Host "✓ OK"
                    $successCount++
                    $results += @{
                        File = $fileName
                        Status = "SUCCESS"
                        Time = Get-Date
                    }
                } else {
                    Write-Host "✗ FAIL (MIDI not created)"
                    $failureCount++
                    $results += @{
                        File = $fileName
                        Status = "FAILED"
                        Note = "MIDI file not created"
                    }
                }
            } catch {
                Write-Host "✗ ERROR: $_"
                $failureCount++
                $results += @{
                    File = $fileName
                    Status = "ERROR"
                    Note = $_.Exception.Message
                }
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

# Recount for parallel mode
if ($Parallel) {
    $midiFiles = Get-ChildItem -Path $scriptPath -Filter "*_DR880.mid" | Measure-Object | Select-Object -ExpandProperty Count
    Write-Host "║  Total MIDI files generated: $midiFiles" -PadRight 61
} else {
    Write-Host "║  Total files processed: $totalFiles"
    Write-Host "║  ✓ Successful:  $successCount"
    Write-Host "║  ⊘ Skipped:     $skipCount"
    Write-Host "║  ✗ Failed:      $failureCount"
}

Write-Host "║  Duration: $(""$($duration.Hours)h $($duration.Minutes)m $($duration.Seconds)s"")" -PadRight 61
Write-Host "╚════════════════════════════════════════════════════════════════╝"

# Final status check
$existingMidi = Get-ChildItem -Path $scriptPath -Filter "*_DR880.mid" 2>$null | Measure-Object | Select-Object -ExpandProperty Count
Write-Host ""
Write-Host "Final status: $existingMidi MIDI files present in directory"

if ($existingMidi -eq 0) {
    Write-Host "⚠ WARNING: No MIDI files were created. Possible issues:"
    Write-Host "  1. psarc CLI tool not installed - install from: https://github.com/maxton/psarc"
    Write-Host "  2. No bass tracks in the CDLC files"
    Write-Host "  3. Check error messages above for details"
}
