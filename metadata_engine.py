"""
metadata_engine.py — Core parsing, tagging, and renaming engine.

Provides all the logic for cleaning YouTube/social-media filenames,
writing ID3/Atom/Matroska metadata, and renaming files for DJ software.

Used by both the CLI (fix_metadata.py) and the GUI (app.py).
"""

import os
import re
import subprocess
from dataclasses import dataclass, field
from typing import Optional
from mutagen.mp4 import MP4
from mutagen.id3 import ID3, TIT2, TPE1


# ─── TagData ─────────────────────────────────────────────────────────────────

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


# ─── Supported media extensions ─────────────────────────────────────────────
MEDIA_EXTENSIONS = {'.mp3', '.mp4', '.m4a', '.m4v', '.mkv', '.webm', '.avi', '.mov', '.flv'}

# ─── Known channel suffixes to strip ────────────────────────────────────────
KNOWN_CHANNEL_SUFFIXES = [
    # VEVO channels
    r'21SavageVEVO', r'clipseVEVO', r'LilWayneVEVO', r'LilBabyVEVO',
    r'GHerboVEVO', r'MasegoVEVO', r'NickiMinajAtVEVO', r'TravisScottVEVO',
    r'WaleVEVO', r'JuvenileVEVO', r'MetroBoominVEVO', r'NFVEVO', r'TIVEVO',
    r'LIVELOVEASAPVEVO',
    # Multi-word artist channels (longest first)
    r'YoungBoy Never Broke Again', r'Belly Gang Kushington',
    r'A Boogie Wit da Hoodie', r'Megan Thee Stallion', r'Hurricane Wisdom',
    r'Tyler, The Creator', r'Ty Dolla \$ign', r'French Montana',
    r'Lil Baby Official', r'Metro Boomin', r'Mellow Rackz', r'Ice Spice',
    r'Key Glock', r'Young Thug', r'Loe Shimmy', r'Central Cee',
    r'Don Toliver', r'Flippa T', r'Pooh Shiesty', r'Kevin Gates',
    r'Cardi B', r'J\. Cole', r'G Herbo', r'YFN Lucci', r'Doja Cat',
    r'LIL UZI VERT', r'kevingatesTV', r'BigXthaPlug', r'EsDeeKid',
    r'EminemMusic', r'H3adband', r'Monaleo', r'Harlem Fetty',
    r'Santan Dave', r'DaBaby', r'Gunna', r'Latto', r'Doechii',
    r'TKANDZ', r'RodWave', r'\$uicideboy\$',
]

# ─── Manual overrides for edge-case filenames ───────────────────────────────
MANUAL_OVERRIDES = {
    'SUGAR ON MY TONGUE (Official Video)-Tyler, The Creator': {
        'artist': 'Tyler, The Creator',
        'title': 'SUGAR ON MY TONGUE (Official Video)',
    },
    'Young Thug "Again" feat Gucci Mane-Young Thug': {
        'artist': 'Young Thug',
        'title': 'Again (feat. Gucci Mane)',
    },
}

# Known Topic artists for disambiguation
KNOWN_TOPIC_ARTISTS = [
    'YoungBoy Never Broke Again', 'Drake', 'Birdman', 'Taffy',
    'Sexyy Red', 'SUNSHINE', 'Hanumankind', 'EsDeeKid',
]


# ─── Filename Parsing ───────────────────────────────────────────────────────

def is_topic_pattern(name: str) -> bool:
    return bool(re.search(r'\s-\sTopic$', name))


def parse_topic_filename(name: str) -> tuple[str, str]:
    stripped = re.sub(r'\s-\sTopic$', '', name).strip()
    for artist in KNOWN_TOPIC_ARTISTS:
        pattern = rf'^(.+)-{re.escape(artist)}$'
        m = re.match(pattern, stripped)
        if m:
            return artist, m.group(1).strip()
    m = re.match(r'^(.+)-([^-]+)$', stripped)
    if m:
        return m.group(2).strip(), m.group(1).strip()
    return stripped, stripped


def strip_channel_suffix(name: str) -> str:
    result = name
    for suffix_pattern in KNOWN_CHANNEL_SUFFIXES:
        pattern = r'\s*-\s*' + suffix_pattern + r'\s*$'
        new = re.sub(pattern, '', result)
        if new != result:
            return new.strip()
    new = re.sub(r'\s*-\s*\S*VEVO\s*$', '', result)
    if new != result:
        return new.strip()
    if ' - ' in result:
        m = re.match(r'^(.+ - .+?)\s*-\s*([A-Za-z0-9][A-Za-z0-9 ]*?)\s*$', result)
        if m:
            potential = m.group(2).strip()
            if not re.search(r'(?:feat|ft|remix|mix|prod|with)\b', potential, re.IGNORECASE):
                return m.group(1).strip()
    return result.strip()


def parse_standard_filename(name: str) -> tuple[str, str]:
    cleaned = strip_channel_suffix(name)
    if ' - ' in cleaned:
        parts = cleaned.split(' - ', 1)
        artist = parts[0].strip()
        title = parts[1].strip()
        title = re.sub(r'\s*-\s*(\[)', r' \1', title)
        return artist, title
    return cleaned, cleaned


