import { describe, expect, it } from "vitest";
import { getActiveTab } from "./top-nav";
import type { AppConfigNavGroup } from "@/lib/types/app-config";

describe("getActiveTab", () => {
  it("uses custom app-config nav groups", () => {
    const tabs: AppConfigNavGroup[] = [
      {
        key: "custom-ai",
        label: "AI",
        default_path: "/jvlang/custom-ai",
        paths: ["/jvlang/custom-ai"],
        items: [],
      },
    ];

    expect(getActiveTab("/jvlang/custom-ai/tools", tabs)).toBe("custom-ai");
  });

  it("returns null when the current path is not configured", () => {
    expect(getActiveTab("/jvlang/hidden", [])).toBeNull();
  });
});
