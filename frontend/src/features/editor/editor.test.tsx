import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { VideoEditor } from "./VideoEditor";
import { editorApi, type EditorResponse, type MediaAsset } from "../../lib/api";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const videoAsset: MediaAsset = {
  id: "video-1",
  project_id: "project-1",
  filename: "clip.mp4",
  storage_path: "source/clip.mp4",
  source_path: null,
  import_mode: "copy",
  media_type: "video/mp4",
  size_bytes: 1200,
  metadata: { duration: 120, kind: "video" },
  created_at: "2026-01-01T00:00:00",
  updated_at: "2026-01-01T00:00:00",
};

const defaultEditor: EditorResponse = {
  source_asset_id: "video-1",
  source_duration: 120,
  segments: [{ id: "segment-1", start: 0, end: 120, deleted: false }],
  kept_time_ranges: [[0, 120]],
};

const splitEditor: EditorResponse = {
  ...defaultEditor,
  segments: [
    { id: "segment-left", start: 0, end: 30, deleted: false },
    { id: "segment-right", start: 30, end: 120, deleted: false },
  ],
  kept_time_ranges: [[0, 30], [30, 120]],
};

const deletedEditor: EditorResponse = {
  ...splitEditor,
  segments: [
    { ...splitEditor.segments[0], deleted: true },
    splitEditor.segments[1],
  ],
  kept_time_ranges: [[30, 120]],
};

function renderEditor() {
  return render(<VideoEditor projectId="project-1" videoAssets={[videoAsset]} />);
}

describe("VideoEditor", () => {
  beforeEach(() => {
    vi.spyOn(editorApi, "get").mockResolvedValue(defaultEditor);
    vi.spyOn(editorApi, "split").mockResolvedValue(splitEditor);
    vi.spyOn(editorApi, "delete").mockResolvedValue(deletedEditor);
    vi.spyOn(editorApi, "restore").mockResolvedValue(defaultEditor);
  });

  it("loads a single track and shows the current playhead time", async () => {
    renderEditor();

    expect(await screen.findByText("0.00s / 120.00s")).toBeTruthy();
    expect(screen.getByText(/segment-1/)).toBeTruthy();
    expect(screen.getByText(/Source media remains unchanged/)).toBeTruthy();
  });

  it("splits at the playhead and reports success", async () => {
    const split = vi.mocked(editorApi.split);
    renderEditor();
    await screen.findByText("0.00s / 120.00s");

    fireEvent.change(screen.getByLabelText("Playhead time (seconds)"), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Split at playhead" }));

    await waitFor(() => expect(split).toHaveBeenCalledWith("project-1", 30, "video-1"));
    expect((await screen.findByRole("status")).textContent).toContain("Split completed");
    expect(screen.getByText(/segment-left/)).toBeTruthy();
  });

  it("deletes the selected segment and reports success", async () => {
    const remove = vi.mocked(editorApi.delete);
    vi.mocked(editorApi.get).mockResolvedValueOnce(splitEditor);
    renderEditor();
    await screen.findByText("0.00s / 120.00s");

    fireEvent.click(screen.getByTestId("segment-segment-left"));
    fireEvent.click(screen.getByRole("button", { name: "Delete selected segment" }));

    await waitFor(() => expect(remove).toHaveBeenCalledWith("project-1", "segment-left", "video-1"));
    expect((await screen.findByRole("status")).textContent).toContain("Segment deleted");
  });

  it("restores the default segment and reports success", async () => {
    const restore = vi.mocked(editorApi.restore);
    renderEditor();
    await screen.findByText("0.00s / 120.00s");

    fireEvent.click(screen.getByRole("button", { name: "Restore default" }));

    await waitFor(() => expect(restore).toHaveBeenCalledWith("project-1", "video-1"));
    expect((await screen.findByRole("status")).textContent).toContain("Default edit restored");
  });

  it("reports invalid playhead and missing selection without calling the API", async () => {
    const split = vi.mocked(editorApi.split);
    const remove = vi.mocked(editorApi.delete);
    renderEditor();
    await screen.findByText("0.00s / 120.00s");

    fireEvent.change(screen.getByLabelText("Playhead time (seconds)"), { target: { value: "121" } });
    fireEvent.click(screen.getByRole("button", { name: "Split at playhead" }));
    expect((await screen.findByRole("status")).textContent).toContain("Playhead must be between 0 and 120 seconds");
    expect(split).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Delete selected segment" }));
    expect((await screen.findByRole("status")).textContent).toContain("Select a kept segment first");
    expect(remove).not.toHaveBeenCalled();
  });

  it("reports a rejected operation as a failure", async () => {
    vi.mocked(editorApi.split).mockRejectedValueOnce(new Error("editor service unavailable"));
    renderEditor();
    await screen.findByText("0.00s / 120.00s");

    fireEvent.change(screen.getByLabelText("Playhead time (seconds)"), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Split at playhead" }));

    expect((await screen.findByRole("status")).textContent).toContain("editor service unavailable");
  });

  it("clears the deleted selection so it cannot be deleted twice", async () => {
    const remove = vi.mocked(editorApi.delete);
    vi.mocked(editorApi.get).mockResolvedValueOnce(splitEditor);
    renderEditor();
    await screen.findByText("0.00s / 120.00s");

    fireEvent.click(screen.getByTestId("segment-segment-left"));
    fireEvent.click(screen.getByRole("button", { name: "Delete selected segment" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Segment deleted"));
    fireEvent.click(screen.getByRole("button", { name: "Delete selected segment" }));

    expect(remove).toHaveBeenCalledOnce();
    expect(screen.getByRole("status").textContent).toContain("Select a kept segment first");
  });
});
