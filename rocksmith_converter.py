#!/usr/bin/env python3
"""
Fixed Rocksmith CDLC to DR-880 MIDI converter
Works without external psarc.exe dependency
"""

import sys
import os
import zipfile
import tempfile
import shutil
import glob
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import xml.etree.ElementTree as ET

try:
    import mido
    from mido import MidiFile, MidiTrack, Message, MetaMessage
except ImportError:
    print("[ERROR] mido not installed. Install with: pip install mido")
    sys.exit(1)


TICKS_PER_BEAT = 480

BASS_TUNING_STANDARD = {
    1: 40,  # E1
    2: 45,  # A1
    3: 50,  # D2
    4: 55,  # G2
}


def extract_psarc_with_zipfile(psarc_path: str) -> Optional[str]:
    """Extract PSARC (ZIP format) to temp directory."""
    try:
        extract_dir = tempfile.mkdtemp(prefix="psarc_")
        with zipfile.ZipFile(psarc_path, 'r') as z:
            z.extractall(extract_dir)
        print(f"[OK] Extracted: {extract_dir}")
        return extract_dir
    except Exception as e:
        print(f"[ERROR] Failed to extract: {e}")
        return None


def find_bass_xml(extract_dir: str) -> Optional[str]:
    """Find _bass.xml in extracted PSARC."""
    for root, dirs, files in os.walk(extract_dir):
        for file in files:
            if file == "_bass.xml" or file.endswith("_bass.xml"):
                return os.path.join(root, file)
    return None


def parse_bass_xml(xml_path: str) -> Tuple[Dict[int, int], Dict[float, int], List[Dict]]:
    """Parse bass XML file."""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as e:
        print(f"[ERROR] Failed to parse XML: {e}")
        return {}, {}, []

    # Parse tuning
    tuning = BASS_TUNING_STANDARD.copy()
    tuning_elem = root.find(".//tuning")
    if tuning_elem is not None:
        for i in range(1, 5):
            s_elem = tuning_elem.find(f"string{i}")
            if s_elem is not None:
                try:
                    offset = int(s_elem.get("offset", 0))
                    tuning[i] = BASS_TUNING_STANDARD[i] + offset
                except ValueError:
                    pass

    # Parse tempo
    tempo_map = {}
    ebeats = root.findall(".//ebeat")
    for i, ebeat in enumerate(ebeats):
        try:
            time = float(ebeat.get("time", 0))
            if i < len(ebeats) - 1:
                next_time = float(ebeats[i + 1].get("time", 0))
                if next_time > time:
                    duration = next_time - time
                    bpm = int(60.0 / duration)
                    tempo_map[time] = max(30, min(300, bpm))
        except (ValueError, AttributeError):
            pass

    if not tempo_map:
        tempo_map[0.0] = 120

    # Parse notes
    notes = []
    for note_elem in root.findall(".//note"):
        try:
            notes.append({
                "time": float(note_elem.get("time", 0)),
                "sustain": float(note_elem.get("sustain", 0)),
                "string": int(note_elem.get("string", 0)),
                "fret": int(note_elem.get("fret", 0)),
            })
        except (ValueError, TypeError, AttributeError):
            pass

    return tuning, tempo_map, notes


