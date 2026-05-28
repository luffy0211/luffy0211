"use client";

import { usePathname } from "next/navigation";
import { AuthGuard } from "@/components/layout/auth-guard";
import { AppLayout } from "@/components/layout/app-layout";

export default function JvlangLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  if (pathname === "/jvlang/login") {
    return <>{children}</>;
  }

  return (
    <AuthGuard>
      <AppLayout>{children}</AppLayout>
    </AuthGuard>
  );
}
