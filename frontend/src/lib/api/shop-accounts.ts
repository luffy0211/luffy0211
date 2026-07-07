import { api } from "./client";
import type { ShopAccount } from "@/lib/types";

export const listShopAccounts = (platform_code?: string) =>
  api.get<ShopAccount[]>(
    `/shop-accounts${platform_code ? `?platform_code=${encodeURIComponent(platform_code)}` : ""}`,
  );

export const createShopAccount = (platform_code: string, account_name: string) =>
  api.post<ShopAccount>("/shop-accounts", { platform_code, account_name });

export const deleteShopAccount = (id: number) =>
  api.del<unknown>(`/shop-accounts/${id}`);

export const loginShopAccount = (id: number, capability?: string) =>
  api.post<unknown>(
    `/shop-accounts/${id}/login${capability ? `?capability=${encodeURIComponent(capability)}` : ""}`,
  );

export const logoutShopAccount = (id: number) =>
  api.post<unknown>(`/shop-accounts/${id}/logout`);

export const deleteVirtualAccount = (platform_code: string, account_name: string) =>
  api.del<unknown>(`/shop-accounts/by-name/${encodeURIComponent(platform_code)}/${encodeURIComponent(account_name)}`);
