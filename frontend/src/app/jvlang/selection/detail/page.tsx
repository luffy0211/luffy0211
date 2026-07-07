import { Suspense } from "react";
import { SelectionTaskDetailFromSearch } from "@/components/selection/selection-task-detail";

function DetailFallback() {
  return (
    <div className="flex items-center justify-center py-20">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" />
    </div>
  );
}

export default function SelectionDetailPage() {
  return (
    <Suspense fallback={<DetailFallback />}>
      <SelectionTaskDetailFromSearch />
    </Suspense>
  );
}
