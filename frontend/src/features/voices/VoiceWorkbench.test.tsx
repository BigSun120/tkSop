import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { VoiceWorkbench } from "./VoiceWorkbench";
import { scriptsApi, voicesApi } from "../../lib/api";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("VoiceWorkbench", () => {
  it("loads the latest saved script into the speech text box", async () => {
    vi.spyOn(voicesApi, "list").mockResolvedValue([]);
    vi.spyOn(scriptsApi, "list").mockResolvedValue([
      { id: "script-2", project_id: "project-1", version: 2, content: "最新保存文案", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
      { id: "script-1", project_id: "project-1", version: 1, content: "旧文案", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
    ]);

    render(<VoiceWorkbench projectId="project-1" />);

    expect(await screen.findByDisplayValue("最新保存文案")).toBeTruthy();
  });
});
