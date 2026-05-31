export interface Platform {
  id: number;
  name: string;
  code: string;
  login_active: boolean;
  login_verified: boolean;
  last_login: string | null;
}

export interface ShopAccount {
  id: number;
  platform_code: string;
  account_name: string;
  external_shop_id?: string;
  external_shop_name?: string;
  identity_fingerprint?: string;
  status?: string;
  login_active: boolean;
  login_status?: string;
  login_capabilities?: Record<string, boolean>;
  last_error?: string;
  last_login: string | null;
  created_at: string;
}
