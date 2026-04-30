import type { Metadata } from "next";
import { Toaster } from "sonner";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import "./globals.css";

export const metadata: Metadata = {
  title: "巨浪商品分发",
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
          {children}
        </ErrorBoundary>
        <Toaster position="top-right" richColors closeButton toastOptions={{ style: { fontSize: "14px" } }} />
      </body>
    </html>
  );
}
