---
goal: VirtualDJ-Style Advanced Tag Editor for DJ Metadata Fixer
version: 1.0
date_created: 2026-02-18
last_updated: 2026-02-18
owner: DJ Metadata Fixer Project
status: 'Planned'
tags: [feature, architecture, ux, metadata]
---

# Introduction

![Status: Planned](https://img.shields.io/badge/status-Planned-blue)

Extend the DJ Metadata Fixer application with a VirtualDJ-inspired advanced tag editor that writes
a comprehensive set of metadata fields across MP3, MP4/M4A, MKV/WebM, and other containers.
The current app only persists `artist` and `title`. This plan adds a full `TagData` model,
per-format write mapping, an advanced editor dialog, and local app-state storage for DJ-specific
fields that have no file-level equivalent.

The existing quick-edit table (artist/title inline) is preserved unchanged. Advanced editing is
accessed per-row via a new "Advanced" button.

---

## 1. Requirements & Constraints

- **REQ-001**: Support writing the following portable fields to file: `artist`, `title`, `album`, `genre`, `year`, `track`, `comment`, `composer`, `grouping`, `bpm`, `key`
- **REQ-002**: Support writing extended fields (`remix`, `remixer`, `label`, `rating`) on a best-effort per-format basis, with no failure if unsupported
- **REQ-003**: Persist DJ app-only fields (`color`, `gain`, `play_count`, `first_seen`, `first_play`, `last_play`, `user1`, `user2`) in a local SQLite database
- **REQ-004**: `read_tags(filepath)` must populate `TagData` from existing file metadata
- **REQ-005**: `write_tag_data(filepath, tag_data)` must apply per-format field mapping for MP3 (ID3), MP4 (atoms), and MKV/WebM (ffmpeg)
- **REQ-006**: Existing `write_tags(filepath, artist, title)` function must remain callable without change (backward compatibility)
- **REQ-007**: Advanced Tag Editor dialog must present fields in VirtualDJ-inspired grouped sections: Basic, Details, DJ, Usage, Notes
- **REQ-008**: Processing workflow must build `TagData`, validate it, write file tags, persist app-only fields, then rename — in that order
- **SEC-001**: ffmpeg temp-file replacement must use atomic `os.replace()` — already in place; preserve this pattern for new write paths
- **SEC-002**: File path inputs to all tag functions must be validated as within expected directory scope before write operations
- **CON-001**: Python ≥ 3.13, `mutagen ≥ 1.47.0`, `customtkinter ≥ 5.2.2` — no new heavyweight dependencies for Phase A/B
- **CON-002**: SQLite is in the stdlib; no extra dependency needed for app-state storage
- **CON-003**: Never re-encode audio/video — use `-c copy` for ffmpeg and avoid lossy operations
- **GUD-001**: Unsupported fields for a given format must fail silently with a logged warning, not hard-crash processing
- **GUD-002**: All `TagData` field writes are optional except `artist` and `title` which must be non-empty strings

---

## 2. Implementation Steps

### Phase A — Core Engine Expansion (`metadata_engine.py`)

- **GOAL-A**: Introduce `TagData` model, `read_tags`, `write_tag_data`, and `validate_tag_data` into `metadata_engine.py`. Keep `write_tags` as a backward-compatible shim. No UI changes.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-A01 | Add `TagData` dataclass to `metadata_engine.py` with all portable, extended, and app-only fields (all optional except `artist`/`title`) | | |
| TASK-A02 | Implement `validate_tag_data(tag_data) -> list[str]` with rules: year 4-digit or empty, track int or `n/total`, bpm positive float or empty, rating 0–5, key canonical string | | |
| TASK-A03 | Implement `read_tags(filepath) -> TagData` — MP3 branch reads TIT2/TPE1/TALB/TCON/TDRC/TRCK/COMM/TCOM/TIT1/TBPM/TKEY/TXXX; MP4 branch reads ©nam/©ART/©alb/©gen/©day/trkn/©cmt/©wrt/©grp/tmpo/----; ffmpeg branch uses `ffprobe -show_entries format_tags` | | |
| TASK-A04 | Implement `_write_mp3_tags(audio: ID3, tag_data: TagData)` — maps all portable + extended fields using ID3 frames (TXXX for remixer/remix/label/rating) | | |
| TASK-A05 | Implement `_write_mp4_tags(video: MP4, tag_data: TagData)` — maps all portable + extended fields using atoms (freeform `----:com.apple.iTunes:*` for extended) | | |
| TASK-A06 | Implement `_write_ffmpeg_tags(filepath, tag_data: TagData) -> tuple[bool, str]` — maps portable fields via `-metadata` flags; uses existing atomic `os.replace()` pattern | | |
| TASK-A07 | Implement `write_tag_data(filepath, tag_data: TagData) -> tuple[bool, str]` — dispatches to the correct write function per extension | | |
| TASK-A08 | Update `write_tags(filepath, artist, title)` to internally build a minimal `TagData` and call `write_tag_data` (backward-compat shim) | | |
| TASK-A09 | Update `process_file(filepath, artist, title)` to construct a `TagData`, call `validate_tag_data`, then call `write_tag_data` instead of `write_tags` | | |
| TASK-A10 | Add imports: `from dataclasses import dataclass, field` and `from typing import Optional` at top of `metadata_engine.py` | | |

### Phase B — Advanced Tag Editor Dialog (`app.py`)

- **GOAL-B**: Build `AdvancedTagDialog` as a tabbed CTkToplevel with five sections. Bind to `TagData`. Launch from a new "Advanced" button on each row in the table.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-B01 | Extend `FileRow` to hold a `TagData` instance and a `has_advanced_tags: bool` property; populate from `read_tags` at load time | | |
| TASK-B02 | Create `AdvancedTagDialog(ctk.CTkToplevel)` class with CTkTabview tabs: Basic, Details, DJ, Usage, Notes | | |
| TASK-B03 | **Basic tab**: fields `artist`, `title`, `remix`, `album` — bound to StringVar | | |
| TASK-B04 | **Details tab**: fields `remixer`, `composer`, `label`, `genre`, `year`, `track`, `grouping` | | |
| TASK-B05 | **DJ tab**: fields `bpm`, `key`, `gain`, `rating`, `color` (color as hex string entry with colour swatch) | | |
| TASK-B06 | **Usage tab** (read-mostly): fields `play_count`, `first_seen`, `first_play`, `last_play` | | |
| TASK-B07 | **Notes tab**: fields `comment`, `user1`, `user2` — multiline CTkTextbox for `comment` | | |
| TASK-B08 | Add "Save to Row", "Reset from File", "Preview Filename" action buttons with correct callbacks | | |
| TASK-B09 | Inline validation feedback: red border + tooltip on invalid fields using `validate_tag_data` on-change | | |
| TASK-B10 | Add "Advanced" icon button to each row in `_render_table`; update `EditDialog` to open `AdvancedTagDialog` or replace it | | |
| TASK-B11 | Add visual indicator (dot/badge on row) when `has_advanced_tags` is True | | |

### Phase C — App-State Persistence (`app_state.py`)

- **GOAL-C**: Create `app_state.py` module with SQLite-backed storage for app-only fields. Transparent load/save calls integrated into file-load and process workflows.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-C01 | Create `app_state.py` with `AppStateDB` class backed by `~/.dj_metadata_fixer/app_state.sqlite` | | |
| TASK-C02 | Schema: table `file_state` with columns `path_hash TEXT PRIMARY KEY, filepath TEXT, color TEXT, gain REAL, play_count INT, first_seen TEXT, first_play TEXT, last_play TEXT, user1 TEXT, user2 TEXT, updated_at TEXT` | | |
| TASK-C03 | Implement `AppStateDB.load(filepath) -> dict` — returns app-only fields dict or empty dict | | |
| TASK-C04 | Implement `AppStateDB.save(filepath, fields: dict)` — upserts by `path_hash` | | |
| TASK-C05 | Integrate `AppStateDB.load` into `FileRow.__init__` to populate app-only fields on row creation | | |
| TASK-C06 | Integrate `AppStateDB.save` into `App._process_all` after successful tag write | | |
| TASK-C07 | Add "Unsupported field" warning label in `AdvancedTagDialog` for fields that cannot round-trip through the current file format | | |

### Phase D — Quality & Polish

- **GOAL-D**: Tests, regression pass, UX tuning, documentation update.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-D01 | Create `tests/test_metadata_engine.py`: unit tests for `validate_tag_data`, `read_tags`, `write_tag_data` using fixture files for MP3/MP4/MKV | | |
| TASK-D02 | Create `tests/test_app_state.py`: unit tests for `AppStateDB.load`, `AppStateDB.save`, hash collision handling | | |
| TASK-D03 | Create `tests/fixtures/` with minimal sample MP3, MP4, and MKV files | | |
| TASK-D04 | Run full integration pass: load folder → open advanced dialog → edit all tabs → Process All → verify tags via `mutagen` / `ffprobe` | | |
| TASK-D05 | Update `README.md` with new Advanced Tag Editor section and field format support matrix | | |
| TASK-D06 | Performance check: ensure `read_tags` on large folders does not block the main thread (run in background thread or cache results) | | |

---

## 3. Alternatives

- **ALT-001**: Use JSON sidecar file instead of SQLite for app-only fields — rejected; SQLite provides atomic writes, proper querying, and handles concurrent access more safely
- **ALT-002**: Replace `EditDialog` entirely with `AdvancedTagDialog` — rejected; current `EditDialog` is fast and familiar for the quick-edit use case; both coexist
- **ALT-003**: Use `eyed3` instead of `mutagen` for MP3 — rejected; `mutagen` is already a dependency and supports all required ID3 frames including TXXX
- **ALT-004**: Fetch key/BPM from external APIs (Beatport, Tunebat) — deferred to a later phase; out of scope for manual editing focus

---

## 4. Dependencies

- **DEP-001**: `mutagen ≥ 1.47.0` — already declared in `pyproject.toml`; covers `mutagen.id3`, `mutagen.mp4`
- **DEP-002**: `customtkinter ≥ 5.2.2` — already declared; CTkTabview, CTkTextbox used in Phase B
- **DEP-003**: `sqlite3` — stdlib, no new dependency
- **DEP-004**: `ffmpeg` + `ffprobe` — system binary; already used for MKV/WebM tagging in `tag_with_ffmpeg`
- **DEP-005**: `dataclasses` — stdlib (Python 3.7+), no new dependency

---

## 5. Files Affected

- **FILE-001**: `metadata_engine.py` — add `TagData`, `validate_tag_data`, `read_tags`, `_write_mp3_tags`, `_write_mp4_tags`, `_write_ffmpeg_tags`, `write_tag_data`; update `write_tags`, `process_file`
- **FILE-002**: `app.py` — extend `FileRow`; add `AdvancedTagDialog`; update `_render_table`, `_process_all`, `EditDialog`
- **FILE-003**: `app_state.py` — new file; `AppStateDB` class with SQLite backend
- **FILE-004**: `tests/test_metadata_engine.py` — new file; unit tests for engine functions
- **FILE-005**: `tests/test_app_state.py` — new file; unit tests for AppStateDB
- **FILE-006**: `tests/fixtures/` — new directory; minimal sample audio/video fixture files
- **FILE-007**: `README.md` — update with new feature documentation
- **FILE-008**: `pyproject.toml` — add `pytest` and `pytest-cov` as dev dependencies for Phase D

---

## 6. Testing

- **TEST-001**: `validate_tag_data` — test valid data passes; test invalid year/track/bpm/rating each return correct error string
- **TEST-002**: `read_tags` MP3 — create ID3-tagged fixture; assert all mapped fields read correctly into `TagData`
- **TEST-003**: `read_tags` MP4 — create atom-tagged fixture; assert all mapped fields read correctly
- **TEST-004**: `read_tags` on file with no existing tags — assert returns `TagData` with empty optional fields, no exception
- **TEST-005**: `write_tag_data` MP3 round-trip — write `TagData` to fixture, re-read with mutagen, assert all fields persisted
- **TEST-006**: `write_tag_data` MP4 round-trip — same for MP4
- **TEST-007**: `write_tags` backward-compat shim — call `write_tags(path, "Artist", "Title")`, assert file tagged correctly
- **TEST-008**: `AppStateDB.save` + `AppStateDB.load` — assert app-only fields round-trip via SQLite
- **TEST-009**: `AppStateDB` path collision — two different paths with same filename in different dirs remain distinct
- **TEST-010**: Full integration — load → advanced edit → process → verify tags + rename

---

## 7. Risks & Assumptions

- **RISK-001**: `ffprobe` not installed or not on PATH — `read_tags` for MKV/WebM will fail; mitigation: catch `FileNotFoundError`, return `TagData` with empty fields and log warning
- **RISK-002**: Some MP4 files use non-standard atom structures that `mutagen.mp4` may not handle — mitigation: wrap all MP4 reads/writes in try/except, fall back to ffmpeg
- **RISK-003**: Windows path separator handling in `path_hash` for `AppStateDB` — mitigation: normalise using `os.path.normcase(os.path.abspath(filepath))` before hashing
- **RISK-004**: `CTkTabview` available only in `customtkinter ≥ 5.2.0` — constraint already met per `pyproject.toml`
- **ASSUMPTION-001**: `ffprobe` is co-installed with `ffmpeg` on all target machines
- **ASSUMPTION-002**: The app runs as a single-process, single-user desktop app; no concurrent write conflicts with SQLite
- **ASSUMPTION-003**: All files remain at their original paths between load and process; in-memory row state is authoritative

---

## 8. Related Specifications / Further Reading

- [Mutagen ID3 frame reference](https://mutagen.readthedocs.io/en/latest/api/id3_frames.html)
- [Mutagen MP4 atom reference](https://mutagen.readthedocs.io/en/latest/api/mp4.html)
- [VirtualDJ Tag Editor field list](https://www.virtualdj.com/manuals/virtualdj/interface/browser/tageditor.html)
- [ffprobe metadata output format](https://ffmpeg.org/ffprobe.html)
- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) — narrative overview (superseded by this structured plan)
