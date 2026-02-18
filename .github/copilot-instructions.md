# DJ Metadata Fixer - Always-On Copilot Instructions

## Mission
- Prioritize safe, deterministic metadata processing for audio/video files.
- Preserve user media quality and never re-encode unless explicitly requested.

## Project Rules
- Keep core metadata logic in `metadata_engine.py` and UI behavior in `app.py`.
- Prefer minimal, focused edits over broad refactors.
- Do not introduce dependencies unless they are required for metadata correctness or reliability.

## Metadata Safety
- For MP4/M4A: use Mutagen atoms where supported.
- For MP3: use ID3 frames via Mutagen.
- For MKV/WebM/video: use ffmpeg stream-copy metadata writes; do not transcode.
- Always guard against filename collisions before rename operations.
- Keep artist/title parsing behavior backward-compatible unless a bug fix requires change.

## UX Standards
- Keep manual editing flow fast: quick inline edits + deeper advanced edit only when needed.
- Surface errors clearly per-file and continue processing other files.

## Quality Checks
- Prefer targeted validation for changed paths.
- Do not modify unrelated files.
- Keep code style consistent with existing project conventions.
