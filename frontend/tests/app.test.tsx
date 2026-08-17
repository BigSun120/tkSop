import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import App from "../src/app/App";

describe("App", () => {
  it("renders the product name and new project action", () => {
    render(<App />);

    expect(screen.getByText("口播视频生产工作台")).toBeTruthy();
    expect(screen.getByRole("button", { name: "新建项目" })).toBeTruthy();
  });
});
