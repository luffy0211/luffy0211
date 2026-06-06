import { DEFAULT_APP_CONFIG } from "@/lib/app-config-defaults";
import type { AppConfig, AppConfigNavGroup, AppConfigNavItem, AppConfigPlatform } from "@/lib/types/app-config";

type AnyRecord = Record<string, unknown>;

export const ALLOWED_PLATFORM_CAPABILITIES = [
  "after_sale",
  "collect",
  "content_monitor",
  "content_publish",
  "listing",
  "login",
  "sales_monitor",
] as const;

const PLATFORM_CAPABILITY_SET = new Set<string>(ALLOWED_PLATFORM_CAPABILITIES);

function isRecord(value: unknown): value is AnyRecord {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function stringValue(value: unknown, fallback: string): string {
  return typeof value === "string" ? value : fallback;
}

function booleanValue(value: unknown, fallback: boolean): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function normalizeRecord<T>(
  value: unknown,
  fallback: Record<string, T>,
  guard: (item: unknown) => item is T,
): Record<string, T> {
  if (!isRecord(value)) return { ...fallback };
  const normalized: Record<string, T> = { ...fallback };
  for (const [key, item] of Object.entries(value)) {
    if (guard(item)) normalized[key] = item;
  }
  return normalized;
}

function normalizePlatforms(value: unknown): AppConfigPlatform[] {
  if (!Array.isArray(value)) return DEFAULT_APP_CONFIG.platforms;
  return value
    .filter(isRecord)
    .map((item) => {
      const code = stringValue(item.code, "").trim();
      if (!code) return null;
      const capabilities = Array.isArray(item.capabilities)
        ? item.capabilities.filter(
            (capability): capability is string =>
              typeof capability === "string" && PLATFORM_CAPABILITY_SET.has(capability),
          )
        : [];
      return {
        code,
        label: stringValue(item.label, code),
        category: stringValue(item.category, "listing"),
        enabled: booleanValue(item.enabled, true),
        visible: booleanValue(item.visible, true),
        capabilities,
      };
    })
    .filter((item): item is AppConfigPlatform => Boolean(item));
}

function normalizeNavItem(value: unknown): AppConfigNavItem | null {
  if (!isRecord(value)) return null;
  return {
    href: stringValue(value.href, ""),
    label: stringValue(value.label, ""),
    icon: stringValue(value.icon, "ListChecks"),
    feature: typeof value.feature === "string" ? value.feature : undefined,
    soon: typeof value.soon === "boolean" ? value.soon : undefined,
    admin_only: typeof value.admin_only === "boolean" ? value.admin_only : undefined,
  };
}

function normalizeNavGroups(value: unknown): AppConfigNavGroup[] {
  if (!Array.isArray(value)) return DEFAULT_APP_CONFIG.nav_groups;
  return value
    .filter(isRecord)
    .map((group) => {
      const key = stringValue(group.key, "").trim();
      const label = stringValue(group.label, key);
      if (!key || !label) return null;
      const paths = Array.isArray(group.paths)
        ? group.paths.filter((path): path is string => typeof path === "string")
        : [];
      const items = Array.isArray(group.items)
        ? group.items.map(normalizeNavItem).filter((item): item is AppConfigNavItem => Boolean(item))
        : [];
      const defaultPath = stringValue(group.default_path, paths[0] ?? items.find((item) => item.href)?.href ?? "");
      return {
        key,
        label,
        default_path: defaultPath,
        paths,
        items,
      };
    })
    .filter((group): group is AppConfigNavGroup => Boolean(group));
}

export const EMPTY_APP_CONFIG: AppConfig = {
  ...DEFAULT_APP_CONFIG,
  tenant: { ...DEFAULT_APP_CONFIG.tenant },
  member: { ...DEFAULT_APP_CONFIG.member },
  brand: { ...DEFAULT_APP_CONFIG.brand },
  features: {},
  limits: {},
  platforms: [],
  nav_groups: [],
};

export function normalizeAppConfig(value: unknown): AppConfig {
  if (!isRecord(value)) return EMPTY_APP_CONFIG;
  const tenant: AnyRecord = isRecord(value.tenant) ? value.tenant : {};
  const member: AnyRecord = isRecord(value.member) ? value.member : {};
  const brand: AnyRecord = isRecord(value.brand) ? value.brand : {};

  return {
    version: typeof value.version === "number" ? value.version : DEFAULT_APP_CONFIG.version,
    tenant: {
      id: typeof tenant.id === "number" ? tenant.id : DEFAULT_APP_CONFIG.tenant.id,
      name: stringValue(tenant.name, DEFAULT_APP_CONFIG.tenant.name),
      slug: stringValue(tenant.slug, DEFAULT_APP_CONFIG.tenant.slug),
      status: stringValue(tenant.status, DEFAULT_APP_CONFIG.tenant.status),
      plan: stringValue(tenant.plan, DEFAULT_APP_CONFIG.tenant.plan),
      agent_channel: stringValue(tenant.agent_channel, DEFAULT_APP_CONFIG.tenant.agent_channel),
    },
    member: {
      role: stringValue(member.role, DEFAULT_APP_CONFIG.member.role),
    },
    brand: {
      name: stringValue(brand.name, DEFAULT_APP_CONFIG.brand.name),
      logo_text: stringValue(brand.logo_text, DEFAULT_APP_CONFIG.brand.logo_text),
    },
    features: normalizeRecord(value.features, DEFAULT_APP_CONFIG.features, (item): item is boolean => typeof item === "boolean"),
    limits: normalizeRecord(
      value.limits,
      DEFAULT_APP_CONFIG.limits,
      (item): item is number | string | boolean => ["number", "string", "boolean"].includes(typeof item),
    ),
    platforms: normalizePlatforms(value.platforms),
    nav_groups: normalizeNavGroups(value.nav_groups),
  };
}

export function getVisibleNavGroups(config: AppConfig, userRole?: string): AppConfigNavGroup[] {
  return config.nav_groups
    .map((group) => {
      const items = group.items.filter((item) => {
        if (item.feature && !config.features[item.feature]) return false;
        if (item.admin_only && userRole !== "admin") return false;
        return true;
      });
      const paths = items.map((item) => item.href).filter(Boolean);
      if (!paths.length) return null;
      return {
        ...group,
        items,
        paths,
        default_path: paths.includes(group.default_path) ? group.default_path : paths[0],
      };
    })
    .filter((group): group is AppConfigNavGroup => Boolean(group));
}
