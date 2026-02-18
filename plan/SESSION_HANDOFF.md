---
goal: Session Handoff — DJ Metadata Fixer Phase A Implementation
version: 1.0
date_created: 2026-02-18
status: 'Planned'
tags: [handoff, session, phase-a, metadata-engine]
---

# Session Handoff — DJ Metadata Fixer

![Status: Ready to Implement](https://img.shields.io/badge/status-Ready%20to%20Implement-yellow)

> **Read this document at the start of a new chat session before touching any code.**

---

## 1. Project Overview

**What it is**: `DJ Metadata Fixer` — a Python/CustomTkinter desktop app that bulk-loads music/video
files, cleans YouTube/social-media filenames, writes ID3/MP4/ffmpeg metadata tags, and renames
files for DJ software (Rekordbox, Serato, Traktor).

**Runtime**: Python 3.13 · `uv` package manager · `.venv` in project root  
**Run app**: `cd "/Users/laurencedoby/Music/2026 Videos/dj_metadata_fixer" && uv run python app.py`  
**Project root**: `/Users/laurencedoby/Music/2026 Videos/dj_metadata_fixer/`

---

## 2. Files to Read Before Starting

Read these files in order before writing any code:

| Priority | File | Why |
|----------|------|-----|
| 1 | `metadata_engine.py` (lines 1–289) | This is the ONLY file changed in Phase A |
| 2 | `plan/feature-tag-editor-1.md` | Canonical task breakdown and acceptance criteria |
| 3 | `app.py` lines 60–95 | `FileRow` class — understand how artist/title are currently stored |
| 4 | `IMPLEMENTATION_PLAN.md` | Narrative overview and format mapping table |

---

## 3. Current Codebase State

### `metadata_engine.py` — What Already Exists

```python
# Imports present:
import os, re, subprocess
from mutagen.mp4 import MP4
from mutagen.id3 import ID3, TIT2, TPE1

# Functions that EXIST and must NOT be broken:
write_tags(filepath, artist, title) -> tuple[bool, str]   # line ~195
tag_mp3(filepath, artist, title) -> tuple[bool, str]      # line ~152
tag_mp4(filepath, artist, title) -> tuple[bool, str]      # line ~144
tag_with_ffmpeg(filepath, artist, title) -> tuple[bool, str] # line ~162
process_file(filepath, artist, title) -> dict              # line ~237
scan_directory(directory) -> list[str]                     # line ~218
parse_filename(filename) -> tuple[str, str, str]           # early in file
safe_filename(name) -> str                                 # line ~207
```

### `app.py` — What Exists (READ-ONLY for Phase A)

```python
class FileRow:
    # Only stores: artist_var, title_var (ctk.StringVar)
    # Phase A does NOT touch app.py
    pass
```

### What Does NOT Exist Yet (Phase A must create these)

```python
# These are ABSENT from metadata_engine.py:
TagData          # dataclass
validate_tag_data(tag_data) -> list[str]
read_tags(filepath) -> TagData
write_tag_data(filepath, tag_data) -> tuple[bool, str]
_write_mp3_tags(audio, tag_data)
_write_mp4_tags(video, tag_data)
_write_ffmpeg_tags(filepath, tag_data) -> tuple[bool, str]
```

---

## 4. Phase A — What To Build (in `metadata_engine.py` only)

### TASK-A01 — Add `TagData` dataclass

Add these imports at the top of `metadata_engine.py`:
```python
from dataclasses import dataclass, field
from typing import Optional
```

Then add this dataclass (place after imports, before `MEDIA_EXTENSIONS`):

```python
@dataclass
class TagData:
    # Required
    artist: str = ""
    title: str = ""
    # Portable file-tag fields
    album: Optional[str] = None
    genre: Optional[str] = None
    year: Optional[str] = None
    track: Optional[str] = None
    comment: Optional[str] = None
    composer: Optional[str] = None
    grouping: Optional[str] = None
    bpm: Optional[str] = None
    key: Optional[str] = None
    # Extended best-effort fields
    remix: Optional[str] = None
    remixer: Optional[str] = None
    label: Optional[str] = None
    rating: Optional[str] = None
    # App-only fields (never written to file)
    color: Optional[str] = None
    gain: Optional[str] = None
    play_count: Optional[int] = None
    first_seen: Optional[str] = None
    first_play: Optional[str] = None
    last_play: Optional[str] = None
    user1: Optional[str] = None
    user2: Optional[str] = None
```

### TASK-A02 — `validate_tag_data`

```python
def validate_tag_data(tag_data: TagData) -> list[str]:
    """
    Validate tag_data fields. Returns list of error strings (empty = valid).
    Does not raise — callers decide what to do with errors.
    """
    errors = []
    if not tag_data.artist:
        errors.append("artist is required")
    if not tag_data.title:
        errors.append("title is required")
    if tag_data.year and tag_data.year.strip():
        if not re.match(r'^\d{4}$', tag_data.year.strip()):
            errors.append(f"year must be a 4-digit number, got: {tag_data.year!r}")
    if tag_data.track and tag_data.track.strip():
        if not re.match(r'^\d+(/\d+)?$', tag_data.track.strip()):
            errors.append(f"track must be an integer or 'n/total', got: {tag_data.track!r}")
    if tag_data.bpm and tag_data.bpm.strip():
        try:
            bpm_val = float(tag_data.bpm)
            if bpm_val <= 0:
                errors.append(f"bpm must be a positive number, got: {tag_data.bpm!r}")
        except ValueError:
            errors.append(f"bpm must be a number, got: {tag_data.bpm!r}")
    if tag_data.rating and tag_data.rating.strip():
        try:
            r = float(tag_data.rating)
            if not 0 <= r <= 5:
                errors.append(f"rating must be between 0 and 5, got: {tag_data.rating!r}")
        except ValueError:
            errors.append(f"rating must be a number, got: {tag_data.rating!r}")
    return errors
```

### TASK-A03 — `read_tags`

```python
def read_tags(filepath: str) -> TagData:
    """
    Read existing metadata from a file into a TagData instance.
    Returns TagData with empty optional fields on any read failure.
    """
    ext = os.path.splitext(filepath)[1].lower()
    td = TagData()
    try:
        if ext == '.mp3':
            _read_mp3_tags(filepath, td)
        elif ext in ('.mp4', '.m4a', '.m4v'):
            _read_mp4_tags(filepath, td)
        else:
            _read_ffprobe_tags(filepath, td)
    except Exception as e:
        import warnings
        warnings.warn(f"read_tags failed for {filepath!r}: {e}")
    return td
```

### TASK-A03 (continued) — private read helpers

```python
def _read_mp3_tags(filepath: str, td: TagData) -> None:
    from mutagen.id3 import ID3NoHeaderError
    try:
        audio = ID3(filepath)
    except ID3NoHeaderError:
        return
    td.artist = str(audio.get('TPE1', ''))
    td.title = str(audio.get('TIT2', ''))
    td.album = str(audio.get('TALB', '')) or None
    td.genre = str(audio.get('TCON', '')) or None
    td.year = str(audio.get('TDRC', '')) or None
    td.track = str(audio.get('TRCK', '')) or None
    td.composer = str(audio.get('TCOM', '')) or None
    td.grouping = str(audio.get('TIT1', '')) or None
    td.bpm = str(audio.get('TBPM', '')) or None
    td.key = str(audio.get('TKEY', '')) or None
    # COMM frames
    for frame in audio.values():
        if frame.FrameID == 'COMM':
            td.comment = str(frame.text[0]) if frame.text else None
            break
    # TXXX frames for extended fields
    txxx_map = {'REMIX': 'remix', 'REMIXER': 'remixer', 'LABEL': 'label', 'RATING': 'rating'}
    for frame in audio.values():
        if frame.FrameID == 'TXXX' and frame.desc.upper() in txxx_map:
            setattr(td, txxx_map[frame.desc.upper()], str(frame.text[0]) if frame.text else None)


def _read_mp4_tags(filepath: str, td: TagData) -> None:
    video = MP4(filepath)
    def _get(key):
        val = video.tags.get(key) if video.tags else None
        if val:
            return str(val[0]) if isinstance(val[0], str) else None
        return None
    td.artist = _get('\xa9ART') or ''
    td.title = _get('\xa9nam') or ''
    td.album = _get('\xa9alb')
    td.genre = _get('\xa9gen')
    td.year = _get('\xa9day')
    td.track = str(video.tags.get('trkn', [[None]])[0][0]) if video.tags and 'trkn' in video.tags else None
    td.comment = _get('\xa9cmt')
    td.composer = _get('\xa9wrt')
    td.grouping = _get('\xa9grp')
    tmpo = video.tags.get('tmpo') if video.tags else None
    td.bpm = str(tmpo[0]) if tmpo else None
    # Freeform iTunes atoms for extended fields
    freeform_map = {
        '----:com.apple.iTunes:initialkey': 'key',
        '----:com.apple.iTunes:REMIX': 'remix',
        '----:com.apple.iTunes:REMIXER': 'remixer',
        '----:com.apple.iTunes:LABEL': 'label',
        '----:com.apple.iTunes:RATING': 'rating',
    }
    if video.tags:
        for atom_key, attr in freeform_map.items():
            val = video.tags.get(atom_key)
            if val:
                setattr(td, attr, val[0].decode('utf-8', errors='replace') if isinstance(val[0], bytes) else str(val[0]))


def _read_ffprobe_tags(filepath: str, td: TagData) -> None:
    import json
    cmd = [
        'ffprobe', '-v', 'quiet', '-print_format', 'json',
        '-show_entries', 'format_tags', filepath
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        return
    data = json.loads(result.stdout or '{}')
    tags = data.get('format', {}).get('tags', {})
    # ffprobe tag keys are case-insensitive; normalise
    tags = {k.lower(): v for k, v in tags.items()}
    td.artist = tags.get('artist', '')
    td.title = tags.get('title', '')
    td.album = tags.get('album')
    td.genre = tags.get('genre')
    td.year = tags.get('date')
    td.track = tags.get('track')
    td.comment = tags.get('comment')
    td.composer = tags.get('composer')
```

### TASK-A04 — `_write_mp3_tags`

```python
def _write_mp3_tags(audio: 'ID3', td: TagData) -> None:
    """Apply all TagData fields to an open ID3 object (does not save)."""
    from mutagen.id3 import (
        TIT2, TPE1, TALB, TCON, TDRC, TRCK, TCOM, TIT1, TBPM, TKEY, TXXX,
        COMM
    )
    audio.add(TIT2(encoding=3, text=td.title))
    audio.add(TPE1(encoding=3, text=td.artist))
    if td.album is not None:    audio.add(TALB(encoding=3, text=td.album))
    if td.genre is not None:    audio.add(TCON(encoding=3, text=td.genre))
    if td.year is not None:     audio.add(TDRC(encoding=3, text=td.year))
    if td.track is not None:    audio.add(TRCK(encoding=3, text=td.track))
    if td.comment is not None:  audio.add(COMM(encoding=3, lang='eng', desc='', text=td.comment))
    if td.composer is not None: audio.add(TCOM(encoding=3, text=td.composer))
    if td.grouping is not None: audio.add(TIT1(encoding=3, text=td.grouping))
    if td.bpm is not None:      audio.add(TBPM(encoding=3, text=td.bpm))
    if td.key is not None:      audio.add(TKEY(encoding=3, text=td.key))
    for desc, val in [('REMIX', td.remix), ('REMIXER', td.remixer),
                      ('LABEL', td.label), ('RATING', td.rating)]:
        if val is not None:
            audio.add(TXXX(encoding=3, desc=desc, text=val))
```

### TASK-A05 — `_write_mp4_tags`

```python
def _write_mp4_tags(video: 'MP4', td: TagData) -> None:
    """Apply all TagData fields to an open MP4 object (does not save)."""
    from mutagen.mp4 import MP4FreeForm
    if video.tags is None:
        video.add_tags()
    video.tags['\xa9nam'] = [td.title]
    video.tags['\xa9ART'] = [td.artist]
    if td.album is not None:    video.tags['\xa9alb'] = [td.album]
    if td.genre is not None:    video.tags['\xa9gen'] = [td.genre]
    if td.year is not None:     video.tags['\xa9day'] = [td.year]
    if td.comment is not None:  video.tags['\xa9cmt'] = [td.comment]
    if td.composer is not None: video.tags['\xa9wrt'] = [td.composer]
    if td.grouping is not None: video.tags['\xa9grp'] = [td.grouping]
    if td.track is not None:
        try:
            parts = td.track.split('/')
            trkn = (int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)
            video.tags['trkn'] = [trkn]
        except (ValueError, IndexError):
            pass
    if td.bpm is not None:
        try:
            video.tags['tmpo'] = [int(float(td.bpm))]
        except ValueError:
            pass
    freeform_map = {
        'key': '----:com.apple.iTunes:initialkey',
        'remix': '----:com.apple.iTunes:REMIX',
        'remixer': '----:com.apple.iTunes:REMIXER',
        'label': '----:com.apple.iTunes:LABEL',
        'rating': '----:com.apple.iTunes:RATING',
    }
    for attr, atom_key in freeform_map.items():
        val = getattr(td, attr)
        if val is not None:
            video.tags[atom_key] = [MP4FreeForm(val.encode('utf-8'))]
```

### TASK-A06 — `_write_ffmpeg_tags`

```python
def _write_ffmpeg_tags(filepath: str, td: TagData) -> tuple[bool, str]:
    """Write TagData to MKV/WebM/other containers via ffmpeg -metadata. Atomic replace."""
    base, ext = os.path.splitext(filepath)
    tmp_path = f"{base}.__tmp_tag__{ext}"
    ffmpeg_map = [
        ('title', td.title), ('artist', td.artist),
        ('album', td.album), ('genre', td.genre), ('date', td.year),
        ('track', td.track), ('comment', td.comment), ('composer', td.composer),
        ('grouping', td.grouping), ('bpm', td.bpm),
    ]
    metadata_args = []
    for key, val in ffmpeg_map:
        if val:
            metadata_args += ['-metadata', f'{key}={val}']
    try:
        cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
               '-i', filepath, '-c', 'copy'] + metadata_args + ['-map', '0', tmp_path]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if result.returncode != 0:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            return False, f'ffmpeg error: {result.stderr.strip()[:200]}'
        os.replace(tmp_path, filepath)
        return True, ''
    except subprocess.TimeoutExpired:
        if os.path.exists(tmp_path): os.remove(tmp_path)
        return False, 'ffmpeg timed out'
    except Exception as e:
        if os.path.exists(tmp_path): os.remove(tmp_path)
        return False, f'ffmpeg failed: {e}'
```

### TASK-A07 — `write_tag_data`

```python
def write_tag_data(filepath: str, tag_data: TagData) -> tuple[bool, str]:
    """
    Write a TagData instance to the file's metadata.
    Dispatches to the correct format handler. App-only fields are not written.
    """
    ext = os.path.splitext(filepath)[1].lower()
    if ext in ('.mp4', '.m4a', '.m4v'):
        try:
            video = MP4(filepath)
            _write_mp4_tags(video, tag_data)
            video.save()
            return True, ''
        except Exception as e:
            return False, f'MP4 tagging failed: {e}'
    elif ext == '.mp3':
        try:
            try:
                audio = ID3(filepath)
            except Exception:
                audio = ID3()
            _write_mp3_tags(audio, tag_data)
            audio.save(filepath)
            return True, ''
        except Exception as e:
            return False, f'MP3 tagging failed: {e}'
    else:
        return _write_ffmpeg_tags(filepath, tag_data)
```

### TASK-A08 — Update `write_tags` (backward-compat shim)

Replace the existing `write_tags` function body:
```python
def write_tags(filepath: str, artist: str, title: str) -> tuple[bool, str]:
    """
    Backward-compatible shim. Builds a minimal TagData and calls write_tag_data.
    All existing callers continue to work without change.
    """
    return write_tag_data(filepath, TagData(artist=artist, title=title))
```

### TASK-A09 — Update `process_file`

In `process_file`, replace the `write_tags` call:
```python
# Replace:
ok, err = write_tags(filepath, artist, title)

# With:
td = TagData(artist=artist, title=title)
errors = validate_tag_data(td)
if errors:
    result['error'] = '; '.join(errors)
    return result
ok, err = write_tag_data(filepath, td)
```

### TASK-A10 — Export `TagData` from module

Add `TagData`, `read_tags`, `write_tag_data`, `validate_tag_data` to the imports in `app.py`:
```python
# In app.py try/except import block — add to both branches:
from metadata_engine import (
    scan_directory, parse_filename, safe_filename,
    write_tags, MEDIA_EXTENSIONS,
    TagData, read_tags, write_tag_data, validate_tag_data,  # NEW
)
```

---

## 5. Backward Compatibility Test

After completing TASK-A01 through A10, verify by running the existing app:

```bash
cd "/Users/laurencedoby/Music/2026 Videos/dj_metadata_fixer"
uv run python app.py
```

Expected: app launches, loads files, "Process All" works identically to before, no import errors.

Manual verification:
1. Load any folder with MP3/MP4 files
2. Click "Process All"
3. Verify files are still tagged artist + title correctly
4. Verify renamed filenames are unchanged

---

## 6. Decisions Already Made (No Re-Deliberation Needed)

| Decision | Choice | Reason |
|----------|--------|--------|
| Dataclass vs TypedDict | `@dataclass` | Mutable, supports defaults, type-checkable |
| App-only field storage | SQLite (`app_state.sqlite`) | Atomic writes, proper queries, stdlib |
| SQLite location | `~/.dj_metadata_fixer/app_state.sqlite` | User-home keeps app data away from project |
| Extended field (MP3) | `TXXX` frames with named descriptors | Standard ID3 pattern, Mutagen-native |
| Extended field (MP4) | `----:com.apple.iTunes:FIELDNAME` atoms | Standard iTunes freeform atom pattern |
| Keep `EditDialog` | Yes, unchanged for Phase A/B | Quick 2-field edit stays fast; `AdvancedTagDialog` is additive |
| Replace `tag_mp3`/`tag_mp4`/`tag_with_ffmpeg` | No — keep them, update `write_tags` shim | `write_tags` just calls `write_tag_data` now; individual functions still useful |
| Phase sequence | A → B → C → D strictly | A must be complete and tested before UI changes |

---

## 7. Key Copilot Skills Available

Type these slash commands in Copilot Chat to activate relevant skills:

| Command | Skills |
|---------|--------|
| `/task-plan-implementation` | Systematic task-by-task tracking with change log |
| `/spec-driven-workflow-v1` | Full 6-phase workflow if scope changes |
| `/security-and-owasp` | Security review before committing file-write code |
| `/implementation-plan-generation-mode` | If plan needs updating |

---

## 8. Files Reference

| File | Path |
|------|------|
| Engine (modify in Phase A) | `metadata_engine.py` |
| GUI (read-only in Phase A) | `app.py` |
| Structured task plan | `plan/feature-tag-editor-1.md` |
| Narrative overview | `IMPLEMENTATION_PLAN.md` |
| Copilot project rules | `.github/copilot-instructions.md` |
| Scoped Python instructions | `.github/instructions/python-metadata-editor.instructions.md` |
| Implementation agent | `.github/agents/dj-metadata-implementer.agent.md` |
| Task tracking | `.copilot-tracking/changes/` (create this directory when starting) |
