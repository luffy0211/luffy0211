import { SelectionTaskDetail } from "./detail";

export async function generateStaticParams() {
  return [{ taskId: "0" }];
}

export default function TaskDetailPage({ params }: { params: Promise<{ taskId: string }> }) {
  return <SelectionTaskDetail />;
}
