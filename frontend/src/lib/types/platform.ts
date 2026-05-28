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
  login_active: boolean;
  last_login: string | null;
  created_at: string;
}
