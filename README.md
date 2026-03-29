# DJ Metadata Fixer

A Python desktop app that bulk-cleans YouTube/social-media music filenames, writes proper metadata tags (ID3 · MP4 atoms · Matroska), and renames files for DJ software — Rekordbox, Serato, Traktor.

---

## Features

- **Bulk folder scan** — drop a folder and every supported media file loads instantly
- **Smart filename parser** — strips VEVO channel suffixes, Topic channels, and known artist channels; normalises `feat.` / `ft.` / `Prod. By`
- **Full tag writing** — Artist, Title, Album, Genre, Year, Track, BPM, Key, Comment, Composer, Grouping, Remix, Remixer, Label, Rating
- **Format support** — MP3 (ID3v2), MP4/M4A/M4V (iTunes atoms), MKV/WebM/AVI/MOV/FLV (ffmpeg)
- **Atomic file writes** — MKV/WebM tags written via a tmp-then-replace strategy; no partial writes
- **Safe rename** — `Artist - Title.ext` with `/` and `:` sanitised
- **Inline editing** — click any Artist or Title cell to edit in-place
- **Edit dialog** — per-row dialog with live rename preview
- **Process All** — one-click tag + rename for every loaded file
- **Dark mode UI** — built with CustomTkinter

---

## Screenshots

> *(Add screenshots here once the UI is settled)*

---

## Requirements

| Requirement | Version |
|---|---|
| Python | ≥ 3.13 |
| [uv](https://docs.astral.sh/uv/) | any recent |
| [ffmpeg + ffprobe](https://ffmpeg.org/download.html) | any recent (required for MKV/WebM/AVI/MOV/FLV) |

> ffmpeg/ffprobe must be on your `PATH`. MP3 and MP4 files work without ffmpeg.

---

## Installation

### 1 — Clone the repo

```bash
git clone https://github.com/allwavemedia/dj-metadata-fixer.git
cd dj-metadata-fixer
```

### 2 — Install uv (if you don't have it)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 3 — Install dependencies

```bash
uv sync
```

This creates a `.venv` and installs `customtkinter` and `mutagen` automatically.

### 4 — Install ffmpeg (macOS)

```bash
brew install ffmpeg
```

For Windows/Linux see [ffmpeg.org/download.html](https://ffmpeg.org/download.html).

---

## Running the App

```bash
uv run python app.py
```

Or, if installed as a script entry-point:

```bash
uv run dj-fix
```

---

## Usage

1. Click **Load Folder** and select the directory containing your music/video files.
2. The table populates with parsed Artist and Title fields — review and correct any row inline.
3. Click **Edit** on a row to open the full metadata dialog.
4. Click **Process All** to write tags and rename every file.

> Files are tagged and renamed in-place. Keep a backup of originals before bulk-processing.

---

## Supported Formats

| Extension | Tag method |
|---|---|
| `.mp3` | Mutagen ID3v2 (TXXX for extended fields) |
| `.mp4` `.m4a` `.m4v` | Mutagen MP4 atoms (iTunes freeform `----` atoms for extended fields) |
| `.mkv` `.webm` `.avi` `.mov` `.flv` | ffmpeg `-metadata` + atomic tmp-replace |

---

## Project Structure

```
dj_metadata_fixer/
├── app.py                  # CustomTkinter GUI
├── metadata_engine.py      # Core parsing, tagging, rename engine
├── fix_metadata.py         # CLI entry-point
├── main.py                 # Alternative launcher
├── pyproject.toml
├── uv.lock
├── plan/                   # Implementation plans & session handoffs
├── tests/
│   ├── conftest.py         # Fixtures (minimal MP3/MP4/MKV helpers)
│   └── test_metadata_engine.py   # 80 e2e tests
└── .github/
    ├── copilot-instructions.md
    ├── agents/
    ├── instructions/
    ├── prompts/
    └── skills/
```

---

## Development

### Running tests

```bash
uv run pytest tests/ -v
```

80 tests covering:
- `TagData` dataclass and all field defaults
- `validate_tag_data` — every validation branch
- `parse_filename` — standard, VEVO, Topic, manual overrides, no-separator
- `normalize_title` / `normalize_artist`
- `safe_filename`, `preview_file`, `scan_directory`
- Full write → read roundtrips for MP3, MP4, and MKV
- `process_file` — tag + rename, collision detection, missing-field guard
- `write_tags` backward-compat shim

### Installing dev dependencies

```bash
uv sync --group dev
```

---

## Metadata Field Mapping

| TagData field | MP3 (ID3) | MP4 (atom) | MKV (ffmpeg) |
|---|---|---|---|
| `artist` | `TPE1` | `©ART` | `artist` |
| `title` | `TIT2` | `©nam` | `title` |
| `album` | `TALB` | `©alb` | `album` |
| `genre` | `TCON` | `©gen` | `genre` |
| `year` | `TDRC` | `©day` | `date` |
| `track` | `TRCK` | `trkn` | `track` |
| `comment` | `COMM` | `©cmt` | `comment` |
| `composer` | `TCOM` | `©wrt` | `composer` |
| `grouping` | `TIT1` | `©grp` | `grouping` |
| `bpm` | `TBPM` | `tmpo` | `bpm` |
| `key` | `TKEY` | `----:com.apple.iTunes:initialkey` | — |
| `remix` | `TXXX:REMIX` | `----:com.apple.iTunes:REMIX` | — |
| `remixer` | `TXXX:REMIXER` | `----:com.apple.iTunes:REMIXER` | — |
| `label` | `TXXX:LABEL` | `----:com.apple.iTunes:LABEL` | — |
| `rating` | `TXXX:RATING` | `----:com.apple.iTunes:RATING` | — |
| `bpm` | `TBPM` | `tmpo` | `bpm` |
| `Emoji` | `SERATO RATING EMOJI` | `` | `` |
| `Play Count` | `SERATO_PLAYCOUNT` | `` | `` |

App-only fields (`color`, `gain`, `first_seen`, `first_play`, `last_play`, `user1`, `user2`) are stored in the app state only and are never written to the file.

---

## License

MIT — see [LICENSE](LICENSE) for details.

---

## Roadmap

- **Phase B** — Advanced Tag Editor dialog (all TagData fields, per-file)
- **Phase C** — SQLite app-state persistence (play count, colour, user fields)
- **Phase D** — Batch operations, undo history, waveform preview
