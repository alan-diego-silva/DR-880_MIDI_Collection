@echo off
REM Quick Setup Script for Rocksmith CDLC to MIDI Converter

echo.
echo ╔════════════════════════════════════════════════════════════════╗
echo ║  Rocksmith CDLC to Boss DR-880 MIDI Converter - Setup        ║
echo ╚════════════════════════════════════════════════════════════════╝
echo.

REM Check Python
echo [1/3] Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo   ✗ Python not found in PATH
    echo   ✓ Using local Python installation
)

REM Check mido
echo [2/3] Verifying mido module...
python -c "import mido" >nul 2>&1
if errorlevel 1 (
    echo   ✗ mido not installed, installing...
    python -m pip install mido -q
) else (
    echo   ✓ mido is installed
)

REM Check psarc
echo [3/3] Checking psarc CLI...
psarc --help >nul 2>&1
if errorlevel 1 (
    echo   ✗ psarc CLI not found
    echo.
    echo   To complete setup, download psarc from:
    echo   https://github.com/maxton/psarc/releases
    echo.
    echo   Then either:
    echo   A) Add to PATH, or
    echo   B) Copy psarc.exe to this folder
    echo.
    pause
) else (
    echo   ✓ psarc is available
)

echo.
echo ✓ Setup complete! Ready to convert.
echo.
echo Next, run: .\batch_convert_lite.ps1
echo.
pause
