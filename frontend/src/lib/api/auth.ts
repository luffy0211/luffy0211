import { api } from "./client";
import type { LoginResponse, RegisterResponse, UserInfo } from "@/lib/types";

export const login = (username: string, password: string) =>
  api.post<LoginResponse>("/auth/login", { username, password });

export const register = (username: string, email: string, password: string) =>
  api.post<RegisterResponse>("/auth/register", { username, email, password });

export const verifyEmail = (email: string, code: string) =>
  api.post<LoginResponse>("/auth/verify-email", { email, code });

export const resendCode = (email: string) =>
  api.post<{ message: string }>("/auth/resend-code", { email });

export const forgotPassword = (email: string) =>
  api.post<{ message: string }>("/auth/forgot-password", { email });

export const resetPassword = (email: string, code: string, newPassword: string) =>
  api.post<{ message: string }>("/auth/reset-password", {
    email,
    code,
    new_password: newPassword,
  });

export const refreshToken = (refresh_token: string) =>
  api.post<{ access_token: string }>("/auth/refresh", { refresh_token });

export const me = () => api.get<UserInfo>("/auth/me");

export const listUsers = () => api.get<UserInfo[]>("/users");
export const deleteUser = (id: number) => api.del<unknown>(`/users/${id}`);
