import { describe, expect, it } from "vitest";
import { ALLOWED_PLATFORM_CAPABILITIES, getVisibleNavGroups, normalizeAppConfig } from "./app-config";
import { DEFAULT_APP_CONFIG } from "./app-config-defaults";
import type { AppConfig } from "./types/app-config";

describe("normalizeAppConfig", () => {
  it("respects explicit empty nav and platform arrays", () => {
    const config = normalizeAppConfig({
      ...DEFAULT_APP_CONFIG,
      platforms: [],
      nav_groups: [],
    });

    expect(config.platforms).toEqual([]);
    expect(config.nav_groups).toEqual([]);
  });

  it("uses a conservative fallback for invalid config payloads", () => {
    const config = normalizeAppConfig(null);

    expect(config.platforms).toEqual([]);
    expect(config.nav_groups).toEqual([]);
    expect(config.features).toEqual({});
  });

  it("drops unsupported platform capabilities", () => {
    const config = normalizeAppConfig({
      ...DEFAULT_APP_CONFIG,
      platforms: [
        {
          code: "doudian",
          label: "Doudian",
          category: "listing",
          enabled: true,
          visible: true,
          capabilities: ["login", "listing", "super_admin"],
        },
      ],
    });

    expect(config.platforms[0].capabilities).toEqual(["login", "listing"]);
  });

  it("keeps default platform capabilities within the supported allowlist", () => {
    const allowed = new Set<string>(ALLOWED_PLATFORM_CAPABILITIES);
    const defaults = DEFAULT_APP_CONFIG.platforms.flatMap((platform) => platform.capabilities);

    expect(defaults.every((capability) => allowed.has(capability))).toBe(true);
  });
});

describe("getVisibleNavGroups", () => {
  it("filters hidden feature items and drops empty groups", () => {
    const config: AppConfig = {
      ...DEFAULT_APP_CONFIG,
      features: {
        ...DEFAULT_APP_CONFIG.features,
        batch_image: false,
        seedance: false,
      },
      nav_groups: [
        {
          key: "ai",
          label: "AI",
          default_path: "/jvlang/batch-image",
          paths: ["/jvlang/batch-image", "/jvlang/seedance"],
          items: [
            { href: "/jvlang/batch-image", label: "Batch", icon: "ImageIcon", feature: "batch_image" },
            { href: "/jvlang/seedance", label: "Video", icon: "Video", feature: "seedance" },
          ],
        },
      ],
    };

    expect(getVisibleNavGroups(config, "admin")).toEqual([]);
  });

  it("hides admin-only items for non-admin users", () => {
    const config: AppConfig = {
      ...DEFAULT_APP_CONFIG,
      nav_groups: [
        {
          key: "settings",
          label: "Settings",
          default_path: "/jvlang/platforms",
          paths: ["/jvlang/platforms", "/jvlang/users"],
          items: [
            { href: "/jvlang/platforms", label: "Platforms", icon: "Smartphone" },
            { href: "/jvlang/users", label: "Users", icon: "UsersIcon", admin_only: true },
          ],
        },
      ],
    };

    const [settings] = getVisibleNavGroups(config, "member");

    expect(settings.items.map((item) => item.href)).toEqual(["/jvlang/platforms"]);
    expect(settings.paths).toEqual(["/jvlang/platforms"]);
  });
});
