#!/usr/bin/env python3
"""
Music Library Metadata Architect
Processes music/video files (MP3, MP4, MKV, WebM) to ensure they are perfectly
tagged and named for professional DJ software (Rekordbox, Serato, Traktor).

Handles YouTube/social media rip filenames, extracts Artist/Title metadata,
writes ID3/Atom/Matroska tags, and renames files cleanly.
"""

import os
import re
import sys
import subprocess
from mutagen.mp4 import MP4
from mutagen.id3 import ID3, TIT2, TPE1

DIRECTORY = "new hits"

# ─── Known channel suffixes to strip ──────────────────────────────────────────
# These are YouTube channel names appended to filenames by rippers.
# Order matters: longer/more-specific patterns first to avoid partial matches.
KNOWN_CHANNEL_SUFFIXES = [
    # VEVO channels
    r'21SavageVEVO',
    r'clipseVEVO',
    r'LilWayneVEVO',
    r'LilBabyVEVO',
    r'GHerboVEVO',
    r'MasegoVEVO',
    r'NickiMinajAtVEVO',
    r'TravisScottVEVO',
    r'WaleVEVO',
    r'JuvenileVEVO',
    r'MetroBoominVEVO',
    r'NFVEVO',
    r'TIVEVO',
    r'LIVELOVEASAPVEVO',
    # Multi-word artist channels (longest first)
    r'YoungBoy Never Broke Again',
    r'Belly Gang Kushington',
    r'A Boogie Wit da Hoodie',
    r'Megan Thee Stallion',
    r'Hurricane Wisdom',
    r'Tyler, The Creator',
    r'Ty Dolla \$ign',
    r'French Montana',
    r'Lil Baby Official',
    r'Metro Boomin',
    r'Mellow Rackz',
    r'Ice Spice',
    r'Key Glock',
    r'Young Thug',
    r'Loe Shimmy',
    r'Central Cee',
    r'Don Toliver',
    r'Flippa T',
    r'Pooh Shiesty',
    r'Kevin Gates',
    r'Cardi B',
    r'J\. Cole',
    r'G Herbo',
    r'YFN Lucci',
    r'Doja Cat',
    r'LIL UZI VERT',
    r'kevingatesTV',
    r'BigXthaPlug',
    r'EsDeeKid',
    r'EminemMusic',
    r'H3adband',
    r'Monaleo',
    r'Harlem Fetty',
    r'Santan Dave',
    r'DaBaby',
    r'Gunna',
    r'Latto',
    r'Doechii',
    r'TKANDZ',
    r'RodWave',
    r'\$uicideboy\$',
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


def is_topic_pattern(name: str) -> bool:
    """Check if filename follows the YouTube 'Topic' pattern: Title-Artist - Topic"""
    return bool(re.search(r'\s-\sTopic$', name))


def parse_topic_filename(name: str) -> tuple[str, str]:
    """
    Parse 'Title-Artist - Topic' pattern.
    Examples:
        '4 Raws-EsDeeKid - Topic'                           -> ('EsDeeKid', '4 Raws')
        'Big Dawgs (Remix)-Hanumankind - Topic'              -> ('Hanumankind', 'Big Dawgs (Remix)')
        'DOG HOUSE-Drake - Topic'                            -> ('Drake', 'DOG HOUSE')
        'What You Is-YoungBoy Never Broke Again - Topic'     -> ('YoungBoy Never Broke Again', 'What You Is')
    """
    # Remove " - Topic" suffix
    stripped = re.sub(r'\s-\sTopic$', '', name).strip()

    # Known Topic artists (for multi-word artist names that contain hyphens etc.)
    known_topic_artists = [
        'YoungBoy Never Broke Again',
        'Drake',
        'Birdman',
        'Taffy',
        'Sexyy Red',
        'SUNSHINE',
        'Hanumankind',
        'EsDeeKid',
    ]

    # Try matching known artists at the end after a hyphen
    for artist in known_topic_artists:
        pattern = rf'^(.+)-{re.escape(artist)}$'
        match = re.match(pattern, stripped)
        if match:
            title = match.group(1).strip()
            return artist, title

    # Fallback: split on the LAST hyphen (no spaces around it)
    match = re.match(r'^(.+)-([^-]+)$', stripped)
    if match:
        title = match.group(1).strip()
        artist = match.group(2).strip()
        return artist, title

    return stripped, stripped


def strip_channel_suffix(name: str) -> str:
    """Remove the trailing YouTube channel identifier from the filename."""
    result = name

    # Try each known suffix pattern (most specific first)
    for suffix_pattern in KNOWN_CHANNEL_SUFFIXES:
        # Match "-ChannelName" at end (hyphen may or may not have spaces)
        pattern = r'\s*-\s*' + suffix_pattern + r'\s*$'
        new_result = re.sub(pattern, '', result)
        if new_result != result:
            return new_result.strip()

    # Generic VEVO fallback: -[Anything]VEVO
    new_result = re.sub(r'\s*-\s*\S*VEVO\s*$', '', result)
    if new_result != result:
        return new_result.strip()

    # Last resort: if there's an "Artist - Title" structure already,
    # try to strip a final "-ChannelName" segment (no spaces before hyphen)
    if ' - ' in result:
        match = re.match(r'^(.+ - .+?)\s*-\s*([A-Za-z0-9][A-Za-z0-9 ]*?)\s*$', result)
        if match:
            main_part = match.group(1).strip()
            potential_channel = match.group(2).strip()
            # Don't strip if it looks like meaningful content
            if not re.search(r'(?:feat|ft|remix|mix|prod|with)\b', potential_channel, re.IGNORECASE):
                return main_part

    return result.strip()


def parse_standard_filename(name: str) -> tuple[str, str]:
    """
    Parse 'Artist - Title (Descriptor)-ChannelName' pattern.
    Returns (artist, title).
    """
    cleaned = strip_channel_suffix(name)

    # Split on first " - " (with spaces on both sides)
    if ' - ' in cleaned:
        parts = cleaned.split(' - ', 1)
        artist = parts[0].strip()
        title = parts[1].strip()

        # Clean up stray " - " before bracket descriptors
        # e.g., "Chanel Boy - [Official Music Video]" -> "Chanel Boy [Official Music Video]"
        title = re.sub(r'\s*-\s*(\[)', r' \1', title)

        return artist, title

    return cleaned, cleaned


def normalize_title(title: str) -> str:
    """
    Clean up title field:
    - Normalize feat/ft./featuring variations to 'feat.'
    - Keep descriptors (Official Video), [Lyric Video], (Remix) etc.
    - Remove production credits
    - Strip extra whitespace
    """
    # Normalize feat/ft variations
    title = re.sub(r'\bFeat\b\.?', 'feat.', title)
    title = re.sub(r'\bfeat\b(?!\.)', 'feat.', title)
    title = re.sub(r'\bFt\b\.?', 'feat.', title)
    title = re.sub(r'\bft\b\.?', 'feat.', title)

    # Remove "Prod. By ..." production credits
    title = re.sub(r'\s*Prod\.?\s*By\s+[^()[\]]+$', '', title, flags=re.IGNORECASE)

    # Clean trailing spaces inside parentheses/brackets
    title = re.sub(r'\s+\)', ')', title)
    title = re.sub(r'\s+\]', ']', title)

    # Clean double spaces
    title = re.sub(r'\s{2,}', ' ', title).strip()

    return title


def normalize_artist(artist: str) -> str:
    """
    Clean up artist field:
    - Normalize "x" collaboration separator to "&"
    - Clean extra whitespace
    """
    # Replace standalone " x " with " & "
    # Careful: "BigXthaPlug" has X in the name - only match surrounded by spaces
    artist = re.sub(r'\s+x\s+', ' & ', artist)

    # Clean double spaces
    artist = re.sub(r'\s{2,}', ' ', artist).strip()

    return artist


def parse_filename(filename: str) -> tuple[str, str, str]:
    """
    Master parser: determine the pattern and extract (artist, title, extension).
    """
    name, ext = os.path.splitext(filename)

    # Check manual overrides first
    if name in MANUAL_OVERRIDES:
        override = MANUAL_OVERRIDES[name]
        return override['artist'], override['title'], ext

    # Check Topic pattern (YouTube auto-generated channels)
    if is_topic_pattern(name):
        artist, title = parse_topic_filename(name)
        artist = normalize_artist(artist)
        title = normalize_title(title)
        return artist, title, ext

    # Standard pattern: Artist - Title (Descriptor)-ChannelName
    artist, title = parse_standard_filename(name)
    artist = normalize_artist(artist)
    title = normalize_title(title)
    return artist, title, ext


# ─── Tagging functions ──────────────────────────────────────────────────────

def tag_mp4(filepath: str, artist: str, title: str) -> bool:
    """Write metadata tags to MP4/M4A/M4V files using mutagen."""
    try:
        video = MP4(filepath)
        video['\xa9nam'] = [title]   # Title
        video['\xa9ART'] = [artist]  # Artist
        video.save()
        return True
    except Exception as e:
        print(f"  [ERROR] MP4 tagging failed: {e}")
        return False


def tag_mp3(filepath: str, artist: str, title: str) -> bool:
    """Write ID3 tags to MP3 files using mutagen."""
    try:
        try:
            audio = ID3(filepath)
        except Exception:
            audio = ID3()
        audio.add(TIT2(encoding=3, text=title))
        audio.add(TPE1(encoding=3, text=artist))
        audio.save(filepath)
        return True
    except Exception as e:
        print(f"  [ERROR] MP3 tagging failed: {e}")
        return False


def tag_with_ffmpeg(filepath: str, artist: str, title: str) -> bool:
    """
    Write metadata to MKV/WebM/other formats using ffmpeg.
    Copies streams without re-encoding, only updates metadata.
    """
    base, ext = os.path.splitext(filepath)
    tmp_path = f"{base}.__tmp_tag__{ext}"

    try:
        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-i', filepath,
            '-c', 'copy',
            '-metadata', f'title={title}',
            '-metadata', f'artist={artist}',
            '-map', '0',
            tmp_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)

        if result.returncode != 0:
            print(f"  [ERROR] ffmpeg: {result.stderr.strip()[:200]}")
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            return False

        # Replace original with tagged version
        os.replace(tmp_path, filepath)
        return True

    except subprocess.TimeoutExpired:
        print(f"  [ERROR] ffmpeg timed out")
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False
    except Exception as e:
        print(f"  [ERROR] ffmpeg tagging failed: {e}")
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False


