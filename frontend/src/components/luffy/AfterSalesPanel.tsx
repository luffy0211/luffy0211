"use client";

import { useState } from "react";
import { Truck, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { exportTracking } from "@/lib/luffy-api";
import PlatformLoginBar from "./PlatformLoginBar";

export default function AfterSalesPanel() {
  const [exporting, setExporting] = useState(false);

  const handleExport = async () => {
    setExporting(true);
    try {
      const { data } = await exportTracking();
      toast.success(data.message || "导出成功");
    } catch (err: unknown) {
      toast.error((err as Error).message || "导出失败");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4">
      <PlatformLoginBar codes={["doudian"]} />

      <div className="dd-panel p-6">
        <h3 className="text-sm font-bold text-neutral-700 mb-4">售后工具</h3>

        <div className="flex items-start gap-4 p-4 rounded-xl border border-neutral-100 bg-neutral-50/50">
          <div className="h-10 w-10 rounded-lg bg-orange-100 flex items-center justify-center flex-shrink-0">
            <Truck className="w-5 h-5 text-orange-600" />
          </div>
          <div className="flex-1">
            <div className="font-medium text-sm text-neutral-800">导出物流单号</div>
            <p className="text-xs text-neutral-500 mt-1">从抖店后台导出快递单号到桌面 Excel 文件，用于售后物流追踪。</p>
            <button
              onClick={handleExport}
              disabled={exporting}
              className="dd-button text-xs gap-1.5 mt-3 disabled:opacity-50"
            >
              {exporting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Truck className="w-3.5 h-3.5" />}
              {exporting ? "导出中..." : "导出物流单号"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
