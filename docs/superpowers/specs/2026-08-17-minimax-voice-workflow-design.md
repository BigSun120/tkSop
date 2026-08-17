# MiniMax Voice Workflow Design

## Goal

Add a backend-only, local-first MiniMax voice-cloning and TTS workflow. Voice profiles are workspace-global; their original audio remains local, while generated audio can be stored in a selected project's `audio/` directory or the workspace `audio/` directory.

## Architecture

`app.providers.minimax.MiniMaxClient` owns the official MiniMax HTTP contract and returns typed results without exposing credentials or local paths. `app.services.voices.VoiceService` owns safe file persistence, `VoiceProfile` storage, and output path selection. `app.api.voices` owns multipart/form validation, dependency wiring, and safe HTTP error mapping.

The adapter uses `POST /v1/files/upload` with `purpose=voice_clone`, `POST /v1/voice_clone`, and `POST /v1/t2a_v2`. TTS reads the saved profile `voice_id` directly; it never re-uploads the original clone file. MiniMax `base_resp` failures and malformed hex audio are mapped to safe application errors.

## Data flow and safety

1. Clone upload is streamed to `workspace/voices/` after extension and byte-limit checks.
2. The adapter uploads that local file, clones it, and the service creates a global `VoiceProfile(project_id=None)` whose `settings` contains provider/model/file ID and a workspace-relative original path, but never an API key.
3. TTS loads the profile, calls `/v1/t2a_v2` with its `voice_id`, decodes `data.audio` from hex, and writes the bytes under a validated workspace-relative `audio/` path.
4. Responses contain profile metadata and relative output paths only. All configured credentials remain environment-backed.

## Testing

Tests use `httpx.MockTransport`/mocked clients and never contact MiniMax. They cover adapter payloads and error mapping, local original-file persistence, no duplicate upload during repeated TTS, malformed `base_resp` and hex, API-key redaction, and output path boundaries.
