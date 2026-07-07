import { describe, expect, it } from "vitest";
import { getVisiblePlatformSections } from "./platform-monitor-panel";
import type { PlatformMonitorPlatformDefinition } from "@/lib/types";

function makePlatform(code: string, label: string): PlatformMonitorPlatformDefinition {
  return {
    code,
    label,
    state: "partial",
    summary: `${label} summary`,
    capabilities: ["shop_account", "listing", "sales_monitor"],
    primary: false,
  };
}

describe("getVisiblePlatformSections", () => {
  it("keeps the fallback platform list at five visible entries", () => {
    const visible = getVisiblePlatformSections();

    expect(visible).toHaveLength(5);
    expect(visible.map((item) => item.code)).toEqual([
      "xhs",
      "doudian",
      "pinduoduo",
      "shipinhao",
      "qianniu",
    ]);
  });

  it("filters Taobao/Tmall when the API still returns it", () => {
    const visible = getVisiblePlatformSections([
      makePlatform("xhs", "小红书"),
      makePlatform("taobao", "淘宝/天猫"),
      makePlatform("doudian", "抖店"),
    ]);

    expect(visible.map((item) => item.code)).toEqual(["xhs", "doudian"]);
    expect(visible.map((item) => item.label)).not.toContain("淘宝/天猫");
  });
});
