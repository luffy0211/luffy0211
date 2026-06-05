"use client";

import { useRouter } from "next/navigation";
import { SelectionCreateForm } from "@/components/selection/selection-create-form";
import { SelectionTaskTable } from "@/components/selection/selection-task-table";
import { useSelectionTasks } from "@/hooks/use-selection-tasks";
import { Alert, AlertDescription } from "@/components/ui/alert";
import type { SelectionTask } from "@/lib/types";

export default function SelectionPage() {
  const router = useRouter();
  const { data, isLoading, isError, error } = useSelectionTasks({ page_size: 50 });

  function openTask(taskId: number) {
    router.push(`/jvlang/selection/detail?taskId=${encodeURIComponent(String(taskId))}`);
  }

  return (
    <div className="space-y-5">
      <SelectionCreateForm onCreated={(task: SelectionTask) => openTask(task.id)} />
      {isError && (
        <Alert tone="danger">
          <AlertDescription>
            {error instanceof Error ? error.message : "加载失败，请刷新重试"}
          </AlertDescription>
        </Alert>
      )}
      <SelectionTaskTable
        tasks={data?.items ?? []}
        isLoading={isLoading}
        onSelect={openTask}
      />
    </div>
  );
}
