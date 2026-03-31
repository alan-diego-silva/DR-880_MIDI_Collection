#!/usr/bin/env python3
"""
convert_rocksmith_to_dr880.py
Convert Rocksmith 2014 CDLC (.psarc) files to Boss DR-880 compatible MIDI

Features:
  - Extracts bass transcription from _bass.xml
  - Maps notes correctly with proper tuning
  - Handles tempo mapping (ebeats)
  - Exports to MIDI channel 2 for bass (DR-880 compatible)
  - Robust error handling

Usage:
  python convert_rocksmith_to_dr880.py input.psarc [output.mid]
  python convert_rocksmith_to_dr880.py "Rocksmith CDLC PACK/*.psarc"  # Batch with glob
"""

import sys
import os
import subprocess
import tempfile
import shutil
import zipfile
import glob
import argparse
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import xml.etree.ElementTree as ET

# Check for required imports
try:
    import mido
    from mido import MidiFile, MidiTrack, Message, MetaMessage
except ImportError:
    print("ERROR: mido not installed. Install with: pip install mido")
    sys.exit(1)


# ============================================================================
# CONSTANTS
# ============================================================================

TICKS_PER_BEAT = 480

# Standard 4-string bass tuning (E1, A1, D2, G2)
BASS_TUNING_STANDARD = {
    1: 40,  # E1 (string 1 is thickest)
    2: 45,  # A1
    3: 50,  # D2
    4: 55,  # G2
}

# DR-880 expects bass on channel 2 (1-indexed)
BASS_CHANNEL = 1  # 0-indexed for mido (will be channel 2 in file)


# ============================================================================
# LOGGING
# ============================================================================

class Logger:
    def __init__(self, verbose=False):
        self.verbose = verbose

    def info(self, msg: str):
        print(f"[INFO] {msg}")

    def success(self, msg: str):
        print(f"[OK] {msg}")

    def warn(self, msg: str):
        print(f"[WARN] {msg}")

    def error(self, msg: str):
        print(f"[ERROR] {msg}", file=sys.stderr)

    def debug(self, msg: str):
        if self.verbose:
            print(f"[DEBUG] {msg}")


log = Logger()


# ============================================================================
# EXTRACTION
# ============================================================================

def extract_psarc(psarc_path: str, extract_dir: str) -> bool:
    """Extract PSARC file using multiple methods."""

    os.makedirs(extract_dir, exist_ok=True)

    # Method 1: Try psarc CLI first (exact filename as returned by find/glob)
    psarc_candidates = [psarc_path]

    # Also try with .exe extension on Windows
    if sys.platform == "win32" and not psarc_path.endswith(".exe"):
        psarc_candidates.append(psarc_path + ".exe")

    for psarc_cmd in psarc_candidates:
        if os.path.exists(psarc_cmd):
            try:
                log.debug(f"Using psarc CLI: {psarc_cmd}")
                result = subprocess.run(
                    [psarc_cmd, "-x", psarc_path],
                    capture_output=True,
                    timeout=120,
                    text=True,
                    cwd=extract_dir
                )
                if result.returncode == 0:
                    log.success(f"Extracted using psarc CLI")
                    return True
                else:
                    log.debug(f"psarc exit code: {result.returncode}")
            except (subprocess.TimeoutExpired, Exception) as e:
                log.debug(f"psarc CLI failed: {e}")

    # Try psarc in PATH
    try:
        log.debug(f"Attempting psarc from PATH...")
        result = subprocess.run(
            ["psarc", "-x", psarc_path],
            capture_output=True,
            timeout=120,
            text=True,
            cwd=extract_dir
        )
        if result.returncode == 0:
            log.success(f"Extracted using psarc (PATH)")
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception) as e:
        log.debug(f"psarc from PATH failed: {e}")

    # Method 2: Use zipfile (PSARC is ZIP format)
    try:
        log.info(f"Attempting zipfile extraction...")
        with zipfile.ZipFile(psarc_path, 'r') as z:
            z.extractall(extract_dir)
        log.success(f"Extracted using zipfile")
        return True
    except Exception as e:
        log.debug(f"Zipfile extraction failed: {e}")

    log.error(f"Extraction failed: all methods exhausted")
    return False


def find_bass_xml(extract_dir: str) -> Optional[str]:
    """Find _bass.xml file in extracted PSARC."""
    for root, dirs, files in os.walk(extract_dir):
        for file in files:
            if file.endswith("_bass.xml"):
                return os.path.join(root, file)
    return None


# ============================================================================
# PARSING
# ============================================================================

