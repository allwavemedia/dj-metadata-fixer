---
goal: VirtualDJ-Style Advanced Tag Editor for DJ Metadata Fixer
version: 1.0
date_created: 2026-02-18
last_updated: 2026-02-18
status: 'Planned'
tags: [feature, architecture, ux, metadata]
---

# DJ Metadata Fixer — Implementation Plan

![Status: Planned](https://img.shields.io/badge/status-Planned-blue)

> **Canonical machine-readable plan**: [plan/feature-tag-editor-1.md](plan/feature-tag-editor-1.md)
> Full structured plan with task tables, requirements, file inventory, and risk register is in `plan/feature-tag-editor-1.md`.
> Session handoff for new chat sessions: [plan/SESSION_HANDOFF.md](plan/SESSION_HANDOFF.md)

---

## Objective

Build a VirtualDJ-inspired manual tag editor for imported media files while preserving current workflow speed (bulk load + quick artist/title edits).

Primary goal:
- Add advanced per-file tag editing with reliable write support across MP3, MP4/M4A, MKV/WebM.

Secondary goal:
- Persist non-portable DJ fields (play history/state) in app storage so users can still edit and view them.

---

## 2) Scope and Principles

### In Scope (Phase 1–2)
- Advanced editor UI for key metadata fields.
- Read existing tags into editor.
- Write mapped tags back to file formats.
- Preserve filename preview and rename behavior.
- Add field validation and graceful fallback for unsupported fields.

### Out of Scope (Initial)
- External lookup APIs (Discogs/MusicBrainz auto-fill).
- Full parity with all VirtualDJ internal database behavior.
- Waveform/key analysis engine.

### Design Principles
- Keep current "quick edit" table unchanged for speed.
- Open "Advanced Tag Editor" from row edit button.
- Never fail whole processing because one optional field is unsupported.
- Clearly show "file-tag" vs "app-only" fields.

---

## 3) Target Field Model

## 3.1 Portable File-Tag Fields (write to file)
- artist
- title
- album
- genre
- year (or date)
- track
- comment
- composer
- grouping
- bpm
- key

## 3.2 Extended / Partial Fields (best-effort)
- remix
- remixer
- label
- rating

## 3.3 App-Only Fields (local DB/sidecar)
- color
- gain
- play_count
- first_seen
- first_play
- last_play
- user1
- user2

---

## 4) Format Mapping Strategy

## 4.1 MP3 (ID3 via mutagen.id3)
- title -> TIT2
- artist -> TPE1
- album -> TALB
- genre -> TCON
- year/date -> TDRC
- track -> TRCK
- comment -> COMM
- composer -> TCOM
- grouping -> TIT1
- bpm -> TBPM
- key -> TKEY
- remixer/remix/label/rating -> TXXX custom frames (namespaced)

## 4.2 MP4/M4A (mutagen.mp4)
- title -> ©nam
- artist -> ©ART
- album -> ©alb
- genre -> ©gen
- year/date -> ©day
- track -> trkn
- comment -> ©cmt
- composer -> ©wrt
- grouping -> ©grp
- bpm -> tmpo
- key/remixer/remix/label/rating -> ----:com.apple.iTunes:* (freeform)

## 4.3 MKV/WebM/Video Containers (ffmpeg metadata)
- Use -metadata key=value for common fields:
  - title, artist, album, genre, date/year, track, comment, composer
- Additional fields written best-effort where supported.
- Unsupported fields stored in app DB.

---

## 5) Data Architecture Changes

## 5.1 New Core Model
Add `TagData` structure in `metadata_engine.py`:
- Required: artist, title
- Optional: album, genre, year, track, comment, composer, grouping, bpm, key, remix, remixer, label, rating
- App-only: color, gain, play_count, first_seen, first_play, last_play, user1, user2

## 5.2 New Engine Functions
- `read_tags(filepath) -> TagData`
- `write_tag_data(filepath, tag_data) -> (ok, err)`
- `validate_tag_data(tag_data) -> list[str]`

Keep existing `write_tags(filepath, artist, title)` as compatibility wrapper.

## 5.3 App Storage for App-Only Fields
Create lightweight local storage:
- `dj_metadata_fixer/app_state.sqlite` (preferred) OR `app_state.json`
- Key by normalized path + optional file fingerprint
- Save/load app-only fields transparently when file is loaded.

---

## 6) UI/UX Plan

## 6.1 Table (Current)
- Keep quick inline Artist/Title editing.
- Add icon/state hint when advanced metadata exists.

## 6.2 Advanced Tag Editor Dialog
Sections:
1. Basic: Artist, Title, Remix, Album
2. Details: Remixer, Composer, Label, Genre, Year, Track, Grouping
3. DJ: BPM, Key, Gain, Rating, Color
4. Usage: PlayCount, FirstSeen, FirstPlay, LastPlay
5. Notes: Comment, User1, User2

Actions:
- Save to row (does not write file yet)
- Write now (optional per-row)
- Reset from file tags
- Preview filename result

---

## 7) Validation Rules
- Year: 4-digit preferred, allow empty.
- Track: integer or `n/total`.
- BPM: positive float.
- Rating: 0–5.
- Key: normalize to canonical forms (e.g., Camelot or musical key modes).
- Reject invalid values with inline field error; do not crash processing.

---

## 8) Processing Workflow Changes

Current processing:
- writes artist/title tags
- renames file

New processing:
1. Build `TagData` from row state.
2. Validate fields.
3. Write file tags (portable + best-effort extended).
4. Persist app-only fields locally.
5. Rename file from artist/title (existing behavior).
6. Update in-memory loaded path/indexes.

---

## 9) Test Plan

## 9.1 Unit Tests (Engine)
- Parse/read/write per format using sample fixtures.
- Mapping correctness for MP3/MP4.
- Validation edge cases.

## 9.2 Integration Tests (Workflow)
- Load file -> edit advanced fields -> process -> verify tags via mutagen/ffprobe.
- Verify rename + metadata persistence.

## 9.3 Manual QA
- Mixed folder with mp3/mp4/mkv/webm.
- Unsupported field behavior clarity.
- Collision and rollback handling.

---

## 10) Phased Delivery

| Phase | Scope | Primary File | Tasks | Status |
|-------|-------|--------------|-------|--------|
| **A — Foundation** | `TagData` model, `read_tags`, `write_tag_data`, `validate_tag_data`, backward-compat shim | `metadata_engine.py` | TASK-A01 → A10 | ⬜ Not started |
| **B — Advanced Dialog** | `AdvancedTagDialog` (5-tab CTkTabview UI), extend `FileRow`, row indicator badge | `app.py` | TASK-B01 → B11 | ⬜ Not started |
| **C — Persistence** | `AppStateDB` (SQLite), app-only field load/save integrated into file-load + process | `app_state.py`, `app.py` | TASK-C01 → C07 | ⬜ Not started |
| **D — Quality** | Pytest unit tests, fixture files, README update, perf check | `tests/`, `README.md` | TASK-D01 → D06 | ⬜ Not started |

For full task breakdown with acceptance criteria → [plan/feature-tag-editor-1.md](plan/feature-tag-editor-1.md)

---

## 11) Immediate Next Step — Phase A

Implement in `metadata_engine.py` only (zero UI changes):

1. Add `from dataclasses import dataclass, field` and `from typing import Optional`
2. Add `TagData` dataclass (artist + title required; all others `Optional[str] = None`)
3. Add `validate_tag_data(tag_data) -> list[str]`
4. Add `read_tags(filepath) -> TagData` with MP3/MP4/ffprobe branches
5. Add `_write_mp3_tags`, `_write_mp4_tags`, `_write_ffmpeg_tags` helpers
6. Add `write_tag_data(filepath, tag_data) -> tuple[bool, str]` dispatcher
7. Update `write_tags(filepath, artist, title)` → shim that calls `write_tag_data`
8. Update `process_file` to use `TagData` + `write_tag_data`

**Backward compatibility test**: existing `write_tags("file.mp3", "Artist", "Title")` call must continue to work unchanged.
