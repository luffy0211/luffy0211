"use client";

import { useState, useEffect } from "react";
import { CloudDownload, CloudUpload, Truck, FileText, Sparkles, Camera, Video } from "lucide-react";
import CrawlPanel from "./CrawlPanel";
import UploadPanel from "./UploadPanel";
import AfterSalesPanel from "./AfterSalesPanel";
import Notes from "./Notes";
import { BatchImagePanel } from "@/components/jvlang/BatchImagePanel";
import { SeedancePanel } from "@/components/jvlang/SeedancePanel";
import { SelectionPanel } from "@/components/jvlang/selection/SelectionPanel";

const TABS = [
  { key: "selection", label: "AI 选品", icon: Sparkles },
  { key: "crawl", label: "采集任务", icon: CloudDownload },
  { key: "upload", label: "上架任务", icon: CloudUpload },
  { key: "aftersales", label: "售后任务", icon: Truck },
  { key: "batch", label: "批量生图", icon: Camera },
  { key: "seedance", label: "视频生成", icon: Video },
  { key: "publish", label: "发布任务", icon: FileText },
];

export default function TasksPage() {
  const [activeTab, setActiveTab] = useState(() => {
    if (typeof window !== "undefined") {
      const urlTab = new URLSearchParams(window.location.search).get("tab");
      if (urlTab && TABS.some(t => t.key === urlTab)) return urlTab;
      const saved = localStorage.getItem("jvlang_active_tab");
      if (saved && TABS.some(t => t.key === saved)) return saved;
    }
    return "crawl";
  });

  const handleTabChange = (tab: string) => {
    setActiveTab(tab);
    try { localStorage.setItem("jvlang_active_tab", tab); } catch {}
  };

  return (
    <div className="flex h-full">
      {/* 左侧功能栏 */}
      <div className="w-[164px] flex-shrink-0 border-r border-neutral-100 bg-white/50 pt-4 flex flex-col gap-1 px-3">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => handleTabChange(tab.key)}
            className={`flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition-all text-left ${
              activeTab === tab.key
                ? "bg-gradient-to-r from-[rgba(65,88,208,0.1)] to-[rgba(200,80,192,0.06)] text-[#4158d0] shadow-sm"
                : "text-neutral-500 hover:bg-neutral-50 hover:text-neutral-700"
            }`}
          >
            <tab.icon className="w-4 h-4 flex-shrink-0" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* 右侧内容区 */}
      <div className="flex-1 overflow-hidden">
        {activeTab === "selection" && <SelectionPanel />}
        {activeTab === "batch" && <BatchImagePanel />}
        {activeTab === "seedance" && <SeedancePanel />}
        {activeTab !== "selection" && activeTab !== "batch" && activeTab !== "seedance" && (
          <div className="h-full overflow-y-auto px-5 py-3">
            {activeTab === "crawl" && <CrawlPanel />}
            {activeTab === "upload" && <UploadPanel />}
            {activeTab === "aftersales" && <AfterSalesPanel />}
            {activeTab === "publish" && <Notes />}
          </div>
        )}
      </div>
    </div>
  );
}
