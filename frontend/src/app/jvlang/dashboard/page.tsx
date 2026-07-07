"use client";

import { KpiCards } from "@/components/dashboard/kpi-cards";
import { RecentActivities } from "@/components/dashboard/recent-activities";
import { PlatformStatus } from "@/components/dashboard/platform-status";

export default function JvlangDashboardPage() {
  return (
    <div className="space-y-5">
      <KpiCards />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2">
          <RecentActivities />
        </div>
        <div>
          <PlatformStatus />
        </div>
      </div>
    </div>
  );
}
