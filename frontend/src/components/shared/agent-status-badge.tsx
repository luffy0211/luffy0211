"use client";

import { useQuery } from "@tanstack/react-query";
import { getAgentStatus } from "@/lib/api/devices";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export function AgentStatusBadge({ className }: { className?: string }) {
  const { data, isLoading } = useQuery({
    queryKey: ["agent", "status"],
    queryFn: () => getAgentStatus(),
    refetchInterval: 15_000,
  });

  if (isLoading) {
    return (
      <Badge tone="muted" className={className}>
        <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
        Agent 检查中
      </Badge>
    );
  }

  const connected = data?.connected ?? false;
  const count = data?.count ?? 0;

  return (
    <Badge tone={connected ? "success" : "danger"} className={className}>
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          connected ? "bg-green-500 animate-pulse-dot" : "bg-red-500",
        )}
      />
      Agent {connected ? `在线 · ${count}` : "离线"}
    </Badge>
  );
}
