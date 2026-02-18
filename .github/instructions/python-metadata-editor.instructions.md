---
description: 'Python instructions for DJ Metadata Fixer engine and GUI updates.'
applyTo: '**/*.py'
---

# Python Metadata Editor Instructions

## Architecture
- Keep parsing/tagging/renaming logic in `metadata_engine.py`.
- Keep GUI and interaction behavior in `app.py`.
- Maintain compatibility wrappers when changing interfaces.

## Implementation Requirements
- Add fields and mappings format-by-format (MP3, MP4/M4A, MKV/WebM).
- Validate user-entered metadata before writes.
- Return structured error details instead of raising unhandled exceptions.
- Avoid any destructive operation without collision or existence checks.

## Tagging Policy
- MP3: use explicit ID3 frame mapping.
- MP4/M4A: use atom mapping and freeform keys only when required.
- MKV/WebM: use ffmpeg metadata best-effort, store unsupported fields in app state.

## Code Style
- Use clear function names and typed signatures where practical.
- Keep functions small and testable.
- Avoid one-letter variable names.

## Validation
- When modifying tagging behavior, verify at least one file per major format.
- Preserve existing artist/title processing behavior unless intentionally changed.
