import type { Metadata } from "next";
import { Toaster } from "sonner";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { GlobalSidebar } from "@/components/layout/GlobalSidebar";
import "./globals.css";

export const metadata: Metadata = {
  title: "巨浪童装 AI",
  description: "AI 图片生产 · 商品采集 · 多平台分发",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh" className="h-full" style={{ colorScheme: "light" }}>
      <head>
        <style dangerouslySetInnerHTML={{ __html: `
          @font-face {
            font-family: 'ZCOOL KuaiLe';
            src: url('/fonts/ZCOOLKuaiLe-Regular.ttf') format('truetype');
            font-weight: normal;
            font-style: normal;
            font-display: swap;
          }
          html, body { background-color: #f5f6fb; }
        `}} />
      </head>
      <body className="h-full antialiased overflow-hidden">
        <div className="flex h-screen overflow-hidden">
          <GlobalSidebar />
          <div className="flex-1 overflow-hidden min-w-0">
            <ErrorBoundary>
              {children}
            </ErrorBoundary>
          </div>
        </div>
        <Toaster position="top-right" richColors closeButton toastOptions={{ style: { fontSize: "14px" } }} />
      </body>
    </html>
  );
}
