#!/usr/bin/env powershell
<#
.DESCRIPTION
Convert Rocksmith CDLC to Boss DR-880 MIDI files
Uses native Windows tools (psarc.exe + Python)
#>

param(
    [string]$Pattern = "*.psarc",
    [string]$OutputDir = "..\..\Boss DR-880 MIDI files",
    [switch]$Verbose
)

$ErrorActionPreference = "Continue"
Set-StrictMode -Version Latest

# Detect Python
$pythonExe = py
if (-not (Get-Command $pythonExe -ErrorAction SilentlyContinue)) {
    Write-Error "Python not found. Install from python.org or Microsoft Store"
    exit 1
}

# Verify mido
try {
    & $pythonExe -c "import mido" 2>&1 | Out-Null
} catch {
    Write-Host "[WARN] mido not found. Installing..." -ForegroundColor Yellow
    & $pythonExe -m pip install mido -q
}

# Get all PSARC files
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$psarcFiles = Get-ChildItem -Path $scriptDir -Filter $Pattern | Sort-Object Name

Write-Host "[INFO] Found $($psarcFiles.Count) PSARC files" -ForegroundColor Cyan
Write-Host "[INFO] Working directory: $scriptDir" -ForegroundColor Cyan

$success = 0
$failed = 0

foreach ($file in $psarcFiles) {
    $psarcPath = $file.FullName
    $midiName = [System.IO.Path]::GetFileNameWithoutExtension($file.Name) + "_DR880.mid"
    $midiPath =  Join-Path $OutputDir $midiName

    # Create output directory
    if (-not (Test-Path $OutputDir)) {
        New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
    }

    Write-Host ""
    Write-Host "[>>] Converting: $($file.Name)" -ForegroundColor Yellow

    # Extract and convert using Python
    $tempDir = "$env:TEMP\psarc_$([System.Guid]::NewGuid().toString().substring(0,8))"
    New-Item -ItemType Directory -Path $tempDir -Force | Out-Null

    try {
        # Run psarc.exe to extract
        Write-Host "    Extracting..." -ForegroundColor Gray
        $psarcExe = Join-Path $scriptDir "psarc.exe"
        $output = & $psarcExe -x $psarcPath 2>&1
        Write-Host $output | Out-Null

        # Find bass.xml
        $bassXml = Get-ChildItem -Path $tempDir -Recurse -Filter "*bass.xml" -ErrorAction SilentlyContinue | Select-Object -First 1

        if (-not $bassXml) {
            Write-Host "    [SKIP] No _bass.xml found" -ForegroundColor Gray
            $failed++
            continue
        }

        Write-Host "    Found: $($bassXml.Name)" -ForegroundColor Green

        # Create MIDI using Python script
        $converterScript = Join-Path $scriptDir "rocksmith_midi_converter_direct.py"

        # Create inline Python module if it doesn't exist
        if (-not (Test-Path $converterScript)) {
            Write-Host "    Creating converter..." -ForegroundColor Gray
            @'
import xml.etree.ElementTree as ET
import mido
from mido import MidiFile, MidiTrack, Message, MetaMessage
import sys

xml_path = sys.argv[1]
midi_path = sys.argv[2]

TICKS_PER_BEAT = 480
TUNING = {1: 40, 2: 45, 3: 50, 4: 55}

tree = ET.parse(xml_path)
root = tree.getroot()

# Get tuning
for i in range(1, 5):
    s = root.find(f".//tuning/string{i}")
    if s is not None:
        try:
            TUNING[i] += int(s.get("offset", 0))
        except:
            pass

# Get tempo
tempo_map = {}
for ebeat in root.findall(".//ebeat"):
    try:
        time = float(ebeat.get("time", 0))
        tempo_map[time] = 120  # Default
    except:
        pass

# Get notes
notes = []
for n in root.findall(".//note"):
    try:
        notes.append({
            "time": float(n.get("time", 0)),
            "sustain": float(n.get("sustain", 0)),
            "string": int(n.get("string", 0)),
            "fret": int(n.get("fret", 0)),
        })
    except:
        pass

# Create MIDI
mid = MidiFile()
mid.ticks_per_beat = TICKS_PER_BEAT
track = MidiTrack()
mid.tracks.append(track)

track.append(MetaMessage('set_tempo', tempo=500000))

current_time = 0
for note in sorted(notes, key=lambda x: x["time"]):
    pitch = TUNING.get(note["string"], 40) + note["fret"]
    pitch = max(0, min(127, pitch))

    note_ticks = int(note["time"] * TICKS_PER_BEAT * 2)  # Approximate
    sustain_ticks = int(note["sustain"] * TICKS_PER_BEAT * 2)
    if sustain_ticks == 0:
        sustain_ticks = TICKS_PER_BEAT // 8

    delta = max(0, note_ticks - current_time)
    track.append(Message("note_on", channel=1, note=pitch, velocity=80, time=delta))
    track.append(Message("note_off", channel=1, note=pitch, velocity=0, time=sustain_ticks))
    current_time = note_ticks + sustain_ticks

mid.save(midi_path)
print(f"OK: {len(notes)} notes")
'@ | Out-File -FilePath $converterScript -Encoding UTF8
        }

        & $pythonExe $converterScript $bassXml.FullName $midiPath 2>&1 | ForEach-Object { Write-Host "    $_" -ForegroundColor Gray }

        if (Test-Path $midiPath) {
            $size = (Get-Item $midiPath).Length
            Write-Host "    [OK] Saved: $midiName ($size bytes)" -ForegroundColor Green
            $success++
        } else {
            Write-Host "    [FAIL] MIDI not created" -ForegroundColor Red
            $failed++
        }

    } catch {
        Write-Host "    [ERROR] $_" -ForegroundColor Red
        $failed++
    } finally {
        Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "[OK] Success: $success" -ForegroundColor Green
Write-Host "[FAIL] Failed: $failed" -ForegroundColor Red
Write-Host "=====================================================" -ForegroundColor Cyan
