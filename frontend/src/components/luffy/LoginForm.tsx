"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { LogIn, UserPlus, Mail, ArrowLeft } from "lucide-react";
import {
  luffyLogin,
  luffyRegister,
  luffyVerifyEmail,
  luffyResendCode,
  luffyForgotPassword,
  luffyResetPassword,
  setToken,
  type UserInfo,
} from "@/lib/luffy-api";

type Mode = "login" | "register" | "verify" | "forgot" | "reset";

interface Props {
  onSuccess?: (user: UserInfo) => void;
  redirectTo?: string;
}

export function LoginForm({ onSuccess, redirectTo = "/luffy" }: Props) {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [codeSent, setCodeSent] = useState(false);
  const [rememberPwd, setRememberPwd] = useState(false);
  const [autoLogin, setAutoLogin] = useState(false);
  const autoLoginTried = useRef(false);

  const clearError = () => setError("");

  // 页面加载时恢复已保存的账号密码
  useEffect(() => {
    const savedUser = localStorage.getItem("luffy_saved_user");
    const savedPwd = localStorage.getItem("luffy_saved_pwd");
    const savedAuto = localStorage.getItem("luffy_auto_login");
    if (savedUser && savedPwd) {
      setUsername(savedUser);
      try { setPassword(atob(savedPwd)); } catch { /* corrupt data */ }
      setRememberPwd(true);
      if (savedAuto === "1") setAutoLogin(true);
    }
  }, []);

  // 自动登录
  useEffect(() => {
    if (!autoLogin || autoLoginTried.current || loading) return;
    const savedUser = localStorage.getItem("luffy_saved_user");
    const savedPwd = localStorage.getItem("luffy_saved_pwd");
    if (!savedUser || !savedPwd) return;
    let pwd = "";
    try { pwd = atob(savedPwd); } catch { return; }
    autoLoginTried.current = true;
    const doAutoLogin = async () => {
      setLoading(true);
      try {
        const { data } = await luffyLogin(savedUser, pwd);
        setToken(data.access_token);
        localStorage.setItem("luffy_refresh_token", data.refresh_token);
        if (onSuccess) onSuccess(data.user);
        else router.push(redirectTo);
      } catch {
        setLoading(false);
        setError("自动登录失败，请手动登录");
      }
    };
    doAutoLogin();
  }, [autoLogin, loading, onSuccess, redirectTo, router]);

  const switchMode = (m: Mode) => {
    setMode(m);
    setError("");
    setCode("");
    setCodeSent(false);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!username.trim()) { setError("请输入用户名或邮箱"); return; }
    if (password.length < 8) { setError("密码至少8个字符"); return; }

    setLoading(true);
    try {
      const { data } = await luffyLogin(username.trim(), password);
      setToken(data.access_token);
      localStorage.setItem("luffy_refresh_token", data.refresh_token);
      if (rememberPwd) {
        localStorage.setItem("luffy_saved_user", username.trim());
        localStorage.setItem("luffy_saved_pwd", btoa(password));
        if (autoLogin) localStorage.setItem("luffy_auto_login", "1");
        else localStorage.removeItem("luffy_auto_login");
      } else {
        localStorage.removeItem("luffy_saved_user");
        localStorage.removeItem("luffy_saved_pwd");
        localStorage.removeItem("luffy_auto_login");
      }
      if (onSuccess) onSuccess(data.user);
      else router.push(redirectTo);
    } catch (err: unknown) {
      setError((err as Error).message || "登录失败");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (username.trim().length < 3) { setError("用户名至少3个字符"); return; }
    if (!email.trim()) { setError("请输入邮箱"); return; }
    if (password.length < 8) { setError("密码至少8个字符"); return; }
    if (password !== confirmPassword) { setError("两次密码不一致"); return; }

    setLoading(true);
    try {
      const { data } = await luffyRegister(username.trim(), email.trim(), password) as { data: { message?: string; code_sent?: boolean; debug_code?: string } };
      setLoading(false);
      setCodeSent(true);
      switchMode("verify");
    } catch (err: unknown) {
      setError((err as Error).message || "注册失败");
      setLoading(false);
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (code.length !== 6) { setError("请输入6位验证码"); return; }

    setLoading(true);
    try {
      const { data } = await luffyVerifyEmail(email.trim(), code);
      setLoading(false);
      setToken(data.access_token);
      localStorage.setItem("luffy_refresh_token", data.refresh_token);
      if (onSuccess) onSuccess(data.user);
      else router.push(redirectTo);
    } catch (err: unknown) {
      setError((err as Error).message || "验证失败");
      setLoading(false);
    }
  };

  const handleResendCode = async () => {
    setLoading(true);
    try {
      await luffyResendCode(email.trim());
      setError("");
    } catch (err: unknown) {
      setError((err as Error).message || "发送失败");
    } finally {
      setLoading(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!email.trim()) { setError("请输入邮箱"); return; }

    setLoading(true);
    try {
      await luffyForgotPassword(email.trim());
      switchMode("reset");
    } catch (err: unknown) {
      setError((err as Error).message || "发送失败");
      setLoading(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password.length < 8) { setError("密码至少8个字符"); return; }
    if (password !== confirmPassword) { setError("两次密码不一致"); return; }
    if (code.length !== 6) { setError("请输入6位验证码"); return; }

    setLoading(true);
    try {
      await luffyResetPassword(email.trim(), code, password);
      setLoading(false);
      switchMode("login");
    } catch (err: unknown) {
      setError((err as Error).message || "重置失败");
      setLoading(false);
    }
  };

  const renderStep = () => {
    if (mode === "verify") {
      return (
        <form onSubmit={handleVerify} className="space-y-3">
          <p className="text-xs text-neutral-500 text-center">
            验证码已发送至 <span className="font-medium text-neutral-700">{email}</span>
          </p>
          <input
            type="text"
            inputMode="numeric"
            maxLength={6}
            value={code}
            onChange={(e) => { setCode(e.target.value.replace(/\D/g, "")); clearError(); }}
            className="dd-input w-full px-3 text-sm text-center tracking-[0.5em] text-lg"
            placeholder="000000"
            autoFocus
          />
          {error && (
            <div className="text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>
          )}
          <button type="submit" disabled={loading} className="dd-button w-full gap-2 disabled:opacity-50">
            {loading ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" /> : null}
            验证并登录
          </button>
          <div className="flex justify-between text-xs">
            <button type="button" onClick={() => switchMode("register")} className="text-neutral-400 hover:text-neutral-600">
              <ArrowLeft className="w-3 h-3 inline mr-1" />返回
            </button>
            <button type="button" onClick={handleResendCode} disabled={loading} className="text-[#4158d0] hover:underline">
              重新发送
            </button>
          </div>
        </form>
      );
    }

    if (mode === "reset") {
      return (
        <form onSubmit={handleReset} className="space-y-3">
          <p className="text-xs text-neutral-500 text-center">
            重置验证码已发送至 <span className="font-medium text-neutral-700">{email}</span>
          </p>
          <input
            type="text"
            inputMode="numeric"
            maxLength={6}
            value={code}
            onChange={(e) => { setCode(e.target.value.replace(/\D/g, "")); clearError(); }}
            className="dd-input w-full px-3 text-sm text-center tracking-[0.5em] text-lg"
            placeholder="验证码"
            autoFocus
          />
          <input
            type="password"
            value={password}
            onChange={(e) => { setPassword(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="新密码（至少8位）"
            autoComplete="new-password"
          />
          <input
            type="password"
            value={confirmPassword}
            onChange={(e) => { setConfirmPassword(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="确认新密码"
            autoComplete="new-password"
          />
          {error && (
            <div className="text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>
          )}
          <button type="submit" disabled={loading} className="dd-button w-full gap-2 disabled:opacity-50">
            {loading ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" /> : null}
            重置密码
          </button>
          <button type="button" onClick={() => switchMode("login")} className="w-full text-xs text-neutral-400 hover:text-neutral-600">
            <ArrowLeft className="w-3 h-3 inline mr-1" />返回登录
          </button>
        </form>
      );
    }

    if (mode === "forgot") {
      return (
        <form onSubmit={handleForgot} className="space-y-3">
          <p className="text-xs text-neutral-500 text-center">输入注册邮箱，我们将发送密码重置验证码</p>
          <input
            type="email"
            value={email}
            onChange={(e) => { setEmail(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="注册邮箱"
            autoComplete="email"
            autoFocus
          />
          {error && (
            <div className="text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>
          )}
          <button type="submit" disabled={loading} className="dd-button w-full gap-2 disabled:opacity-50">
            {loading ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" /> : <Mail className="w-4 h-4" />}
            发送验证码
          </button>
          <button type="button" onClick={() => switchMode("login")} className="w-full text-xs text-neutral-400 hover:text-neutral-600">
            <ArrowLeft className="w-3 h-3 inline mr-1" />返回登录
          </button>
        </form>
      );
    }

    if (mode === "register") {
      return (
        <form onSubmit={handleRegister} className="space-y-3">
          <input
            type="text"
            value={username}
            onChange={(e) => { setUsername(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="用户名（至少3位）"
            autoComplete="username"
            autoFocus
          />
          <input
            type="email"
            value={email}
            onChange={(e) => { setEmail(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="邮箱"
            autoComplete="email"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => { setPassword(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="密码（至少8位）"
            autoComplete="new-password"
          />
          <input
            type="password"
            value={confirmPassword}
            onChange={(e) => { setConfirmPassword(e.target.value); clearError(); }}
            className="dd-input w-full px-3 text-sm"
            placeholder="确认密码"
            autoComplete="new-password"
          />
          {error && (
            <div className="text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>
          )}
          <button type="submit" disabled={loading} className="dd-button w-full gap-2 disabled:opacity-50">
            {loading ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" /> : <UserPlus className="w-4 h-4" />}
            注册
          </button>
        </form>
      );
    }

    // login mode
    return (
      <form onSubmit={handleLogin} className="space-y-3">
        <input
          type="text"
          value={username}
          onChange={(e) => { setUsername(e.target.value); clearError(); }}
          className="dd-input w-full px-3 text-sm"
          placeholder="用户名或邮箱"
          autoComplete="username"
          autoFocus
        />
        <input
          type="password"
          value={password}
          onChange={(e) => { setPassword(e.target.value); clearError(); }}
          className="dd-input w-full px-3 text-sm"
          placeholder="密码"
          autoComplete="current-password"
        />
        {error && (
          <div className="text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</div>
        )}
        <div className="flex items-center justify-between text-xs">
          <label className="flex items-center gap-1.5 text-neutral-500 cursor-pointer">
            <input
              type="checkbox"
              checked={rememberPwd}
              onChange={(e) => {
                setRememberPwd(e.target.checked);
                if (!e.target.checked) setAutoLogin(false);
              }}
              className="w-3.5 h-3.5 rounded accent-[#4158d0]"
            />
            记住密码
          </label>
          {rememberPwd && (
            <label className="flex items-center gap-1.5 text-neutral-500 cursor-pointer">
              <input
                type="checkbox"
                checked={autoLogin}
                onChange={(e) => setAutoLogin(e.target.checked)}
                className="w-3.5 h-3.5 rounded accent-[#4158d0]"
              />
              自动登录
            </label>
          )}
        </div>
        <button type="submit" disabled={loading} className="dd-button w-full gap-2 disabled:opacity-50">
          {loading ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" /> : <LogIn className="w-4 h-4" />}
          登录
        </button>
        <button type="button" onClick={() => switchMode("forgot")} className="w-full text-xs text-neutral-400 hover:text-neutral-600">
          忘记密码？
        </button>
      </form>
    );
  };

  const showTabs = mode === "login" || mode === "register";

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
          {showTabs && (
            <div className="flex mb-4 border-b border-[rgba(199,210,254,0.6)]">
              <button
                type="button"
                onClick={() => switchMode("login")}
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
                onClick={() => switchMode("register")}
                className={`flex-1 pb-2 text-sm font-bold border-b-2 transition ${
                  mode === "register"
                    ? "border-[#c850c0] text-[#c850c0]"
                    : "border-transparent text-neutral-400 hover:text-neutral-600"
                }`}
              >
                注册
              </button>
            </div>
          )}

          {!showTabs && (
            <div className="mb-4 text-center text-sm font-bold text-neutral-600">
              {mode === "verify" && "验证邮箱"}
              {mode === "forgot" && "找回密码"}
              {mode === "reset" && "重置密码"}
            </div>
          )}

          {renderStep()}
        </div>
      </div>
    </div>
  );
}
