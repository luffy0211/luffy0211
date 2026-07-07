export interface UserInfo {
  id: number;
  username: string;
  email?: string | null;
  email_verified?: boolean;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  user: UserInfo;
}

export interface RegisterResponse {
  message?: string;
  access_token?: string;
  refresh_token?: string;
  user?: UserInfo;
}