def parse_bass_xml(xml_path: str) -> Tuple[Dict[int, int], Dict[float, int], List[Dict]]:
    """
    Parse _bass.xml to extract:
    - Bass tuning (string offset from standard)
    - Tempo map (time -> BPM)
    - Note data (time, sustain, string, fret)
    """

    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as e:
        log.error(f"Failed to parse XML: {e}")
        return {}, {}, []

    # Extract tuning
    tuning_dict = BASS_TUNING_STANDARD.copy()
    tuning_elem = root.find(".//tuning")
    if tuning_elem is not None:
        for string_idx in range(1, 5):
            string_elem = tuning_elem.find(f"string{string_idx}")
            if string_elem is not None:
                try:
                    offset = int(string_elem.get("offset", 0))
                    tuning_dict[string_idx] = BASS_TUNING_STANDARD[string_idx] + offset
                except ValueError:
                    pass

    log.debug(f"Bass tuning: {tuning_dict}")

    # Extract tempo (ebeats)
    tempo_map = {}
    ebeats = root.findall(".//ebeat")
    if ebeats:
        for i, ebeat in enumerate(ebeats):
            try:
                time = float(ebeat.get("time", 0))
                if i < len(ebeats) - 1:
                    next_time = float(ebeats[i + 1].get("time", 0))
                    if next_time > time:
                        beat_duration = next_time - time
                        bpm = int(60.0 / beat_duration)
                        bpm = max(30, min(300, bpm))  # Clamp to valid range
                        if time not in tempo_map:
                            tempo_map[time] = bpm
            except (ValueError, AttributeError):
                continue

    if not tempo_map:
        log.warn("No tempo data found; using 120 BPM default")
        tempo_map[0.0] = 120

    log.debug(f"Tempo map: {tempo_map}")

    # Extract notes
    notes = []
    for note_elem in root.findall(".//note"):
        try:
            time = float(note_elem.get("time", 0))
            sustain = float(note_elem.get("sustain", 0))
            string = int(note_elem.get("string", 0))
            fret = int(note_elem.get("fret", 0))
            notes.append({
                "time": time,
                "sustain": sustain,
                "string": string,
                "fret": fret,
            })
        except (ValueError, TypeError, AttributeError):
            continue

    log.info(f"Extracted {len(notes)} bass notes")
    return tuning_dict, tempo_map, notes


# ============================================================================
# MIDI GENERATION
# ============================================================================

def fret_to_midi(fret: int, string: int, tuning_dict: Dict[int, int]) -> int:
    """Convert (string, fret) to MIDI note number."""
    open_string_midi = tuning_dict.get(string, BASS_TUNING_STANDARD.get(string, 40))
    midi_note = open_string_midi + fret
    return max(0, min(127, midi_note))  # Clamp to valid MIDI range


def create_midi(
    bass_notes: List[Dict],
    tuning_dict: Dict[int, int],
    tempo_map: Dict[float, int],
) -> MidiFile:
    """Create MIDI file with bass notes on channel 2 for DR-880."""

    mid = MidiFile()
    mid.ticks_per_beat = TICKS_PER_BEAT

    # Create bass track
    bass_track = MidiTrack()
    mid.tracks.append(bass_track)

    # Add tempo events
    sorted_tempi = sorted(tempo_map.items())
    current_time_seconds = 0

    for tempo_time, bpm in sorted_tempi:
        # Find previous tempo for time calculation
        prev_bpm = 120
        for t, b in sorted_tempi:
            if t >= tempo_time:
                break
            prev_bpm = b

        # Calculate delta from last tempo change
        delta_seconds = tempo_time - current_time_seconds
        delta_ticks = int(delta_seconds * TICKS_PER_BEAT * (prev_bpm / 60.0))

        bass_track.append(
            MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm), time=delta_ticks)
        )
        current_time_seconds = tempo_time

    # Add notes
    bass_notes_sorted = sorted(bass_notes, key=lambda x: x["time"])

    # Calculate starting tempo
    starting_bpm = tempo_map.get(0, 120)
    if not bass_notes_sorted:
        log.warn("No bass notes found!")
        return mid

    # Add notes
    current_time_ticks = 0

    for note in bass_notes_sorted:
        midi_pitch = fret_to_midi(note["fret"], note["string"], tuning_dict)
        time_seconds = note["time"]
        sustain_seconds = note["sustain"]

        # Find tempo at this time
        bpm = 120
        for tempo_time in sorted(tempo_map.keys()):
            if tempo_time <= time_seconds:
                bpm = tempo_map[tempo_time]

        # Convert to ticks
        note_ticks = int(time_seconds * TICKS_PER_BEAT * (bpm / 60.0))
        sustain_ticks = int(sustain_seconds * TICKS_PER_BEAT * (bpm / 60.0))

        if sustain_ticks == 0:
            sustain_ticks = TICKS_PER_BEAT // 8  # Default: 32nd note

        delta = note_ticks - current_time_ticks
        bass_track.append(
            Message("note_on", channel=BASS_CHANNEL, note=midi_pitch, velocity=80, time=delta)
        )
        bass_track.append(
            Message("note_off", channel=BASS_CHANNEL, note=midi_pitch, velocity=0, time=sustain_ticks)
        )
        current_time_ticks = note_ticks + sustain_ticks

    log.success(f"Created MIDI with {len(bass_notes_sorted)} notes")
    return mid