def create_midi(notes: List[Dict], tuning: Dict[int, int], tempo_map: Dict[float, int]) -> MidiFile:
    """Create MIDI file."""
    mid = MidiFile()
    mid.ticks_per_beat = TICKS_PER_BEAT

    track = MidiTrack()
    mid.tracks.append(track)

    # Add tempo events
    for tempo_time, bpm in sorted(tempo_map.items()):
        ticks = int(tempo_time * TICKS_PER_BEAT * (bpm / 60.0))
        track.append(MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm), time=ticks if not tempo_map else 0))

    # Add notes
    current_time = 0
    for note in sorted(notes, key=lambda x: x["time"]):
        midi_pitch = tuning.get(note["string"], 40) + note["fret"]
        midi_pitch = max(0, min(127, midi_pitch))

        bpm = 120
        for t in sorted(tempo_map.keys()):
            if t <= note["time"]:
                bpm = tempo_map[t]

        note_ticks = int(note["time"] * TICKS_PER_BEAT * (bpm / 60.0))
        sustain_ticks = int(note["sustain"] * TICKS_PER_BEAT * (bpm / 60.0))
        if sustain_ticks == 0:
            sustain_ticks = TICKS_PER_BEAT // 8

        delta = note_ticks - current_time
        track.append(Message("note_on", channel=1, note=midi_pitch, velocity=80, time=delta))
        track.append(Message("note_off", channel=1, note=midi_pitch, velocity=0, time=sustain_ticks))
        current_time = note_ticks + sustain_ticks

    return mid


def convert_single(psarc_path: str, output_midi: Optional[str] = None) -> bool:
    """Convert single PSARC file."""
    if not os.path.exists(psarc_path):
        print(f"[ERROR] File not found: {psarc_path}")
        return False

    if output_midi is None:
        output_midi = os.path.splitext(psarc_path)[0] + "_DR880.mid"

    print(f"\n[INFO] Converting: {os.path.basename(psarc_path)}")

    # Step 1: Extract
    extract_dir = extract_psarc_with_zipfile(psarc_path)
    if not extract_dir:
        return False

    try:
        # Step 2: Find and parse XML
        bass_xml = find_bass_xml(extract_dir)
        if not bass_xml:
            print(f"[WARN] No _bass.xml found (checking extraction...)")
            print(f"[DEBUG] Contents of {extract_dir}:")
            for root, dirs, files in os.walk(extract_dir):
                level = root.replace(extract_dir, "").count(os.sep)
                indent = " " * 2 * level
                print(f"{indent}{os.path.basename(root)}/")
                subindent = " " * 2 * (level + 1)
                for file in files[:10]:  # Limit output
                    print(f"{subindent}{file}")
            return False

        tuning, tempo_map, notes = parse_bass_xml(bass_xml)

        if not notes:
            print(f"[ERROR] No notes found in XML")
            return False

        print(f"[OK] Parsed: {len(notes)} notes, tuning={tuning}, tempos={len(tempo_map)}")

        # Step 3: Create and save MIDI
        mid = create_midi(notes, tuning, tempo_map)
        mid.save(output_midi)
        print(f"[OK] Saved: {output_midi}")
        return True

    finally:
        if os.path.exists(extract_dir):
            shutil.rmtree(extract_dir)


def convert_batch(pattern: str, output_dir: Optional[str] = None) -> None:
    """Convert multiple files."""
    files = sorted(glob.glob(pattern))
    if not files:
        print(f"[ERROR] No files matching: {pattern}")
        return

    print(f"\n[INFO] Found {len(files)} files")

    success = 0
    failed = 0
    for i, f in enumerate(files, 1):
        out = None
        if output_dir:
            out = os.path.join(output_dir, os.path.splitext(os.path.basename(f))[0] + "_DR880.mid")

        print(f"\n[{i}/{len(files)}]", end=" ")
        if convert_single(f, out):
            success += 1
        else:
            failed += 1

    print(f"\n{'='*60}")
    print(f"[OK] Success: {success}")
    print(f"[ERROR] Failed: {failed}")
    print(f"{'='*60}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python {sys.argv[0]} input.psarc [-o output.mid]")
        print(f"       python {sys.argv[0]} '*.psarc' [-o output_dir/]")
        sys.exit(1)

    input_arg = sys.argv[1]
    output_arg = None

    if len(sys.argv) > 2 and sys.argv[2] == "-o":
        output_arg = sys.argv[3] if len(sys.argv) > 3 else None

    if "*" in input_arg or "?" in input_arg:
        convert_batch(input_arg, output_arg)
    else:
        if not convert_single(input_arg, output_arg):
            sys.exit(1)
