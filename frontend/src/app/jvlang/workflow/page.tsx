"use client";

import { useState, useEffect, useCallback } from "react";
import { Sparkles, Eye, Send, BarChart3 } from "lucide-react";
import { StepIndicator, type StepDef } from "@/components/workflow/step-indicator";
import { StepSelection } from "@/components/workflow/step-selection";
import { StepReview } from "@/components/workflow/step-review";
import { StepUpload } from "@/components/workflow/step-upload";
import { StepMonitor } from "@/components/workflow/step-monitor";
import { useSelectionTasks } from "@/hooks/use-selection-tasks";

const STEPS: StepDef[] = [
  { label: "选品", sublabel: "3e3e 采集", icon: Sparkles },
  { label: "审核", sublabel: "商品筛选", icon: Eye },
  { label: "上架", sublabel: "分发配置", icon: Send },
  { label: "监控", sublabel: "效果追踪", icon: BarChart3 },
];

export default function WorkflowPage() {
  const [currentStep, setCurrentStep] = useState(() => {
    if (typeof window === "undefined") return 1;
    return Number(sessionStorage.getItem("workflow_step")) || 1;
  });
  const [completedSteps, setCompletedSteps] = useState<Set<number>>(new Set());
  const [hasExplicitTaskSelection, setHasExplicitTaskSelection] = useState(false);
  const [activeTaskId, setActiveTaskId] = useState<number | null>(() => {
    if (typeof window === "undefined") return null;
    const saved = Number(sessionStorage.getItem("workflow_task_id"));
    return Number.isInteger(saved) && saved > 0 ? saved : null;
  });
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => {
    if (typeof window === "undefined") return new Set();
    try {
      return new Set(JSON.parse(sessionStorage.getItem("workflow_selected_ids") || "[]"));
    } catch {
      return new Set();
    }
  });
  const { data: selectionTasks } = useSelectionTasks({ page_size: 10 });
  const latestTaskId = selectionTasks?.items?.[0]?.id ?? null;
  const latestDoneTaskId =
    selectionTasks?.items?.find((task) => task.status === "done")?.id ?? null;
  const reviewTaskId = activeTaskId ?? latestTaskId ?? latestDoneTaskId;
  const visibleCompletedSteps =
    reviewTaskId && !completedSteps.has(1)
      ? new Set([...completedSteps, 1])
      : completedSteps;

  // Persist to sessionStorage
  useEffect(() => {
    sessionStorage.setItem("workflow_step", String(currentStep));
  }, [currentStep]);
  useEffect(() => {
    if (activeTaskId)
      sessionStorage.setItem("workflow_task_id", String(activeTaskId));
  }, [activeTaskId]);
  useEffect(() => {
    sessionStorage.setItem(
      "workflow_selected_ids",
      JSON.stringify([...selectedIds]),
    );
  }, [selectedIds]);
  useEffect(() => {
    if (
      currentStep !== 2 ||
      hasExplicitTaskSelection ||
      !latestTaskId
    ) {
      return;
    }
    if (!activeTaskId || latestTaskId > activeTaskId) {
      setActiveTaskId(latestTaskId);
      setSelectedIds(new Set());
    }
  }, [
    activeTaskId,
    currentStep,
    hasExplicitTaskSelection,
    latestTaskId,
  ]);

  const markComplete = useCallback(
    (step: number) =>
      setCompletedSteps((prev) => new Set([...prev, step])),
    [],
  );

  function handleTaskSelected(taskId: number) {
    setHasExplicitTaskSelection(true);
    setActiveTaskId(taskId);
    setSelectedIds(new Set());
    markComplete(1);
    setCurrentStep(2);
  }

  function handleReviewNext(ids: number[]) {
    setSelectedIds(new Set(ids));
    markComplete(2);
    setCurrentStep(3);
  }

  function handleUploadSuccess() {
    markComplete(3);
    setCurrentStep(4);
  }

  function handleStepClick(step: number) {
    if (step === 2 && !activeTaskId && latestDoneTaskId) {
      setActiveTaskId(latestDoneTaskId);
      setSelectedIds(new Set());
      markComplete(1);
    }
    setCurrentStep(step);
  }

  return (
    <div className="space-y-5">
      <StepIndicator
        steps={STEPS}
        currentStep={currentStep}
        completedSteps={visibleCompletedSteps}
        onStepClick={handleStepClick}
      />

      {currentStep === 1 && (
        <StepSelection
          onTaskSelected={handleTaskSelected}
          onTaskCreated={handleTaskSelected}
        />
      )}
      {currentStep === 2 && (
        <StepReview
          taskId={reviewTaskId}
          selectedIds={selectedIds}
          onSelectionChange={setSelectedIds}
          onNext={handleReviewNext}
        />
      )}
      {currentStep === 3 && (
        <StepUpload
          productIds={[...selectedIds]}
          onSuccess={handleUploadSuccess}
        />
      )}
      {currentStep === 4 && <StepMonitor />}
    </div>
  );
}
