# Reversible Editor Panel Design

**Date:** 2026-08-17

## Goal

Add a frontend-only, reversible single-track video editor panel for task 4. The panel uses the existing editor API to display segments and playhead time, split at the playhead, delete the selected segment, and restore the default decision while leaving source media unchanged.

## Architecture

`frontend/src/lib/api.ts` will expose typed `editorApi` methods for the existing GET/POST editor endpoints. `frontend/src/features/editor/VideoEditor.tsx` will own editor state, playhead validation, selection, operation feedback, and rendering. `ProjectWorkspace` will pass the project's video assets into `VideoEditor`; the component will show a source selector only when more than one video asset is available.

The panel loads the persisted decision when a project/source changes. Each mutation sends the source asset id and replaces local state with the API response. The original media asset is never sent for mutation and the UI will explicitly state that edits are reversible decisions only.

## Interaction and feedback

- Segment rows form a single ordered track and show start/end times, kept/deleted state, and selection.
- A numeric playhead field shows seconds and is validated as finite and within the source duration before split.
- `Split at playhead`, `Delete selected segment`, and `Restore default` are disabled while an operation is in progress.
- A polite live status region reports loading/operation progress, success, and API or validation failures.
- Delete requires a selected, non-deleted segment. Invalid playhead values and missing selection produce local failures without an API call.
- No drag timeline, filters, transitions, or FFmpeg/rendering behavior is included.

## Testing

`frontend/src/features/editor/editor.test.tsx` will mock `editorApi` and cover initial rendering, split, delete, restore, operation feedback, invalid playhead/selection, and rejected API calls. Existing project tests remain unchanged and the full frontend test command plus build and `git diff --check` are required before the feature commit.
