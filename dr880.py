#!/usr/bin/env python3
"""Gera patterns (bateria + baixo) para a Boss DR-880 a partir de Guitar Pro ou MIDI.

Uso:
    py dr880.py inspect <arquivo.gp5|.gpx|.gp|.mid>
    py dr880.py build songs/<musica>.yaml
    py dr880.py check output/<Musica>/

Restrições da importação de SMF da DR-880 (manual, p. 135-137):
  - SMF Format 0 ou 1 (Format 2 não é aceito)
  - tempo e compasso somente no início, tempo entre 20 e 260 BPM
  - um arquivo por importação; o pattern de destino é sobrescrito
  - só canais definidos em "MIDI Ch. Drum" e "MIDI Ch. Bass" são lidos
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import mido
import yaml

ROOT = Path(__file__).resolve().parent
PPQ = 480
DRUM_CH = 9   # canal 10 (mido usa 0-15)
BASS_CH = 1   # canal 2
TEMPO_MIN, TEMPO_MAX = 20, 260
MUSESCORE_PATHS = [
    r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe",
    r"C:\Program Files\MuseScore 3\bin\MuseScore3.exe",
]


@dataclass
class Note:
    start: int   # tick absoluto (PPQ)
    end: int
    pitch: int
    velocity: int


@dataclass
class Part:
    name: str
    is_drums: bool
    program: int | None
    channel: int | None
    notes: list[Note] = field(default_factory=list)


@dataclass
class Score:
    """Música já 'desenrolada' (repetições expandidas), em ticks de PPQ."""
    title: str
    tempo: float
    timesig: tuple[int, int]
    measures: list[int]               # tick de início de cada compasso tocado
    measure_len: int
    markers: dict[int, str]           # índice do compasso tocado -> nome da seção
    parts: list[Part]
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- leitura

def load_score(path: Path) -> Score:
    ext = path.suffix.lower()
    if ext in (".gp3", ".gp4", ".gp5"):
        return load_guitarpro(path)
    if ext in (".mid", ".midi"):
        return load_midi(path)
    if ext in (".gpx", ".gp", ".gp6", ".gp7"):
        return load_midi(musescore_to_midi(path))
    sys.exit(f"Formato não suportado: {ext}")


def musescore_to_midi(path: Path) -> Path:
    exe = shutil.which("MuseScore4") or shutil.which("mscore") or next(
        (p for p in MUSESCORE_PATHS if os.path.exists(p)), None)
    if not exe:
        sys.exit("Arquivos .gpx/.gp precisam do MuseScore 4 (winget install Musescore.Musescore).")
    out = Path(tempfile.gettempdir()) / (path.stem + ".mid")
    subprocess.run([exe, "-o", str(out), str(path)], check=True, capture_output=True)
    return out


def load_guitarpro(path: Path) -> Score:
    import guitarpro
    song = guitarpro.parse(str(path))
    headers = song.measureHeaders
    warnings = []
    scale = PPQ / guitarpro.Duration.quarterTime

    sigs = {(h.timeSignature.numerator, h.timeSignature.denominator.value) for h in headers}
    if len(sigs) > 1:
        warnings.append(f"Mudanças de compasso {sorted(sigs)}: a DR-880 só aceita um. Usando o primeiro.")
    if any(h.direction or h.fromDirection for h in headers):
        warnings.append("Partitura tem D.S./Coda: não são expandidos; confira a estrutura e use 'sections' no YAML.")

    order = unroll_repeats(headers)
    first = headers[0].timeSignature
    timesig = (first.numerator, first.denominator.value)
    measure_len = int(headers[0].length * scale)

    # Para cada compasso escrito, quando ele começa na linha do tempo tocada.
    played_starts = {}
    for pos, idx in enumerate(order):
        played_starts.setdefault(idx, []).append(pos * measure_len)

    tempos = set()
    parts = []
    for track in song.tracks:
        drums = track.isPercussionTrack
        part = Part(track.name.strip(), drums, track.channel.instrument, None)
        last_by_string = {}
        for m_idx, measure in enumerate(track.measures):
            h_start = headers[m_idx].start
            for voice in measure.voices:
                for beat in voice.beats:
                    mix = beat.effect.mixTableChange
                    if mix and mix.tempo and mix.tempo.value:
                        tempos.add(mix.tempo.value)
                    offset = int((beat.start - h_start) * scale)
                    dur = int(beat.duration.time * scale)
                    for n in beat.notes:
                        if n.type == guitarpro.NoteType.tie:
                            for prev in last_by_string.get(n.string, []):
                                prev.end += dur
                            continue
                        if n.type == guitarpro.NoteType.dead:
                            continue
                        pitch = n.value if drums else n.realValue
                        created = []
                        for base in played_starts.get(m_idx, []):
                            note = Note(base + offset, base + offset + dur, pitch, n.velocity)
                            part.notes.append(note)
                            created.append(note)
                        last_by_string[n.string] = created
        parts.append(part)

    if len(tempos | {song.tempo}) > 1:
        warnings.append(f"Mudanças de tempo {sorted(tempos | {song.tempo})}: a DR-880 só aceita um. Usando {song.tempo}.")

    markers = {}
    for pos, idx in enumerate(order):
        h = headers[idx]
        if h.marker and (pos == 0 or order[pos - 1] != idx):
            markers.setdefault(pos, h.marker.title.strip())
    return Score(song.title or path.stem, float(song.tempo), timesig,
                 [i * measure_len for i in range(len(order))], measure_len,
                 markers, parts, warnings)


def unroll_repeats(headers) -> list[int]:
    """Expande barras de repetição e finais alternativos (casas 1, 2...)."""
    order, i, start, passn, alt = [], 0, 0, 1, 0
    jumps = {}
    while i < len(headers):
        h = headers[i]
        if h.isRepeatOpen and i != start:
            start, passn = i, 1
        if h.repeatAlternative:
            alt = h.repeatAlternative
        if alt and not alt & (1 << (passn - 1)):
            if h.repeatClose > 0:
                alt = 0
            i += 1
            continue
        order.append(i)
        if h.repeatClose > 0:
            done = jumps.get(i, 0)
            if done < h.repeatClose:
                jumps[i] = done + 1
                passn += 1
                alt = 0
                i = start
                continue
            jumps[i] = 0
            alt = 0
        elif alt and not h.repeatAlternative:
            alt = 0
        i += 1
    return order


def load_midi(path: Path) -> Score:
    mid = mido.MidiFile(str(path), clip=True)
    if mid.type == 2:
        sys.exit("SMF Format 2 não é suportado.")
    scale = PPQ / mid.ticks_per_beat
    warnings, tempos, sigs, markers_t = [], [], [], []
    groups: dict[tuple[int, int], Part] = {}
    names: dict[int, str] = {}
    programs: dict[int, int] = {}
    for t_idx, track in enumerate(mid.tracks):
        tick, open_notes = 0, {}
        for msg in track:
            tick += msg.time
            t = int(round(tick * scale))
            if msg.type == "set_tempo":
                tempos.append((t, mido.tempo2bpm(msg.tempo)))
            elif msg.type == "time_signature":
                sigs.append((t, (msg.numerator, msg.denominator)))
            elif msg.type in ("marker", "cue_marker") and msg.text.strip():
                markers_t.append((t, msg.text.strip()))
            elif msg.type == "track_name":
                names[t_idx] = msg.name.strip()
            elif msg.type == "program_change":
                programs[msg.channel] = msg.program
            elif msg.type in ("note_on", "note_off"):
                key = (t_idx, msg.channel)
                if key not in groups:
                    groups[key] = Part("", msg.channel == DRUM_CH, None, msg.channel)
                if msg.type == "note_on" and msg.velocity > 0:
                    open_notes.setdefault((msg.channel, msg.note), []).append((t, msg.velocity))
                elif open_notes.get((msg.channel, msg.note)):
                    s, v = open_notes[(msg.channel, msg.note)].pop(0)
                    groups[key].notes.append(Note(s, max(t, s + 1), msg.note, v))
    for (t_idx, ch), part in groups.items():
        part.name = names.get(t_idx) or f"track{t_idx}"
        part.program = programs.get(ch)

    tempo_vals = {round(b, 2) for _, b in tempos}
    if len(tempo_vals) > 1:
        warnings.append(f"{len(tempos)} mudanças de tempo ({min(tempo_vals):.1f}-{max(tempo_vals):.1f} BPM): "
                        "a DR-880 só aceita um. Usando o predominante (ou 'tempo' do YAML).")
    end = max((n.end for p in groups.values() for n in p.notes), default=PPQ * 4)
    # Compassos reais (respeitando mudanças de compasso); o pattern usa o compasso predominante.
    sigs = sorted({t: s for t, s in sigs}.items()) or [(0, (4, 4))]
    if sigs[0][0] != 0:
        sigs.insert(0, (0, (4, 4)))
    measures, sig_weight = [], Counter()
    for (t, sig), nxt in zip(sigs, sigs[1:] + [(end, None)]):
        length = PPQ * 4 * sig[0] // sig[1]
        measures += list(range(t, max(t + 1, nxt[0]), length))
        sig_weight[sig] += nxt[0] - t
    timesig = sig_weight.most_common(1)[0][0]
    measure_len = PPQ * 4 * timesig[0] // timesig[1]
    if len(sig_weight) > 1:
        warnings.append(f"Mudanças de compasso {sorted(sig_weight)}: usando o predominante "
                        f"{timesig[0]}/{timesig[1]}; compassos diferentes podem soar deslocados.")
    # Tempo predominante: o que dura mais ticks (arquivos às vezes começam com um 120 provisório).
    weight = Counter()
    for (t, bpm), nxt in zip(tempos, tempos[1:] + [(max(end, tempos[-1][0] if tempos else 0), None)]):
        weight[round(bpm, 1)] += max(0, nxt[0] - t)
    tempo = weight.most_common(1)[0][0] if weight and sum(weight.values()) else (tempos[0][1] if tempos else 120.0)
    markers = {}
    for t, name in markers_t:
        markers.setdefault(max(0, bisect_right(measures, t) - 1), name)
    return Score(path.stem, tempo, timesig, measures, measure_len, markers,
                 list(groups.values()), warnings)


# ---------------------------------------------------------------- seleção

def is_bass(part: Part) -> bool:
    return (not part.is_drums) and (
        (part.program is not None and 32 <= part.program <= 39) or "bass" in part.name.lower()
        or "baixo" in part.name.lower())


def pick_part(parts: list[Part], wanted, default_test, label: str) -> Part | None:
    if wanted is not None:
        for i, p in enumerate(parts):
            if wanted == i or (isinstance(wanted, str) and wanted.lower() in p.name.lower()):
                return p
        sys.exit(f"Faixa de {label} '{wanted}' não encontrada. Rode 'inspect' para ver os nomes.")
    candidates = [p for p in parts if default_test(p) and p.notes]
    return max(candidates, key=lambda p: len(p.notes)) if candidates else None


# ---------------------------------------------------------------- comandos

def cmd_inspect(args):
    score = load_score(Path(args.file))
    print(f"Título: {score.title}")
    print(f"Tempo: {score.tempo:.1f} BPM | Compasso: {score.timesig[0]}/{score.timesig[1]} | "
          f"Compassos tocados: {len(score.measures)}")
    print("\nFaixas:")
    for i, p in enumerate(score.parts):
        tag = "BATERIA" if p.is_drums else ("BAIXO" if is_bass(p) else "")
        print(f"  [{i}] {p.name:<30} programa={p.program} notas={len(p.notes):<5} {tag}")
    print("\nSeções (marcadores), em compassos tocados:")
    if score.markers:
        for m, name in sorted(score.markers.items()):
            print(f"  compasso {m + 1:>4}: {name}")
    else:
        print("  (nenhuma: defina 'sections' no YAML)")
    for w in score.warnings:
        print(f"\nAVISO: {w}")


def slice_notes(notes, start, end, shift=0):
    out = []
    for n in notes:
        if start <= n.start < end:
            out.append(Note(n.start - start, min(n.end, end) - start, n.pitch + shift, n.velocity))
    return out


def quantize(notes, grid):
    for n in notes:
        length = n.end - n.start
        n.start = round(n.start / grid) * grid
        n.end = n.start + max(grid // 2, round(length / grid) * grid)


def write_pattern(path: Path, title, tempo, timesig, length, drums, bass):
    mid = mido.MidiFile(type=0, ticks_per_beat=PPQ)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tr.append(mido.MetaMessage("track_name", name=title[:24], time=0))
    tr.append(mido.MetaMessage("time_signature", numerator=timesig[0], denominator=timesig[1], time=0))
    tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo), time=0))
    events = []
    for ch, notes in ((DRUM_CH, drums), (BASS_CH, bass)):
        for n in notes:
            events.append((n.start, 1, mido.Message("note_on", channel=ch, note=n.pitch, velocity=max(1, min(127, n.velocity)))))
            events.append((n.end, 0, mido.Message("note_off", channel=ch, note=n.pitch, velocity=0)))
    events.sort(key=lambda e: (e[0], e[1]))
    now = 0
    for t, _, msg in events:
        tr.append(msg.copy(time=t - now))
        now = t
    tr.append(mido.MetaMessage("end_of_track", time=max(0, length - now)))
    mid.save(str(path))


def load_config(cfg_path: Path):
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    src = Path(cfg["source"])
    if not src.is_absolute():
        src = cfg_path.parent / src if (cfg_path.parent / src).exists() else ROOT / src
    return cfg, src


USED_NAMES: set[tuple[str, str]] = set()


def folder_name(text: str) -> str:
    """Nome de pasta legível e válido no Windows (sem :?* etc. e sem ponto/espaço no fim)."""
    return re.sub(r'[<>:"/\|?*]', "", text).strip().rstrip(". ") or "Sem artista"


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", text) or "Song"


def build_song(cfg_path: Path, modes: set[str]) -> dict:
    cfg, src = load_config(cfg_path)
    title = cfg.get("title") or src.stem
    print(f"\n=== {title} ({cfg.get('artist', '')})")
    score = load_score(src)
    for w in score.warnings:
        print(f"AVISO: {w}")

    tempo = float(cfg.get("tempo") or score.tempo)
    if not TEMPO_MIN <= tempo <= TEMPO_MAX:
        raise ValueError(f"tempo {tempo:.0f} fora do limite da DR-880 ({TEMPO_MIN}-{TEMPO_MAX})")
    drum_part = pick_part(score.parts, cfg.get("drum_track"), lambda p: p.is_drums, "bateria")
    bass_part = pick_part(score.parts, cfg.get("bass_track"), is_bass, "baixo")
    if not drum_part and not bass_part:
        raise ValueError("sem faixa de bateria nem de baixo")
    print(f"Bateria: {drum_part.name if drum_part else '(nenhuma)'} | Baixo: {bass_part.name if bass_part else '(nenhum)'}")

    drum_map = {int(k): int(v) for k, v in (yaml.safe_load(
        (ROOT / "drum_map.yaml").read_text(encoding="utf-8")) or {}).get("map", {}).items()}
    lo, hi = cfg.get("bass_range", [28, 67])
    shift = int(cfg.get("bass_transpose", 0))
    grid = PPQ * 4 // int(cfg["quantize"]) if cfg.get("quantize") else None
    ml = score.measure_len
    total = len(score.measures)

    def span(a, b):
        start = score.measures[a]
        end = score.measures[b] if b < total else score.measures[-1] + ml
        return start, end

    def render(a, b):
        start, end = span(a, b)
        drums = slice_notes(drum_part.notes, start, end) if drum_part else []
        for n in drums:
            n.pitch = drum_map.get(n.pitch, n.pitch)
        bass = slice_notes(bass_part.notes, start, end, shift) if bass_part else []
        for n in bass:
            while n.pitch < lo:
                n.pitch += 12
            while n.pitch > hi:
                n.pitch -= 12
        if grid:
            quantize(drums, grid)
            quantize(bass, grid)
        return drums, bass

    band = folder_name(cfg.get("artist") or "Sem artista")
    slug = safe_name(title)
    n = 2
    while (band, slug) in USED_NAMES:          # mesma música duas vezes no FreeMIDI: Creep, Creep2...
        slug, n = f"{safe_name(title)}{n}", n + 1
    USED_NAMES.add((band, slug))
    result = {"slug": slug, "band": band, "title": title, "artist": cfg.get("artist", ""), "tempo": tempo, "measures": total,
              "drums": bool(drum_part), "bass": bool(bass_part), "parts": 0}

    if "full" in modes:
        out = ROOT / "output" / "completa" / band
        out.mkdir(parents=True, exist_ok=True)
        drums, bass = render(0, total)
        start, end = span(0, total)
        write_pattern(out / f"{slug}.mid", title, tempo, score.timesig, end - start, drums, bass)

    if "parts" in modes:
        # Seções: do YAML (compassos tocados, 1-based, inclusivo), dos marcadores ou blocos fixos.
        if cfg.get("sections"):
            sections = [(s["name"], s["from"] - 1, s["to"]) for s in cfg["sections"]]
        elif score.markers:
            markers = dict(score.markers)
            starts = sorted(markers)
            if starts[0] != 0:
                starts.insert(0, 0)
                markers[0] = "Intro"
            bounds = starts + [total]
            sections = [(markers[a], a, b) for a, b in zip(bounds, bounds[1:]) if b > a]
        else:
            n = int(cfg.get("auto_section_measures", 8))
            print(f"AVISO: sem marcadores; dividindo em blocos de {n} compassos.")
            sections = [("Parte", a, min(a + n, total)) for a in range(0, total, n)]

        out_dir = ROOT / "output" / "partes" / band / slug
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        unique: dict[tuple, dict] = {}
        song_order = []
        next_pattern = int(cfg.get("first_pattern", 401))
        for name, a, b in sections:
            drums, bass = render(a, b)
            if not drums and not bass:
                continue
            sig = (b - a, tuple(sorted((n.start, n.pitch, 0) for n in drums)),
                   tuple(sorted((n.start, n.pitch, 1) for n in bass)))
            if sig not in unique:
                idx = len(unique) + 1
                same_name = sum(1 for p in unique.values() if p["base"] == name)
                base, name = name, f"{name} {same_name + 1}" if same_name else name
                fname = f"{idx:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', name).strip('_').lower()}.mid"
                write_pattern(out_dir / fname, name, tempo, score.timesig, span(a, b)[1] - span(a, b)[0], drums, bass)
                unique[sig] = {"file": fname, "name": name, "base": base, "pattern": next_pattern,
                               "measures": b - a, "notes": len(drums) + len(bass)}
                next_pattern += 1
            p = unique[sig]
            if song_order and song_order[-1][0] is p:
                song_order[-1][1] += 1
            else:
                song_order.append([p, 1])

        lines = [f"{title} - {cfg.get('artist', '')}".strip(" -"),
                 f"Tempo: {tempo:.0f} BPM | Compasso: {score.timesig[0]}/{score.timesig[1]}",
                 f"Bateria: {'sim' if drum_part else 'NAO'} | Baixo: {'sim' if bass_part else 'NAO'}",
                 "Na importação: MIDI Ch. Drum = 10, MIDI Ch. Bass = 2", "",
                 "PATTERNS (importe um arquivo por vez no pattern indicado):"]
        for p in unique.values():
            lines.append(f"  U{p['pattern']:03d}  <-  {p['file']:<28} ({p['name']}, {p['measures']} compassos, {p['notes']} notas)")
        lines += ["", "ORDEM DO SONG:"]
        for i, (p, reps) in enumerate(song_order, 1):
            lines.append(f"  {i:>2}. U{p['pattern']:03d} {p['name']:<20} x{reps}")
        (out_dir / "PLANO_DR880.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        result["parts"] = len(unique)
        print(f"{len(unique)} partes -> {out_dir}")
    return result


def cmd_build(args):
    modes = {"full", "parts"} if args.mode == "both" else {args.mode}
    configs = []
    for pattern in args.config:
        configs += sorted(Path().glob(pattern)) if any(ch in pattern for ch in "*?") else [Path(pattern)]
    done, failed = [], []
    for c in configs:
        try:
            done.append(build_song(c, modes))
        except Exception as e:  # arquivo corrompido ou fora do padrão: pula e segue
            print(f"FALHOU {c}: {e}")
            failed.append((str(c), str(e)))
    if "full" in modes and done:
        lines = ["Músicas completas (cada arquivo = 1 pattern; Drum ch 10, Bass ch 2)", ""]
        for r in sorted(done, key=lambda r: (r["band"].lower(), r["title"].lower())):
            lines.append(f"  {r['band'] + '/' + r['slug'] + '.mid':<55} {r['tempo']:>4.0f} BPM  {r['measures']:>3} compassos  "
                         f"bateria={'sim' if r['drums'] else 'NAO'} baixo={'sim' if r['bass'] else 'NAO'}  "
                         f"({r['title']} - {r['artist']})")
        (ROOT / "output" / "completa" / "LISTA.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nResumo: {len(done)} ok, {len(failed)} com falha.")
    for c, e in failed:
        print(f"  - {c}: {e}")


def cmd_check(args):
    files = sorted(Path(args.folder).glob("*.mid"))
    if not files:
        sys.exit("Nenhum .mid encontrado.")
    bad = 0
    for f in files:
        problems = []
        mid = mido.MidiFile(str(f))
        if mid.type == 2:
            problems.append("Format 2")
        tempos, sigs, channels, notes = [], [], set(), 0
        for track in mid.tracks:
            tick = 0
            for msg in track:
                tick += msg.time
                if msg.type == "set_tempo":
                    tempos.append((tick, mido.tempo2bpm(msg.tempo)))
                elif msg.type == "time_signature":
                    sigs.append(tick)
                elif msg.type == "note_on" and msg.velocity:
                    channels.add(msg.channel + 1)
                    notes += 1
        if len(tempos) != 1 or tempos[0][0] != 0:
            problems.append(f"precisa de 1 tempo no início (tem {len(tempos)})")
        elif not TEMPO_MIN <= round(tempos[0][1]) <= TEMPO_MAX:
            problems.append(f"tempo {tempos[0][1]:.0f} fora de {TEMPO_MIN}-{TEMPO_MAX}")
        if any(t != 0 for t in sigs):
            problems.append("mudança de compasso no meio")
        if channels - {DRUM_CH + 1, BASS_CH + 1}:
            problems.append(f"canais extras {sorted(channels - {DRUM_CH + 1, BASS_CH + 1})}")
        if not notes:
            problems.append("sem notas")
        bad += bool(problems)
        print(f"{'OK  ' if not problems else 'ERRO'} {f.name}: {notes} notas, canais {sorted(channels)}"
              + (f" -> {'; '.join(problems)}" if problems else ""))
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("inspect").add_argument("file")
    b = sub.add_parser("build")
    b.add_argument("config", nargs="+", help="um ou mais YAML (aceita songs/*.yaml)")
    b.add_argument("--mode", choices=["both", "full", "parts"], default="both",
                   help="full = musica inteira num pattern; parts = um pattern por secao")
    sub.add_parser("check").add_argument("folder")
    args = ap.parse_args()
    {"inspect": cmd_inspect, "build": cmd_build, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    main()
