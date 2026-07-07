import type { ShopAccount } from "@/lib/types";

export type AccountCapability = "listing" | "content" | "collect" | "after_sale";
export type CollectLoginPlatform = "3e3e" | "taobao";

export function canonicalPlatform(code: string): string {
  return code === "xiaohongshu" || code === "xhs_note" ? "xhs" : code;
}

export function accountMatchesPlatform(account: Pick<ShopAccount, "platform_code">, platform: string): boolean {
  return canonicalPlatform(account.platform_code) === canonicalPlatform(platform);
}

export function hasCapability(account: Pick<ShopAccount, "login_capabilities">, capability: AccountCapability): boolean {
  return Boolean(account.login_capabilities?.[capability]);
}

export function activeAccountsForPlatform(
  accounts: ShopAccount[] | undefined,
  platform: string,
  capability: AccountCapability,
): ShopAccount[] {
  return (accounts ?? []).filter(
    (account) => accountMatchesPlatform(account, platform) && hasCapability(account, capability),
  );
}

export function firstActiveAccount(
  accounts: ShopAccount[] | undefined,
  platform: string,
  capability: AccountCapability,
): ShopAccount | undefined {
  return activeAccountsForPlatform(accounts, platform, capability)[0];
}

export function crawlCollectLoginPlatform(source: string, urls: string[]): CollectLoginPlatform | null {
  const normalizedSource = (source || "").trim().toLowerCase();
  if (normalizedSource === "3e3e") return "3e3e";
  if (normalizedSource === "taobao" || normalizedSource === "tmall") return "taobao";
  if (normalizedSource && normalizedSource !== "auto") return null;

  const loweredUrls = urls.map((url) => String(url || "").toLowerCase());
  if (loweredUrls.some((url) => url.includes("3e3e"))) return "3e3e";
  if (loweredUrls.some((url) => url.includes("tmall") || url.includes("taobao"))) {
    return "taobao";
  }
  return null;
}

export function collectLoginPlatformLabel(platform: CollectLoginPlatform): string {
  return platform === "3e3e" ? "3e3e" : "淘宝 / 天猫";
}
