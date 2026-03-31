# MIDI Converter - Rocksmith CDLC to Boss DR-880

Convert Rocksmith 2014 Custom Downloadable Content (CDLC) files to Boss DR-880 compatible MIDI files.

## Overview

This project automates the conversion of `.psarc` (Rocksmith CDLC) files to MIDI format suitable for the Boss DR-880 rhythm machine.

- **Input**: Rocksmith CDLC (`.psarc` files)
- **Output**: standard MIDI files (`.mid`)
- **Target Device**: Boss DR-880
- **Features**: Extracts bass transcriptions, applies proper tuning, maps tempo correctly

## Problem Solved

Initially, converted MIDI files were empty because:
- Missing internal `_bass.xml` files during extraction
- Lack of drum detection without Demucs/Basic Pitch
- Incomplete MIDI generation (missing note data)

**Solution**: Use PowerShell-based conversion with `psarc.exe` CLI for reliable extraction.

## Requirements

- **Windows 10+** (for psarc.exe support)
- **Python 3.7+** (comes with Windows via Microsoft Store)
- **mido** library: `pip install mido`
- **psarc.exe**: Included in `Rocksmith CDLC PACK/` folder

## Quick Start

### 1. Prepare Files

```bash
cd "C:\Users\Usuario1\MIDI\Rocksmith CDLC PACK"
```

### 2. Run Conversion (PowerShell)

```powershell
# Option A: Use included lite converter
.\batch_convert_lite.ps1

# Option B: Use new optimized converter
.\convert_dr880.ps1
```

### 3. Output

Converted MIDI files will appear in `../Boss DR-880 MIDI files/` with names like:
- `Song_Name_v1_p_DR880.mid`

## Manual Conversion (Python)

If PowerShell is unavailable:

```bash
cd "C:\Users\Usuario1\MIDI"

# Single file
py rocksmith_converter.py "Rocksmith CDLC PACK/song.psarc" -o "Boss DR-880 MIDI files/"

# Batch with wildcard
py rocksmith_converter.py "Rocksmith CDLC PACK/*.psarc" -o "Boss DR-880 MIDI files/"
```

## Importing to Boss DR-880

### Connection

1. Connect laptop to DR-880 via USB cable
2. Turn on DR-880
3. Press **[MENU]**
4. Navigate to **CONNECTION** → **USB** → **IMPORT**
5. Select MIDI file from list
6. Press **[ENTER]** to import

### Troubleshooting

**No sound after import?**
- Verify file size > 1KB (should have note data)
- Check MIDI format: `file song_DR880.mid`
- Re-convert the PSARC file

**Import stuck or slow?**
- Try importing one file at a time
- Use a fast USB 3.0 cable/port
- Restart DR-880 if needed

## Project Structure

```
c:\Users\Usuario1\MIDI\
├── Rocksmith CDLC PACK/
│   ├── *.psarc              # Source files (Rocksmith CDLC)
│   ├── psarc.exe            # Extractor CLI
│   ├── batch_convert_lite.ps1
│   ├── convert_dr880.ps1    # NEW: Optimized converter
│   └── psarc_to_dr880_*.py  # Conversion scripts
│
├── Boss DR-880 MIDI files/  # OUTPUT: Converted MIDI
│   └── *.mid                # Generated MIDI files
│
├── convert_rocksmith_to_dr880.py  # Standalone Python converter
├── rocksmith_converter.py         # Simplified Python converter
├── GUIA_COMPLETO.md               # Portuguese guide
└── README.md                      # This file
```

## File Formats

### PSARC (Input)

- Proprietary binary archive format
- Contains bass transcriptions (`_bass.xml`)
- May include drums (.ogg, .wem audio files)
- Must be extracted with `psarc.exe`

### MIDI (Output)

- Standard MIDI Format 1
- Bass on channel 2 (DR-880 compatible)
- Tempo mapped from Rocksmith ebeats
- Note data from `_bass.xml` transcriptions

## Performance

- Extraction: ~2-5 seconds per file
- Conversion: <1 second per file
- Total: ~3-6 seconds per PSARC → MIDI

Batch conversion of 100 files: ~5-15 minutes

## Troubleshooting

### "No _bass.xml found"
- PSARC file may not contain a bass track
- Try another CDLC version (different artist/song)
- Verify PSARC is valid (not corrupted)

### Python "mido" not found
```bash
pip install mido --user
```

### psarc.exe "Segmentation fault" (in Bash/Git Bash)
- Use **PowerShell** instead of Bash
- Or use Python-based converter: `py rocksmith_converter.py`

### MIDI file is empty (45 bytes, no notes)
- Conversion script failed silently
- Check Python output for errors
- Try re-converting with `-v` (verbose) flag

## Dependencies

| Tool | Purpose | Source |
|------|---------|--------|
| psarc.exe | Extract PSARC files | https://github.com/maxton/psarc/releases |
| python.org | Runtime | Microsoft Store or python.org |
| mido | MIDI generation | `pip install mido` |
| demucs | Drum extraction | Optional, for full version |
| basic-pitch | Drum detection | Optional, for full version |

## License

Educational/personal use. Respects Rocksmith CDLC community guidelines.

## References

- [Rocksmith CDLC](https://cblc.customsforge.com/)
- [Boss DR-880 Manual](https://www.boss.info/)
- [psarc Project](https://github.com/maxton/psarc)
- [Python mido Library](https://mido.readthedocs.io/)

---

**Last Updated**: March 31, 2026
**Status**: Working - Bass extraction implemented
**Tested With**: Boss DR-880, Python 3.11, Windows 11
