import type { Metadata } from "next";
import { Toaster } from "sonner";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { QueryProvider } from "@/providers/query-provider";
import { AuthProvider } from "@/providers/auth-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "Jvlang 商品分发",
  description: "商品采集 · 多平台分发",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh" className="h-full" style={{ colorScheme: "light" }}>
      <body className="h-full antialiased overflow-hidden">
        <ErrorBoundary>
          <QueryProvider>
            <AuthProvider>{children}</AuthProvider>
          </QueryProvider>
        </ErrorBoundary>
        <Toaster position="top-right" richColors closeButton toastOptions={{ style: { fontSize: "13px" } }} />
      </body>
    </html>
  );
}
