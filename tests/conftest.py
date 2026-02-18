"""
conftest.py — pytest configuration and shared fixtures for DJ Metadata Fixer tests.
"""
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

# Ensure the project root is on the path so `import metadata_engine` works
# whether tests are run from the project root or the tests/ directory.
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


# ─── helpers ─────────────────────────────────────────────────────────────────

def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _ffprobe_available() -> bool:
    return shutil.which("ffprobe") is not None


def make_minimal_mp3(path: str) -> None:
    """Create a file with a valid ID3 header (no audio frames — sufficient for tag I/O)."""
    from mutagen.id3 import ID3
    audio = ID3()
    audio.save(path)


def make_minimal_mp4(path: str) -> None:
    """Create a 0.1-second silent AAC MP4 via ffmpeg."""
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", "0.1", "-c:a", "aac", path,
    ]
    subprocess.run(cmd, check=True, timeout=30)


def make_minimal_mkv(path: str) -> None:
    """Create a 0.1-second silent Opus MKV via ffmpeg."""
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", "0.1", "-c:a", "libopus", path,
    ]
    subprocess.run(cmd, check=True, timeout=30)


# ─── fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture()
def tmp_dir():
    """Provide a clean temporary directory, removed after the test."""
    d = tempfile.mkdtemp(prefix="dj_test_")
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture()
def minimal_mp3(tmp_dir):
    """A minimal MP3 file path (ID3 header only, no audio frames)."""
    path = os.path.join(tmp_dir, "test_artist - test_title.mp3")
    make_minimal_mp3(path)
    return path


@pytest.fixture()
def minimal_mp4(tmp_dir):
    """A minimal MP4 file path (0.1 s silent AAC)."""
    pytest.importorskip("shutil")
    if not _ffmpeg_available():
        pytest.skip("ffmpeg not available")
    path = os.path.join(tmp_dir, "test_artist - test_title.mp4")
    make_minimal_mp4(path)
    return path


@pytest.fixture()
def minimal_mkv(tmp_dir):
    """A minimal MKV file path (0.1 s silent Opus)."""
    if not _ffmpeg_available():
        pytest.skip("ffmpeg not available")
    path = os.path.join(tmp_dir, "test_artist - test_title.mkv")
    make_minimal_mkv(path)
    return path
