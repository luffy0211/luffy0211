import { describe, expect, it, vi } from "vitest";
import { listPlatforms } from "./platforms";
import { api } from "./client";

vi.mock("./client", () => ({
  api: {
    get: vi.fn(),
  },
}));

describe("listPlatforms", () => {
  it("passes include_hidden when requested", () => {
    listPlatforms(true, ["xhs_note", "doudian"], true);

    const path = vi.mocked(api.get).mock.calls[0][0];
    expect(path).toContain("verify=true");
    expect(path).toContain("codes=xhs_note%2Cdoudian");
    expect(path).toContain("include_hidden=true");
  });
});
