"use client";

import { Sparkles } from "lucide-react";
import { SelectionCreateForm } from "@/components/selection/selection-create-form";
import { SelectionTaskTable } from "@/components/selection/selection-task-table";
import { useSelectionTasks } from "@/hooks/use-selection-tasks";

interface StepSelectionProps {
  onTaskSelected: (taskId: number) => void;
  onTaskCreated?: (taskId: number) => void;
}

export function StepSelection({ onTaskSelected, onTaskCreated }: StepSelectionProps) {
  const { data, isLoading, isError, error } = useSelectionTasks({ page_size: 10 });

  return (
    <div className="animate-fade-in-up space-y-4">
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center">
          <Sparkles className="w-4 h-4 text-white" />
        </div>
        <div>
          <h2 className="text-base font-semibold text-slate-800">第一步：3e3e 选品</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            从 3e3e 平台自动采集童装商品，完成后点击任务行进入审核
          </p>
        </div>
      </div>

      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error instanceof Error ? error.message : "加载失败，请刷新重试"}
        </div>
      )}

      <SelectionCreateForm onCreated={(task) => onTaskCreated?.(task.id)} />

      <SelectionTaskTable
        tasks={data?.items ?? []}
        isLoading={isLoading}
        onSelect={(id) => {
          const task = data?.items?.find((t) => t.id === id);
          if (task && task.status === "done") {
            onTaskSelected(id);
          }
        }}
      />
    </div>
  );
}
