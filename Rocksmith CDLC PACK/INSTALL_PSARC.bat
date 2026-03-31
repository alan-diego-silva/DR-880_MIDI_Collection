@echo off
REM Download and setup psarc CLI for CDLC extractions
REM This script provides the download link since we can't auto-download

cls
echo.
echo ╔══════════════════════════════════════════════════════════════════════╗
echo ║                                                                      ║
echo ║      Rocksmith CDLC to MIDI Converter - psarc Setup Helper          ║
echo ║                                                                      ║
echo ╚══════════════════════════════════════════════════════════════════════╝
echo.
echo psarc CLI is needed to extract .psarc files.
echo.
echo ┌──────────────────────────────────────────────────────────────────────┐
echo │ AUTOMATIC SETUP (Requires 7-Zip)                                     │
echo └──────────────────────────────────────────────────────────────────────┘
echo.
echo If you have 7-Zip installed, you can extract PSARC files directly:
echo.
echo   1. Right-click a .psarc file
echo   2. Open with 7-Zip
echo   3. Select all, Extract
echo.
echo Then the MIDI converter will work!
echo.
echo ┌──────────────────────────────────────────────────────────────────────┐
echo │ MANUAL SETUP (Recommended)                                           │
echo └──────────────────────────────────────────────────────────────────────┘
echo.
echo Copy this link to your browser:
echo.
echo    https://github.com/maxton/psarc/releases
echo.
echo Then:
echo   1. Download the latest psarc.exe (Windows binary)
echo   2. Extract the .zip file
echo   3. Copy psarc.exe to this folder
echo   4. Run batch_convert_lite.ps1
echo.
echo ┌──────────────────────────────────────────────────────────────────────┐
echo │ CURRENT STATUS                                                       │
echo └──────────────────────────────────────────────────────────────────────┘
echo.
echo Python 3.11:       ✓ Installed
echo mido module:       ✓ Installed
echo psarc CLI:         ✗ Not found - NEEDS SETUP
echo.
echo Once psarc is installed or 7-Zip is configured, run:
echo   .\batch_convert_lite.ps1
echo.
pause
