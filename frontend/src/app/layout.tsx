import type { Metadata } from "next";
import { Toaster } from "sonner";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import "./globals.css";

export const metadata: Metadata = {
  title: "巨浪童装 AI 详情页",
  description: "上传童装 SKU,AI 自动生成主图/详情页/复刻图",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className="h-full antialiased"
    >
      <head>
        {/* 站酷快乐体 — 本地字体（匹配后端渲染） */}
        <style
          dangerouslySetInnerHTML={{
            __html: `
              @font-face {
                font-family: 'ZCOOL KuaiLe';
                src: url('/fonts/ZCOOLKuaiLe-Regular.ttf') format('truetype');
                font-weight: normal;
                font-style: normal;
                font-display: swap;
              }
            `,
          }}
        />
      </head>
      <body className="min-h-full flex flex-col">
        <ErrorBoundary>
          {children}
        </ErrorBoundary>
        <Toaster
          position="top-right"
          richColors
          closeButton
          toastOptions={{
            style: { fontSize: "14px" },
          }}
        />
      </body>
    </html>
  );
}
