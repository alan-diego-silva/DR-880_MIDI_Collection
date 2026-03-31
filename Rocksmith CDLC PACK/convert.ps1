#!/usr/bin/env pwsh
# Simple wrapper to run psarc conversions with proper Python path

param(
    [string]$PsarcFile
)

$pythonExe = "C:\Users\Usuario1\AppData\Local\Programs\Python\Python311\python.exe"

if (-not (Test-Path $pythonExe)) {
    Write-Host "ERROR: Python not found at $pythonExe" -ForegroundColor Red
    exit 1
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$psarcScript = Join-Path $scriptDir "psarc_to_dr880.py"

if (-not (Test-Path $psarcScript)) {
    Write-Host "ERROR: psarc_to_dr880.py not found" -ForegroundColor Red
    exit 1
}

if ([string]::IsNullOrEmpty($PsarcFile)) {
    Write-Host "Usage: convert.ps1 <psarc_file>"
    exit 1
}

Write-Host "Converting: $PsarcFile"
&  $pythonExe $psarcScript $PsarcFile
