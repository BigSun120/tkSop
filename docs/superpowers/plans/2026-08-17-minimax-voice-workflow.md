# MiniMax Voice Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a secure local-first MiniMax voice clone and reusable TTS workflow in the backend.

**Architecture:** Keep MiniMax HTTP in `MiniMaxClient`, local files and `VoiceProfile` persistence in `VoiceService`, and request/error mapping in `api.voices`. Profiles are global (`project_id=NULL`); synthesis optionally targets a project audio directory.

**Tech Stack:** FastAPI, Pydantic Settings, SQLite storage, httpx, pytest with mocked HTTP.

---

### Task 1: Configuration and adapter contract

**Files:**
- Create: `backend/app/providers/__init__.py`
- Create: `backend/app/providers/minimax.py`
- Modify: `backend/app/config.py`
- Modify: `backend/pyproject.toml`

- [ ] Add `TKSOP_MINIMAX_API_KEY`, base URL, model, timeout, and voice max-byte settings to `Settings`, keeping secrets environment-backed.
- [ ] Add `httpx>=0.27,<1.0` to runtime dependencies.
- [ ] Implement `MiniMaxClient` with `upload_clone_audio(Path)`, `clone_voice(file_id)`, and `synthesize(text, voice_id, model=None)`; send `Authorization: Bearer` and parse `base_resp`.
- [ ] Raise safe typed provider errors for transport/HTTP/API/missing-field/invalid-hex failures without including the key or local path.
- [ ] Add adapter tests with `httpx.MockTransport` for endpoint payloads and all error classes; run the focused tests.

### Task 2: Local voice persistence and TTS service

**Files:**
- Create: `backend/app/services/voices.py`
- Modify: `backend/app/services/storage.py` only if a focused list helper is required.

- [ ] Validate `mp3`, `m4a`, and `wav`, stream/copy the original into `workspace/voices/` under an exclusive safe filename, and enforce the configured size limit.
- [ ] Clone through the adapter and persist a global `VoiceProfile` with `provider`, `model`, `file_id`, `original_path`, and clone metadata; never persist credentials.
- [ ] List global profiles and synthesize from saved `voice_id` without calling upload; save decoded audio to validated project `audio/` or workspace `audio/` and return a workspace-relative path.
- [ ] Add service tests for local preservation, repeat TTS upload count, file-size/extension validation, and output boundary rejection.

### Task 3: Voice API and application registration

**Files:**
- Create: `backend/app/api/voices.py`
- Modify: `backend/app/schemas.py`
- Modify: `backend/app/main.py`

- [ ] Add `POST /api/voices/clone`, `GET /api/voices`, and `POST /api/voices/{profile_id}/synthesize` with response models that contain no key or absolute local path.
- [ ] Validate official-style `voice_id` input and return clear 4xx/5xx errors for invalid input, missing profile, missing key, and provider failures.
- [ ] Register the router and dependency override points used by tests.
- [ ] Add API tests for clone/list/TTS, API-key redaction, and missing configuration.

### Task 4: Full verification and commit

**Files:**
- Test files created in Tasks 1–3.

- [ ] Run `pytest` from `backend` and require success.
- [ ] Run `git diff --check` and inspect that no frontend files changed.
- [ ] Commit the intended backend/docs changes with `git commit -m "feat: add minimax voice workflow"`.
- [ ] Report the resulting commit SHA.
