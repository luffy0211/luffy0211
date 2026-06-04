"use client";

import { useState } from "react";
import { SelectionCreateForm } from "@/components/selection/selection-create-form";
import { SelectionTaskTable } from "@/components/selection/selection-task-table";
import { SelectionReviewGrid } from "@/components/selection/selection-review-grid";
import { useSelectionTasks } from "@/hooks/use-selection-tasks";
import { Alert, AlertDescription } from "@/components/ui/alert";
import type { SelectionTask } from "@/lib/types";

export default function SelectionPage() {
  const [reviewId, setReviewId] = useState<number | null>(null);
  const { data, isLoading, isError, error } = useSelectionTasks({ page_size: 50 });

  if (reviewId !== null) {
    return (
      <SelectionReviewGrid
        taskId={reviewId}
        onBack={() => setReviewId(null)}
      />
    );
  }

  return (
    <div className="space-y-5">
      <SelectionCreateForm onCreated={(task: SelectionTask) => setReviewId(task.id)} />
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
        onSelect={(id) => setReviewId(id)}
      />
    </div>
  );
}