# ============================================================================
# MAIN CONVERSION
# ============================================================================

def convert_psarc_to_midi(psarc_path: str, output_midi: Optional[str] = None) -> bool:
    """Convert PSARC to MIDI."""

    # Determine output path
    if output_midi is None:
        output_midi = os.path.splitext(psarc_path)[0] + "_DR880.mid"

    log.info(f"Converting: {os.path.basename(psarc_path)}")
    log.debug(f"  Input:  {psarc_path}")
    log.debug(f"  Output: {output_midi}")

    # Create temp extraction directory
    extract_dir = tempfile.mkdtemp(prefix="psarc_extract_")

    try:
        # Step 1: Extract PSARC
        if not extract_psarc(psarc_path, extract_dir):
            return False

        # Step 2: Find bass XML
        bass_xml = find_bass_xml(extract_dir)
        if not bass_xml:
            log.error("No _bass.xml found in PSARC file!")
            log.info("This PSARC may not contain a bass track.")
            return False

        # Step 3: Parse XML
        tuning_dict, tempo_map, bass_notes = parse_bass_xml(bass_xml)

        if not bass_notes:
            log.error("No bass notes found in XML!")
            return False

        # Step 4: Create MIDI
        mid = create_midi(bass_notes, tuning_dict, tempo_map)

        # Step 5: Save
        try:
            mid.save(output_midi)
            log.success(f"Saved: {os.path.basename(output_midi)}")
            return True
        except Exception as e:
            log.error(f"Failed to save MIDI: {e}")
            return False

    except Exception as e:
        log.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        # Cleanup
        if os.path.exists(extract_dir):
            shutil.rmtree(extract_dir)


# ============================================================================
# BATCH PROCESSING
# ============================================================================

def batch_convert(pattern: str, output_dir: Optional[str] = None, verbose: bool = False) -> None:
    """Convert multiple PSARC files matching a pattern."""

    files = sorted(glob.glob(pattern))

    if not files:
        log.error(f"No files matching pattern: {pattern}")
        return

    log.info(f"Found {len(files)} files to convert")

    successful = 0
    failed = 0

    for i, psarc_file in enumerate(files, 1):
        print(f"\n[{i}/{len(files)}] ", end="")

        if output_dir:
            output_midi = os.path.join(
                output_dir,
                os.path.splitext(os.path.basename(psarc_file))[0] + "_DR880.mid"
            )
        else:
            output_midi = None

        if convert_psarc_to_midi(psarc_file, output_midi):
            successful += 1
        else:
            failed += 1

    print(f"\n{'='*60}")
    print(f"[OK] Successful: {successful}")
    print(f"[ERROR] Failed:    {failed}")
    print(f"{'='*60}")


# ============================================================================
# CLI
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Convert Rocksmith CDLC to Boss DR-880 MIDI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python convert_rocksmith_to_dr880.py input.psarc
  python convert_rocksmith_to_dr880.py "Rocksmith CDLC PACK/*.psarc"
        """
    )

    parser.add_argument("input", help="Input PSARC file or glob pattern")
    parser.add_argument("-o", "--output", help="Output directory or file")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    args = parser.parse_args()

    # Add psarc.exe location to PATH if it exists
    psarc_dir = os.path.dirname(os.path.abspath(args.input)) if "*" not in args.input else None
    if psarc_dir:
        # Check Rocksmith CDLC PACK directory
        psarc_path = os.path.join(os.path.dirname(psarc_dir), "psarc.exe")
        if os.path.exists(psarc_path):
            log.debug(f"Found psarc.exe at: {psarc_path}")
            os.environ["PATH"] = os.path.dirname(psarc_path) + os.pathsep + os.environ.get("PATH", "")

    # Check if input contains wildcards
    if "*" in args.input or "?" in args.input:
        batch_convert(args.input, args.output, args.verbose)
    else:
        # Single file
        if not os.path.exists(args.input):
            log.error(f"File not found: {args.input}")
            sys.exit(1)

        output_midi = args.output or None
        if not convert_psarc_to_midi(args.input, output_midi):
            sys.exit(1)


if __name__ == "__main__":
    main()