def normalize_title(title: str) -> str:
    title = re.sub(r'\bFeat\b\.?', 'feat.', title)
    title = re.sub(r'\bfeat\b(?!\.)', 'feat.', title)
    title = re.sub(r'\bFt\b\.?', 'feat.', title)
    title = re.sub(r'\bft\b\.?', 'feat.', title)
    title = re.sub(r'\s*Prod\.?\s*By\s+[^()[\]]+$', '', title, flags=re.IGNORECASE)
    title = re.sub(r'\s+\)', ')', title)
    title = re.sub(r'\s+\]', ']', title)
    title = re.sub(r'\s{2,}', ' ', title).strip()
    return title


def normalize_artist(artist: str) -> str:
    artist = re.sub(r'\s+x\s+', ' & ', artist)
    artist = re.sub(r'\s{2,}', ' ', artist).strip()
    return artist


def parse_filename(filename: str) -> tuple[str, str, str]:
    """Master parser → (artist, title, extension)."""
    name, ext = os.path.splitext(filename)
    if name in MANUAL_OVERRIDES:
        o = MANUAL_OVERRIDES[name]
        return o['artist'], o['title'], ext
    if is_topic_pattern(name):
        a, t = parse_topic_filename(name)
        return normalize_artist(a), normalize_title(t), ext
    a, t = parse_standard_filename(name)
    return normalize_artist(a), normalize_title(t), ext


# ─── Tagging ────────────────────────────────────────────────────────────────

def tag_mp4(filepath: str, artist: str, title: str) -> tuple[bool, str]:
    try:
        video = MP4(filepath)
        video['\xa9nam'] = [title]
        video['\xa9ART'] = [artist]
        video.save()
        return True, ''
    except Exception as e:
        return False, f'MP4 tagging failed: {e}'


def tag_mp3(filepath: str, artist: str, title: str) -> tuple[bool, str]:
    try:
        try:
            audio = ID3(filepath)
        except Exception:
            audio = ID3()
        audio.add(TIT2(encoding=3, text=title))
        audio.add(TPE1(encoding=3, text=artist))
        audio.save(filepath)
        return True, ''
    except Exception as e:
        return False, f'MP3 tagging failed: {e}'


def tag_with_ffmpeg(filepath: str, artist: str, title: str) -> tuple[bool, str]:
    base, ext = os.path.splitext(filepath)
    tmp_path = f"{base}.__tmp_tag__{ext}"
    try:
        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-i', filepath, '-c', 'copy',
            '-metadata', f'title={title}',
            '-metadata', f'artist={artist}',
            '-map', '0', tmp_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if result.returncode != 0:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            return False, f'ffmpeg error: {result.stderr.strip()[:200]}'
        os.replace(tmp_path, filepath)
        return True, ''
    except subprocess.TimeoutExpired:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False, 'ffmpeg timed out'
    except Exception as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False, f'ffmpeg failed: {e}'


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


# ─── Read helpers ────────────────────────────────────────────────────────────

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


# ─── Write helpers ───────────────────────────────────────────────────────────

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


def write_tags(filepath: str, artist: str, title: str) -> tuple[bool, str]:
    """
    Backward-compatible shim. Builds a minimal TagData and calls write_tag_data.
    All existing callers continue to work without change.
    """
    return write_tag_data(filepath, TagData(artist=artist, title=title))


# ─── Utilities ──────────────────────────────────────────────────────────────

def safe_filename(name: str) -> str:
    name = name.replace('/', '-')
    name = name.replace(':', '-')
    return name


def scan_directory(directory: str) -> list[str]:
    """Return sorted list of media file paths in directory."""
    files = []
    for fname in sorted(os.listdir(directory)):
        if fname.startswith('.'):
            continue
        fpath = os.path.join(directory, fname)
        if os.path.isfile(fpath):
            _, ext = os.path.splitext(fname)
            if ext.lower() in MEDIA_EXTENSIONS:
                files.append(fpath)
    return files


def preview_file(filepath: str) -> dict:
    """Parse a file and return preview info (no modifications)."""
    filename = os.path.basename(filepath)
    artist, title, ext = parse_filename(filename)
    new_name = safe_filename(f"{artist} - {title}{ext}") if artist and title else filename
    return {
        'filepath': filepath,
        'original': filename,
        'artist': artist or '',
        'title': title or '',
        'ext': ext,
        'new_name': new_name,
        'needs_rename': new_name != filename,
    }


def process_file(filepath: str, artist: str, title: str) -> dict:
    """
    Tag and rename a single file using the given artist/title.
    Returns dict with 'tagged', 'renamed', 'new_name', 'error'.
    """
    filename = os.path.basename(filepath)
    directory = os.path.dirname(filepath)
    ext = os.path.splitext(filepath)[1]
    result = {
        'original': filename,
        'artist': artist,
        'title': title,
        'tagged': False,
        'renamed': False,
        'new_name': None,
        'error': None,
    }

    if not artist or not title:
        result['error'] = 'Missing artist or title'
        return result

    # Write tags
    td = TagData(artist=artist, title=title)
    errors = validate_tag_data(td)
    if errors:
        result['error'] = '; '.join(errors)
        return result
    ok, err = write_tag_data(filepath, td)
    result['tagged'] = ok
    if err:
        result['error'] = err

    # Rename
    new_filename = safe_filename(f"{artist} - {title}{ext}")
    result['new_name'] = new_filename
    if new_filename != filename:
        new_filepath = os.path.join(directory, new_filename)
        if os.path.exists(new_filepath) and os.path.abspath(new_filepath) != os.path.abspath(filepath):
            result['error'] = 'Filename collision'
            return result
        try:
            os.rename(filepath, new_filepath)
            result['renamed'] = True
        except OSError as e:
            result['error'] = f'Rename failed: {e}'
    else:
        result['renamed'] = True

    return result
