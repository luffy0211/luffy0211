"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, LogIn, Mail, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Card, CardContent } from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { toast } from "@/lib/toast";
import { useAuth } from "@/providers/auth-provider";
import {
  forgotPassword,
  login,
  register,
  resendCode,
  resetPassword,
  verifyEmail,
} from "@/lib/api/auth";

type Mode = "login" | "register" | "verify" | "forgot" | "reset";

const SAVED_USER_KEY = "jvlang_saved_user";

export function LoginScreen() {
  const router = useRouter();
  const { user, setSession } = useAuth();

  // already logged in → redirect to dashboard
  useEffect(() => {
    if (user) router.push("/jvlang/dashboard");
  }, [user, router]);
  const [mode, setMode] = useState<Mode>("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [rememberUser, setRememberUser] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    localStorage.removeItem("jvlang_saved_pwd");
    localStorage.removeItem("jvlang_auto_login");
    const saved = localStorage.getItem(SAVED_USER_KEY);
    if (saved) {
      setUsername(saved);
      setRememberUser(true);
    }
  }, []);

  function reset(m: Mode) {
    setMode(m);
    setError("");
    setCode("");
  }

  async function onLogin(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!username.trim()) return setError("请输入用户名或邮箱");
    if (password.length < 8) return setError("密码至少 8 个字符");
    setBusy(true);
    try {
      const data = await login(username.trim(), password);
      if (rememberUser) localStorage.setItem(SAVED_USER_KEY, username.trim());
      else localStorage.removeItem(SAVED_USER_KEY);
      setSession(data.user, data.access_token, data.refresh_token);
      toast.success(`欢迎，${data.user.username}`);
      router.push("/jvlang/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败");
    } finally {
      setBusy(false);
    }
  }

  async function onRegister(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (username.trim().length < 3) return setError("用户名至少 3 个字符");
    if (!email.trim()) return setError("请输入邮箱");
    if (password.length < 8) return setError("密码至少 8 个字符");
    if (password !== confirmPassword) return setError("两次密码不一致");
    setBusy(true);
    try {
      await register(username.trim(), email.trim(), password);
      toast.success("注册成功，验证码已发送至邮箱");
      reset("verify");
    } catch (err) {
      setError(err instanceof Error ? err.message : "注册失败");
    } finally {
      setBusy(false);
    }
  }

  async function onVerify(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (code.length !== 6) return setError("请输入 6 位验证码");
    setBusy(true);
    try {
      const data = await verifyEmail(email.trim(), code);
      setSession(data.user, data.access_token, data.refresh_token);
      toast.success("邮箱验证成功");
      router.push("/jvlang/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "验证失败");
    } finally {
      setBusy(false);
    }
  }

  async function onForgot(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!email.trim()) return setError("请输入邮箱");
    setBusy(true);
    try {
      await forgotPassword(email.trim());
      toast.success("验证码已发送");
      reset("reset");
    } catch (err) {
      setError(err instanceof Error ? err.message : "发送失败");
    } finally {
      setBusy(false);
    }
  }

  async function onReset(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (code.length !== 6) return setError("请输入 6 位验证码");
    if (password.length < 8) return setError("新密码至少 8 个字符");
    if (password !== confirmPassword) return setError("两次密码不一致");
    setBusy(true);
    try {
      await resetPassword(email.trim(), code, password);
      toast.success("密码已重置，请登录");
      reset("login");
      setPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "重置失败");
    } finally {
      setBusy(false);
    }
  }

  async function onResend() {
    if (!email.trim()) return setError("缺少邮箱");
    setBusy(true);
    try {
      await resendCode(email.trim());
      toast.success("验证码已重发");
    } catch (err) {
      setError(err instanceof Error ? err.message : "重发失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-full flex items-center justify-center p-6">
      <Card className="w-full max-w-md">
        <CardContent className="p-6">
          <div className="flex items-center gap-2 mb-6">
            <div className="h-8 w-8 rounded-md bg-brand-500 flex items-center justify-center text-white text-sm font-semibold">
              J
            </div>
            <div>
              <div className="text-base font-semibold">Jvlang</div>
              <div className="text-xs text-muted-foreground">商品采集 · 多平台分发</div>
            </div>
          </div>

          {error ? (
            <Alert tone="danger" className="mb-4">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          {mode === "login" && (
            <form className="space-y-3" onSubmit={onLogin}>
              <div>
                <Label htmlFor="username">用户名或邮箱</Label>
                <Input
                  id="username"
                  className="mt-1"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                />
              </div>
              <div>
                <Label htmlFor="password">密码</Label>
                <Input
                  id="password"
                  type="password"
                  className="mt-1"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                />
              </div>
              <label className="flex items-center gap-2 text-xs text-slate-600">
                <Checkbox
                  checked={rememberUser}
                  onCheckedChange={(c) => setRememberUser(!!c)}
                />
                记住用户名
              </label>
              <Button type="submit" className="w-full" disabled={busy}>
                <LogIn className="h-4 w-4" /> {busy ? "登录中…" : "登录"}
              </Button>
              <div className="flex justify-between text-xs">
                <button type="button" className="text-brand-500 hover:underline" onClick={() => reset("register")}>
                  注册新账号
                </button>
                <button type="button" className="text-slate-500 hover:underline" onClick={() => reset("forgot")}>
                  忘记密码？
                </button>
              </div>
            </form>
          )}

          {mode === "register" && (
            <form className="space-y-3" onSubmit={onRegister}>
              <div>
                <Label>用户名</Label>
                <Input className="mt-1" value={username} onChange={(e) => setUsername(e.target.value)} />
              </div>
              <div>
                <Label>邮箱</Label>
                <Input
                  type="email"
                  className="mt-1"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
              <div>
                <Label>密码</Label>
                <Input
                  type="password"
                  className="mt-1"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <div>
                <Label>确认密码</Label>
                <Input
                  type="password"
                  className="mt-1"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>
              <Button type="submit" className="w-full" disabled={busy}>
                <UserPlus className="h-4 w-4" /> {busy ? "注册中…" : "注册"}
              </Button>
              <button
                type="button"
                className="flex items-center gap-1 text-xs text-slate-500 hover:underline"
                onClick={() => reset("login")}
              >
                <ArrowLeft className="h-3 w-3" /> 返回登录
              </button>
            </form>
          )}

          {mode === "verify" && (
            <form className="space-y-3" onSubmit={onVerify}>
              <Alert tone="info">
                <AlertDescription>验证码已发送至 {email}</AlertDescription>
              </Alert>
              <div>
                <Label>6 位验证码</Label>
                <Input
                  className="mt-1 tracking-[0.3em] text-center"
                  maxLength={6}
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                />
              </div>
              <Button type="submit" className="w-full" disabled={busy}>
                <Mail className="h-4 w-4" /> {busy ? "验证中…" : "验证邮箱"}
              </Button>
              <div className="flex justify-between text-xs">
                <button type="button" className="text-slate-500 hover:underline" onClick={onResend} disabled={busy}>
                  重新发送
                </button>
                <button type="button" className="text-slate-500 hover:underline" onClick={() => reset("login")}>
                  返回登录
                </button>
              </div>
            </form>
          )}

          {mode === "forgot" && (
            <form className="space-y-3" onSubmit={onForgot}>
              <div>
                <Label>邮箱</Label>
                <Input
                  type="email"
                  className="mt-1"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
              <Button type="submit" className="w-full" disabled={busy}>
                {busy ? "发送中…" : "发送验证码"}
              </Button>
              <button
                type="button"
                className="flex items-center gap-1 text-xs text-slate-500 hover:underline"
                onClick={() => reset("login")}
              >
                <ArrowLeft className="h-3 w-3" /> 返回登录
              </button>
            </form>
          )}

          {mode === "reset" && (
            <form className="space-y-3" onSubmit={onReset}>
              <div>
                <Label>验证码</Label>
                <Input
                  className="mt-1 tracking-[0.3em] text-center"
                  maxLength={6}
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                />
              </div>
              <div>
                <Label>新密码</Label>
                <Input
                  type="password"
                  className="mt-1"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <div>
                <Label>确认密码</Label>
                <Input
                  type="password"
                  className="mt-1"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>
              <Button type="submit" className="w-full" disabled={busy}>
                {busy ? "重置中…" : "重置密码"}
              </Button>
              <button
                type="button"
                className="flex items-center gap-1 text-xs text-slate-500 hover:underline"
                onClick={() => reset("login")}
              >
                <ArrowLeft className="h-3 w-3" /> 返回登录
              </button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
