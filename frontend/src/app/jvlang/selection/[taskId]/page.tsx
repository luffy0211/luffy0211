import { SelectionTaskDetailClient } from "@/components/jvlang/selection/TaskDetailClient";

export async function generateStaticParams() {
  return [{ taskId: "0" }];
}

export default function TaskDetailPage({ params }: { params: Promise<{ taskId: string }> }) {
  return <SelectionTaskDetailClient />;
}
