"use client";

import { LoginForm } from "@/components/jvlang/LoginForm";

export default function LoginPage() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-7xl mx-auto px-5 py-6">
        <LoginForm />
      </div>
    </div>
  );
}
