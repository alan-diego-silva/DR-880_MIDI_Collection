#!/usr/bin/env python3
"""Procura e baixa MIDIs do FreeMIDI para uma lista de músicas e cria o YAML de cada uma.

Uso:
    py fetch_freemidi.py songs/lista.txt              # uma música por linha
    py fetch_freemidi.py --artists songs/artistas.txt # um artista por linha: baixa tudo dele

Formato da lista: uma música por linha, "Título – Artista" (travessão ou hífen com espaços).
Os MIDIs vão para sources/ (fora do Git) e os YAML para songs/. Músicas já baixadas são puladas.
"""
import html
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent
BASE = "https://freemidi.org"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
DELAY = 1.5  # segundos entre requisições, para não sobrecarregar o site
STOP = {"the", "a", "an", "and", "of", "feat", "ft", "with", "de", "la", "le"}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def tokens(text: str) -> set[str]:
    return {t for t in slugify(text).split("-") if t and t not in STOP}


def parse_line(line: str):
    line = line.strip()
    sep = next((s for s in (" – ", " — ", " - ") if s in line), None)
    if not sep:
        return None
    title, artist = line.rsplit(sep, 1)
    title = re.sub(r"\s*\((feat|with)[^)]*\)", "", title, flags=re.I)
    title = re.split(r"\s+-\s+", title)[0].strip()          # tira " - Remastered 2009" etc.
    artist = artist.split(",")[0].strip()                    # só o artista principal
    return title, artist


def search(session, title, artist):
    best, best_score = None, 0
    for query in (title, f"{artist} {title}"):
        page = session.get(f"{BASE}/search", params={"q": query}, timeout=30).text
        time.sleep(DELAY)
        for song_id, slug in re.findall(r'href="/download3-(\d+)-([^"]+)"', page):
            st = set(slug.split("-"))
            t_hit = len(tokens(title) & st) / max(1, len(tokens(title)))
            a_hit = len(tokens(artist) & st) / max(1, len(tokens(artist)))
            if t_hit < 1 or a_hit < 0.5:
                continue
            score = t_hit + a_hit - 0.01 * len(st)              # prefere slugs mais "limpos"
            if score > best_score:
                best, best_score = (song_id, slug), score
        if best:
            return best
    return None


def download(session, song_id, slug, dest: Path) -> bool:
    page = f"{BASE}/download3-{song_id}-{slug}"
    session.get(page, timeout=30)
    time.sleep(DELAY)
    r = session.get(f"{BASE}/getter-{song_id}", headers={"Referer": page}, timeout=60)
    time.sleep(DELAY)
    if r.content[:4] != b"MThd":
        return False
    dest.write_bytes(r.content)
    return True


def find_artist(session, artist):
    """Procura a página do artista no FreeMIDI (todos os tokens do nome precisam bater)."""
    compact = slugify(artist).replace("-", "")
    for query in (artist, f"the {artist}", re.sub(r"[^\w\s]", "", artist)):
        page = session.get(f"{BASE}/search", params={"q": query}, timeout=30).text
        time.sleep(DELAY)
        for artist_id, slug in re.findall(r'href="?/?artist-(\d+)-([a-z0-9-]+)', page):
            if tokens(artist) <= set(slug.split("-")) or slug.replace("-", "") in (compact, "the" + compact):
                return artist_id, slug
    return None


def artist_songs(session, artist_id, slug):
    """Todas as músicas do artista; a página lista 50 por vez (artist-ID-slug-P-1, -P-2...)."""
    songs, page_n = {}, 0
    while True:
        suffix = f"-P-{page_n}" if page_n else ""
        page = session.get(f"{BASE}/artist-{artist_id}-{slug}{suffix}", timeout=30).text
        time.sleep(DELAY)
        before = len(songs)
        for song_id, song_slug, title in re.findall(
                r'href="?/?download3-(\d+)-([a-z0-9-]+)"?[^>]*>\s*([^<]+?)\s*</a>', page):
            songs.setdefault(song_id, (song_slug, title))
        if len(songs) == before or f"{slug}-P-{page_n + 1}" not in page:
            break
        page_n += 1
    return [(sid, sl, t) for sid, (sl, t) in songs.items()]


def save(session, title, artist, hit, found, missing, label, batch):
    name = slugify(f"{artist} {title}")
    src = ROOT / "sources" / f"{name}.mid"
    cfg = ROOT / "songs" / f"{name}.yaml"
    if src.exists():
        print(f"{label}: já baixado")
        found.append((title, artist, "já existia"))
    else:
        try:
            hit = hit or search(session, title, artist)
            if not hit or not download(session, *hit, src):
                print(f"{label}: NÃO ENCONTRADO")
                missing.append((title, artist))
                return
            print(f"{label}: ok ({hit[1]})")
            found.append((title, artist, hit[1]))
        except requests.RequestException as e:
            print(f"{label}: erro de rede ({e})")
            missing.append((title, artist))
            return
    if not cfg.exists():
        data = {"title": html.unescape(title), "artist": artist,
                "source": f"sources/{name}.mid", "first_pattern": 401}
        cfg.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
                       + "# Veja songs/where-is-my-mind.yaml para as opções.\n", encoding="utf-8")
    batch.append(f"songs/{name}.yaml")


def main():
    args = sys.argv[1:]
    by_artist = "--artists" in args
    args = [a for a in args if a != "--artists"]
    if len(args) != 1:
        sys.exit(__doc__)
    lines = [l.strip() for l in Path(args[0]).read_text(encoding="utf-8").splitlines() if l.strip()]

    (ROOT / "sources").mkdir(exist_ok=True)
    (ROOT / "songs").mkdir(exist_ok=True)
    (ROOT / "output").mkdir(exist_ok=True)
    session = requests.Session()
    session.headers.update(UA)
    found, missing, batch = [], [], []

    if by_artist:
        for artist in lines:
            hit = find_artist(session, artist)
            if not hit:
                print(f"== {artist}: artista NÃO ENCONTRADO")
                missing.append(("(todas)", artist))
                continue
            songs = artist_songs(session, *hit)
            print(f"== {artist}: {len(songs)} músicas")
            for i, (song_id, song_slug, title) in enumerate(songs, 1):
                save(session, title, artist, (song_id, song_slug), found, missing,
                     f"  [{i}/{len(songs)}] {title}", batch)
    else:
        seen, songs = set(), []
        for line in lines:
            parsed = parse_line(line)
            if parsed and (key := (slugify(parsed[0]), slugify(parsed[1]))) not in seen:
                seen.add(key)
                songs.append(parsed)
        for i, (title, artist) in enumerate(songs, 1):
            save(session, title, artist, None, found, missing, f"[{i}/{len(songs)}] {title} – {artist}", batch)

    report = ["ENCONTRADAS:"] + [f"  {t} – {a}  ({s})" for t, a, s in found] + \
             ["", "NÃO ENCONTRADAS NO FREEMIDI:"] + [f"  {t} – {a}" for t, a in missing]
    (ROOT / "output" / "DOWNLOADS.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    (ROOT / "output" / "LOTE.txt").write_text("\n".join(batch) + "\n", encoding="utf-8", newline="\n")
    print(f"\n{len(found)} encontradas, {len(missing)} não encontradas. Relatório: output/DOWNLOADS.txt")
    print("Para gerar os patterns deste lote: py dr880.py build $(cat output/LOTE.txt)")


if __name__ == "__main__":
    main()
