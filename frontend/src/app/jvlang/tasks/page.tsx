"use client";

import { useState } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TaskTable } from "@/components/tasks/task-table";
import { TaskCrawlForm } from "@/components/tasks/task-crawl-form";
import { useTasks } from "@/hooks/use-tasks";
import { Alert, AlertDescription } from "@/components/ui/alert";

const PAGE_SIZE = 20;

const TABS = [
  { value: "all", label: "全部" },
  { value: "crawl", label: "采集" },
  { value: "upload", label: "上架" },
  { value: "tracking-export", label: "物流导出" },
  { value: "tracking-export-unmarked", label: "已发货退款单号导出" },
  { value: "after-sale-query", label: "售后查询" },
] as const;

export default function TasksPage() {
  const [tab, setTab] = useState<string>("all");
  const [page, setPage] = useState(1);

  const { data, isLoading, isError, error } = useTasks({
    page,
    page_size: PAGE_SIZE,
    type: tab === "all" ? undefined : tab,
  });

  return (
    <div className="space-y-5">
      <TaskCrawlForm />

      <Tabs
        value={tab}
        onValueChange={(v) => {
          setTab(v);
          setPage(1);
        }}
      >
        <TabsList>
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value}>
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {TABS.map((t) => (
          <TabsContent key={t.value} value={t.value}>
            {isError && (
              <Alert tone="danger">
                <AlertDescription>
                  {error instanceof Error ? error.message : "加载失败"}
                </AlertDescription>
              </Alert>
            )}
            <TaskTable
              tasks={data?.items ?? []}
              isLoading={isLoading}
              total={data?.total ?? 0}
              page={page}
              pageSize={PAGE_SIZE}
              onPageChange={setPage}
            />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
