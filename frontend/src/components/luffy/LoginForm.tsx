"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { LogIn, UserPlus } from "lucide-react";
import { luffyLogin, luffyRegister, setToken, type UserInfo } from "@/lib/luffy-api";

interface Props {
  onSuccess?: (user: UserInfo) => void;
  redirectTo?: string;
}

export function LoginForm({ onSuccess, redirectTo = "/luffy" }: Props) {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    if (username.length < 3) { setError("用户名至少3个字符"); return; }
    if (password.length < 6) { setError("密码至少6个字符"); return; }

    setLoading(true);
    try {
      const fn = mode === "login" ? luffyLogin : luffyRegister;
      const { data } = await fn(username, password);
      setToken(data.access_token);
      localStorage.setItem("luffy_refresh_token", data.refresh_token);
      if (onSuccess) onSuccess(data.user);
      else router.push(redirectTo);
    } catch (err: unknown) {
      setError((err as Error).message || "操作失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <div className="w-full max-w-sm">
        <div className="text-center mb-6">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-lg font-bold text-white mb-2">
            叮
          </div>
          <div className="text-xl font-black dd-gradient-text">巨浪童装AI</div>
          <div className="text-xs text-neutral-400 mt-1">商品分发管理系统</div>
        </div>

        <div className="dd-panel p-6">
          <div className="flex mb-4 border-b border-[rgba(199,210,254,0.6)]">
            <button
              type="button"
              onClick={() => { setMode("login"); setError(""); }}
              className={`flex-1 pb-2 text-sm font-bold border-b-2 transition ${
                mode === "login"
                  ? "border-[#4158d0] text-[#4158d0]"
                  : "border-transparent text-neutral-400 hover:text-neutral-600"
              }`}
            >
              登录
            </button>
            <button
              type="button"
              onClick={() => { setMode("register"); setError(""); }}
              className={`flex-1 pb-2 text-sm font-bold border-b-2 transition ${
                mode === "register"
                  ? "border-[#c850c0] text-[#c850c0]"
                  : "border-transparent text-neutral-400 hover:text-neutral-600"
              }`}
            >
              注册
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3">
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="dd-input w-full px-3 text-sm"
              placeholder="用户名"
              autoComplete="username"
            />
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="dd-input w-full px-3 text-sm"
              placeholder="密码"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
            />

            {error && (
              <div className="text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="dd-button w-full gap-2 disabled:opacity-50"
            >
              {loading ? (
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
              ) : mode === "login" ? (
                <LogIn className="w-4 h-4" />
              ) : (
                <UserPlus className="w-4 h-4" />
              )}
              {mode === "login" ? "登录" : "注册"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