def write_tags(filepath: str, artist: str, title: str) -> bool:
    """Route to the correct tagging function based on file extension."""
    ext = os.path.splitext(filepath)[1].lower()

    if ext in ('.mp4', '.m4a', '.m4v'):
        return tag_mp4(filepath, artist, title)
    elif ext == '.mp3':
        return tag_mp3(filepath, artist, title)
    elif ext in ('.mkv', '.webm', '.avi', '.mov', '.flv'):
        return tag_with_ffmpeg(filepath, artist, title)
    else:
        print(f"  [WARN] Unknown format '{ext}', trying ffmpeg...")
        return tag_with_ffmpeg(filepath, artist, title)


def safe_filename(name: str) -> str:
    """Make a filename safe for the filesystem (macOS)."""
    # Replace / and : (illegal on macOS/Windows filesystems)
    name = name.replace('/', '-')
    name = name.replace(':', '-')
    # Keep $, &, ', etc. - valid on macOS and meaningful in music context
    return name


def process_file(filepath: str, dry_run: bool = False) -> dict:
    """
    Process a single file: parse filename -> write tags -> rename.
    Returns a dict with results.
    """
    filename = os.path.basename(filepath)
    directory = os.path.dirname(filepath)

    result = {
        'original': filename,
        'artist': None,
        'title': None,
        'tagged': False,
        'renamed': False,
        'new_name': None,
        'error': None,
    }

    # Parse filename
    artist, title, ext = parse_filename(filename)

    if not artist or not title:
        result['error'] = 'Could not parse artist/title'
        return result

    result['artist'] = artist
    result['title'] = title

    # Build clean filename
    new_filename = safe_filename(f"{artist} - {title}{ext}")
    result['new_name'] = new_filename

    if dry_run:
        return result

    # Write metadata tags
    tagged = write_tags(filepath, artist, title)
    result['tagged'] = tagged

    # Rename file
    if new_filename != filename:
        new_filepath = os.path.join(directory, new_filename)

        if os.path.exists(new_filepath) and os.path.abspath(new_filepath) != os.path.abspath(filepath):
            print(f"  [WARN] Target already exists: {new_filename}")
            result['error'] = 'Filename collision'
            return result

        try:
            os.rename(filepath, new_filepath)
            result['renamed'] = True
        except OSError as e:
            result['error'] = f'Rename failed: {e}'
    else:
        result['renamed'] = True  # Already has correct name

    return result


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Music Library Metadata Fixer for DJ Software')
    parser.add_argument('--dir', default=DIRECTORY, help=f'Directory to process (default: {DIRECTORY})')
    parser.add_argument('--dry-run', action='store_true', help='Preview changes without modifying files')
    args = parser.parse_args()

    target_dir = args.dir
    if not os.path.exists(target_dir):
        print(f"Directory '{target_dir}' not found.")
        sys.exit(1)

    # Collect media files
    media_exts = {'.mp3', '.mp4', '.m4a', '.m4v', '.mkv', '.webm', '.avi', '.mov', '.flv'}
    files = []
    for fname in sorted(os.listdir(target_dir)):
        if fname.startswith('.'):
            continue
        fpath = os.path.join(target_dir, fname)
        if os.path.isfile(fpath):
            _, ext = os.path.splitext(fname)
            if ext.lower() in media_exts:
                files.append(fpath)

    if not files:
        print("No media files found to process.")
        sys.exit(0)

    mode = "DRY RUN" if args.dry_run else "LIVE"
    print(f"\n{'=' * 72}")
    print(f"  Music Library Metadata Fixer  [{mode}]")
    print(f"  Processing {len(files)} files in '{target_dir}'")
    print(f"{'=' * 72}\n")

    results = []
    for i, fpath in enumerate(files, 1):
        fname = os.path.basename(fpath)
        print(f"[{i:02d}/{len(files)}] {fname}")

        r = process_file(fpath, dry_run=args.dry_run)
        results.append(r)

        print(f"  -> Artist: {r['artist']}")
        print(f"  -> Title:  {r['title']}")
        if r['new_name'] and r['new_name'] != fname:
            status = "would rename" if args.dry_run else "renamed"
            print(f"  -> {status}: {r['new_name']}")
        if r['tagged']:
            print(f"  -> Tagged: ✓")
        if r['error']:
            print(f"  -> Error: {r['error']}")
        print()

    # Summary
    tagged_count = sum(1 for r in results if r['tagged'])
    renamed_count = sum(1 for r in results if r['renamed'])
    error_count = sum(1 for r in results if r['error'])

    print(f"{'=' * 72}")
    print(f"  SUMMARY")
    print(f"  Total files:  {len(results)}")
    print(f"  Tagged:       {tagged_count}")
    print(f"  Renamed:      {renamed_count}")
    print(f"  Errors:       {error_count}")
    print(f"{'=' * 72}")

    if error_count > 0:
        print("\n  Files with errors:")
        for r in results:
            if r['error']:
                print(f"    • {r['original']}: {r['error']}")


if __name__ == "__main__":
    main()
