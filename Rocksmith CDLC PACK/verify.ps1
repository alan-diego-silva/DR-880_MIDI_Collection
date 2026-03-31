# Test script to verify psarc availability and test a single conversion

$pythonExe = "C:\Users\Usuario1\AppData\Local\Programs\Python\Python311\python.exe"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$psarcScript = Join-Path $scriptDir "psarc_to_dr880_lite.py"

Write-Host "Rocksmith CDLC to MIDI - Verification Test"
Write-Host "════════════════════════════════════════════════════════════"
Write-Host ""

# Test 1: Python
Write-Host "Test 1: Python availability..." -NoNewline
if (Test-Path $pythonExe) {
    $version = & $pythonExe --version 2>&1
    Write-Host " ✓ $version" -ForegroundColor Green
} else {
    Write-Host " ✗ Not found at $pythonExe" -ForegroundColor Red
    Write-Host "Install from: https://www.python.org/downloads/"
    exit 1
}

# Test 2: mido module
Write-Host "Test 2: mido module..." -NoNewline
try {
    & $pythonExe -c "import mido" 2>$null
    if ($?) {
        Write-Host " ✓ Installed" -ForegroundColor Green
    } else {
        Write-Host " ✗ Not installed" -ForegroundColor Red
    }
} catch {
    Write-Host " ✗ Error" -ForegroundColor Red
}

# Test 3: psarc CLI
Write-Host "Test 3: psarc CLI..." -NoNewline
try {
    $psarcOutput = psarc --help 2>&1
    if ($?) {
        Write-Host " ✓ Found in PATH" -ForegroundColor Green
    } else {
        # Check if in current directory
        $localPsarc = Join-Path $scriptDir "psarc.exe"
        if (Test-Path $localPsarc) {
            Write-Host " ✓ Found in folder" -ForegroundColor Green
        } else {
            Write-Host " ✗ Not found" -ForegroundColor Red
            Write-Host ""
            Write-Host "Download from: https://github.com/maxton/psarc/releases"
            Write-Host "Then copy psarc.exe to: $scriptDir"
            exit 1
        }
    }
} catch {
    Write-Host " ✗ Not accessible" -ForegroundColor Red
}

# Test 4: Script file
Write-Host "Test 4: Conversion script..." -NoNewline
if (Test-Path $psarcScript) {
    Write-Host " ✓ Found" -ForegroundColor Green
} else {
    Write-Host " ✗ Not found at $psarcScript" -ForegroundColor Red
    exit 1
}

# Test 5: Test file availability
Write-Host "Test 5: Test .psarc files..." -NoNewline
$testFiles = Get-ChildItem -Path $scriptDir -Filter "*.psarc" | Measure-Object | Select-Object -ExpandProperty Count
if ($testFiles -gt 0) {
    Write-Host " ✓ Found $testFiles files" -ForegroundColor Green
} else {
    Write-Host " ✗ No .psarc files found" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "════════════════════════════════════════════════════════════"
Write-Host "✓ All prerequisites met! Ready to convert." -ForegroundColor Green
Write-Host ""
Write-Host "Next: Run .\batch_convert_lite.ps1"
Write-Host ""
