"use client";

import { useState } from "react";
import { CloudDownload, CloudUpload, Truck, FileText } from "lucide-react";
import CrawlPanel from "./CrawlPanel";
import UploadPanel from "./UploadPanel";
import AfterSalesPanel from "./AfterSalesPanel";
import Notes from "./Notes";

const TABS = [
  { key: "crawl", label: "采集任务", icon: CloudDownload },
  { key: "upload", label: "上架任务", icon: CloudUpload },
  { key: "aftersales", label: "售后任务", icon: Truck },
  { key: "publish", label: "发布任务", icon: FileText },
];

export default function TasksPage() {
  const [activeTab, setActiveTab] = useState("crawl");

  return (
    <div className="flex h-full">
      {/* 左侧功能栏 */}
      <div className="w-[164px] flex-shrink-0 border-r border-neutral-100 bg-white/50 pt-4 flex flex-col gap-1 px-3">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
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
      <div className="flex-1 overflow-y-auto px-5 py-3">
        {activeTab === "crawl" && <CrawlPanel />}
        {activeTab === "upload" && <UploadPanel />}
        {activeTab === "aftersales" && <AfterSalesPanel />}
        {activeTab === "publish" && <Notes />}
      </div>
    </div>
  );
}
